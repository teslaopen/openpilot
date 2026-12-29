"""Simulated DTC-clear tests: a fake ECU at the CAN-frame level driving the
real opendbc UdsClient. Covers read, clear via standard 0x14, the EPAS
seed->key security fallback, preflight refusal, unreachable, and the
Developer-page UI-clear param path. Single-frame ISO-TP, which is all the tool
and the EPAS unlock use.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for _p in (ROOT, ROOT / "opendbc_repo", ROOT / "msgq_repo", ROOT / "panda"):
  if str(_p) not in sys.path:
    sys.path.insert(0, str(_p))

import scripts.nap.clear_dtcs as cd
import scripts.nap.clear_bms_codes as cbc


class FakeEcu:
  """Emulates an EPAS-like UDS ECU on tx 0x730 / rx 0x738.

  needs_security: reject 0x14 with NRC 0x33 until a valid EPAS key arrives.
  present: if False, never answers (ECU not on this bus).
  """
  def __init__(self, bus=0, tx=0x730, rx=0x738, present=True, needs_security=False, dtcs=(0x024A00,)):
    self.bus, self.tx, self.rx = bus, tx, rx
    self.present = present
    self.needs_security = needs_security
    self.unlocked = not needs_security
    self.dtcs = list(dtcs)
    self.cleared = False
    self.outq = []
    self.voltage = 13500
    self.frames = []
    self._seed = b"\x01\x02\x03\x04"

  def set_safety_mode(self, m):
    pass

  def can_clear(self, _):
    self.outq = []

  def _pad(self, b):
    return (b + b"\x00" * 8)[:8]

  def can_send(self, addr, dat, bus, timeout=0):
    if not self.present or bus != self.bus or addr != self.tx:
      return
    if dat[0] >> 4 != 0:   # tool + EPAS unlock use single-frame requests only
      return
    resp = self._handle(dat[1:1 + (dat[0] & 0x0F)])
    if resp is not None:
      self.outq.append((self.rx, self._pad(bytes([len(resp)]) + resp), self.bus))

  def can_recv(self):
    out, self.outq = self.outq, []
    return list(self.frames) + out

  def health(self):
    return {"voltage": self.voltage}

  def close(self):
    pass

  @staticmethod
  def _nrc(sid, code):
    return bytes([0x7F, sid, code])

  def _handle(self, req):
    from scripts.nap.flash_epas import get_security_access_key
    sid = req[0]
    if sid == 0x10:
      return bytes([0x50, req[1]])
    if sid == 0x3E:
      return bytes([0x7E, 0x00])
    if sid == 0x27:
      if req[1] == 0x01:                       # request seed (EPAS level 1)
        return bytes([0x67, 0x01]) + self._seed
      if req[1] == 0x02:                       # send key (EPAS level 2)
        if req[2:] == get_security_access_key(self._seed):
          self.unlocked = True
          return bytes([0x67, 0x02])
        return self._nrc(0x27, 0x35)
      return self._nrc(0x27, 0x12)
    if sid == 0x14:                            # clearDiagnosticInformation
      if self.needs_security and not self.unlocked:
        return self._nrc(0x14, 0x33)
      self.cleared = True
      self.dtcs = []
      return bytes([0x54])
    if sid == 0x19:
      body = bytes([0xFF])
      for d in self.dtcs:
        body += bytes([(d >> 16) & 0xFF, (d >> 8) & 0xFF, d & 0xFF, 0x08])
      return bytes([0x59, req[1]]) + body
    return self._nrc(sid, 0x11)


def test_read_then_clear_no_security():
  ecu = FakeEcu(dtcs=(0x024A00,))   # single DTC keeps the read single-frame
  from opendbc.car.uds import UdsClient
  client = UdsClient(ecu, 0x730, 0x738, bus=0, timeout=0.4)
  parsed, _raw, err = cbc.read_stored_dtcs(client)
  assert err is None and (0x024A00, 0x08) in parsed
  cd.do_clear_dtcs(client, {})
  assert ecu.cleared
  after, _, _ = cbc.read_stored_dtcs(client)
  assert after == []


def test_clear_with_epas_security_fallback():
  ecu = FakeEcu(needs_security=True)
  from opendbc.car.uds import UdsClient
  client = UdsClient(ecu, 0x730, 0x738, bus=0, timeout=0.4)
  steps = cd.do_clear_dtcs(client, {})
  assert ecu.unlocked and ecu.cleared
  assert any("security access" in lbl for lbl, _ in steps)


def _patch_main(monkeypatch, ecu, preflight_errors=None):
  monkeypatch.setattr(cbc, "connect_panda", lambda: ecu)
  monkeypatch.setattr(cd, "connect_panda", lambda: ecu)
  monkeypatch.setattr(cd, "_set_script_running", lambda flag: True)
  monkeypatch.setattr(cd, "_script_running_already", lambda: False)
  saved = {}
  monkeypatch.setattr(cd, "_save_record", lambda rec: (saved.update(rec), "/tmp/d.json")[1])
  info = {"fresh_messages": ["ESP_B", "GTW_status"], "gear": 1, "gear_is_park": True,
          "speed_kph": 0.0, "drive_rail_up": True, "voltage_mv": 13500}
  monkeypatch.setattr(cd, "read_preflight", lambda panda, bus, **k: (preflight_errors or [], info))
  monkeypatch.setattr(cd.time, "sleep", lambda *_: None)
  return saved


def test_main_readonly_default(monkeypatch):
  ecu = FakeEcu()
  saved = _patch_main(monkeypatch, ecu)
  assert cd.main([]) == 0
  assert not ecu.cleared and saved["mode"] == "read-only"


def test_main_unreachable(monkeypatch):
  ecu = FakeEcu(present=False)
  saved = _patch_main(monkeypatch, ecu)
  assert cd.main([]) == 2
  assert saved["result"] == "ecu_unreachable" and not ecu.cleared


def test_main_preflight_refusal(monkeypatch):
  ecu = FakeEcu()
  saved = _patch_main(monkeypatch, ecu, preflight_errors=["the car is moving"])
  assert cd.main([]) == 1
  assert saved["result"] == "refused_preflight" and not ecu.cleared


def test_main_cli_clear(monkeypatch):
  ecu = FakeEcu()
  saved = _patch_main(monkeypatch, ecu)
  assert cd.main(["--clear", "--accept-risk"]) == 0
  assert ecu.cleared and saved["result"] == "cleared"


def test_main_ui_param_triggers_clear(monkeypatch):
  # the Developer page sets the one-shot param instead of passing --clear
  ecu = FakeEcu()
  _patch_main(monkeypatch, ecu)
  consumed = {"n": 0}

  def fake_consume(key):
    assert key == cd.UI_CLEAR_PARAM
    consumed["n"] += 1
    return True
  monkeypatch.setattr(cd, "consume_bool_param", fake_consume)
  assert cd.main([]) == 0          # no --clear, but the param turns it into a clear
  assert ecu.cleared and consumed["n"] == 1


def test_bms_ui_param_triggers_clear(monkeypatch):
  # same contract for the BMS tool
  import scripts.nap.tests.test_clear_bms_codes_sim as bt
  ecu = bt.FakeBMS(bus=0)
  monkeypatch.setattr(cbc, "connect_panda", lambda: ecu)
  monkeypatch.setattr(cbc, "_set_script_running", lambda flag: True)
  monkeypatch.setattr(cbc, "_script_running_already", lambda: False)
  monkeypatch.setattr(cbc, "_save_record", lambda rec: "/tmp/b.json")
  info = {"fresh_messages": ["ESP_B", "GTW_status"], "gear": 1, "gear_is_park": True,
          "speed_kph": 0.0, "drive_rail_up": True, "voltage_mv": 13500}
  monkeypatch.setattr(cbc, "read_preflight", lambda panda, bus, **k: ([], info))
  monkeypatch.setattr(cbc.time, "sleep", lambda *_: None)
  monkeypatch.setattr(cbc, "consume_bool_param", lambda key: key == cbc.UI_CLEAR_PARAM)
  assert cbc.main([]) == 0
  assert ecu.u029_reset


def test_ui_param_names_match_scripts():
  """The Developer page must set exactly the params the scripts consume."""
  page = (ROOT / "openpilot/selfdrive/ui/mici/layouts/settings/diagnostics.py").read_text()
  assert cbc.UI_CLEAR_PARAM in page
  assert cd.UI_CLEAR_PARAM in page
  # and the page launches via run_script's launch_script, never an inline command
  assert "launch_script(" in page
  assert "subprocess" not in page and "Popen" not in page


def test_diagnostics_page_only_launches_known_modules():
  page = (ROOT / "openpilot/selfdrive/ui/mici/layouts/settings/diagnostics.py").read_text()
  mods = set(re.findall(r'"(scripts\.nap\.[a-z_]+)"', page))
  assert mods == {"scripts.nap.clear_bms_codes", "scripts.nap.clear_dtcs", "scripts.nap.read_car_config"}


if __name__ == "__main__":
  sys.exit(pytest.main([__file__, "-v"]))
