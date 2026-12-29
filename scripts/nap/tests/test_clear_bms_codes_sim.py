"""Simulated BMS-clear tests: a fake panda that emulates one BMS ECU at the
CAN-frame level, driving the REAL opendbc UdsClient / ISO-TP stack.

This validates: the pure parked/stationary/voltage preflight, DTC parsing, bus
probing (found / not found / present-but-NRC), the read step, the clear steps
(all-codes + BMS_u029 routine), the security-access fallback, and main()'s
control flow (read-only, unreachable, preflight refusal, clear, and the
--accept-risk gate). It does not exercise the real DBC decoder or a real ECU;
those need the on-car run.

All UDS exchanges here are single-frame ISO-TP, which is what the tool uses.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for _p in (ROOT, ROOT / "opendbc_repo", ROOT / "msgq_repo", ROOT / "panda"):
  if str(_p) not in sys.path:
    sys.path.insert(0, str(_p))


def _load():
  spec = importlib.util.spec_from_file_location(
    "clear_bms_codes", str(ROOT / "scripts/nap/clear_bms_codes.py"))
  m = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(m)
  return m


cbc = _load()


# --------------------------------------------------------------------------- #
# Fake panda: one BMS ECU on a chosen bus, single-frame ISO-TP only.
# --------------------------------------------------------------------------- #
class FakeBMS:
  """Emulates the legacy Tesla BMS UDS endpoint (tx 0x602 / rx 0x612).

  This BMS always requires the source's unlock (session 0x03, then security
  0x05 seed / 0x06 send-key with the exact fixed key) before any routine;
  routines before unlock get NRC 0x33, and it does not implement 0x14.
  reject_key: reject the key with NRC 0x35 (wrong key for this firmware).
  present:    if False, never answers (simulates BMS not on this bus).
  """
  def __init__(self, bus=0, tx=0x602, rx=0x612, present=True,
               needs_security=False, reject_key=False, dtcs_before=(0x0129AB,),
               dtcs_after=()):
    self.bus, self.tx, self.rx = bus, tx, rx
    self.present = present
    self.reject_key = reject_key
    # This BMS always requires the source's unlock before any routine.
    self.unlocked = False
    self.seen_session = False
    self.dtcs = list(dtcs_before)
    self.dtcs_after = list(dtcs_after)
    self.cleared = False
    self.u029_reset = False
    self.saw_clear_all = False  # set if the tool ever sends 0x14 (it must not)
    self.reset_ids = []       # routine ids actually accepted
    self.outq = []            # frames queued back to the client
    self._cf = []             # consecutive frames waiting for a flow-control
    self._rx = None           # partial multi-frame request being reassembled
    self.voltage = 13500
    self.frames = []          # periodic frames for can_recv (none needed)
    self.safety = None

  # --- panda API used by the tool / CanClient ---
  def set_safety_mode(self, m):
    self.safety = m

  def can_clear(self, _):
    self.outq = []

  def _pad(self, b):
    return (b + b"\x00" * 8)[:8]

  def can_send(self, addr, dat, bus, timeout=0):
    if not self.present or bus != self.bus or addr != self.tx:
      return
    pci = dat[0] >> 4
    if pci == 3:           # flow control from client: release our consecutive frames
      for cf in self._cf:
        self.outq.append((self.rx, cf, self.bus))
      self._cf = []
      return
    if pci == 0:           # single frame request
      req = dat[1:1 + (dat[0] & 0x0F)]
    elif pci == 1:         # first frame of a multi-frame request (e.g. send-key)
      total = ((dat[0] & 0x0F) << 8) | dat[1]
      self._rx = {"need": total, "buf": bytearray(dat[2:8])}
      # send flow control so the client releases its consecutive frames
      self.outq.append((self.rx, self._pad(bytes([0x30, 0x00, 0x00])), self.bus))
      return
    elif pci == 2:         # consecutive frame of a multi-frame request
      if self._rx is None:
        return
      self._rx["buf"].extend(dat[1:8])
      if len(self._rx["buf"]) < self._rx["need"]:
        return
      req = bytes(self._rx["buf"][:self._rx["need"]])
      self._rx = None
    else:
      return
    resp = self._handle(req)
    if resp is None:
      return
    if len(resp) <= 7:     # single frame
      self.outq.append((self.rx, self._pad(bytes([len(resp)]) + resp), self.bus))
    else:                  # first frame + consecutive frames (await flow control)
      self.outq.append((self.rx, self._pad(bytes([0x10 | (len(resp) >> 8), len(resp) & 0xFF]) + resp[:6]), self.bus))
      rest, seq = resp[6:], 1
      self._cf = []
      while rest:
        self._cf.append(self._pad(bytes([0x20 | (seq & 0x0F)]) + rest[:7]))
        rest, seq = rest[7:], seq + 1

  def can_recv(self):
    out, self.outq = self.outq, []
    return list(self.frames) + out

  def health(self):
    return {"voltage": self.voltage}

  def close(self):
    pass

  # --- the ECU logic ---
  @staticmethod
  def _nrc(sid, code):
    return bytes([0x7F, sid, code])

  def _handle(self, req):
    sid = req[0]
    if sid == 0x10:                       # diagnostic session control
      self.seen_session = req[1] == 0x03
      return bytes([0x50, req[1]])
    if sid == 0x3E:                       # tester present
      return bytes([0x7E, req[1] if len(req) > 1 else 0])
    if sid == 0x27:                       # security access (source uses 0x05/0x06)
      if req[1] == 0x05:                  # request seed
        return bytes([0x67, 0x05, 0x11, 0x22, 0x33, 0x44])
      if req[1] == 0x06:                  # send key (level 0x06, fixed key)
        key = req[2:]
        if self.reject_key or key != cbc.BMS_STATIC_KEY:
          return self._nrc(0x27, 0x35)    # invalidKey
        self.unlocked = True
        return bytes([0x67, 0x06])
      return self._nrc(0x27, 0x12)        # subFunctionNotSupported (e.g. 0x01/0x02)
    if sid == 0x31:                       # routine control
      if not self.unlocked:
        return self._nrc(0x31, 0x33)      # securityAccessDenied
      rid = (req[2] << 8) | req[3]
      self.reset_ids.append(rid)
      self.cleared = True
      if rid == cbc.U029_RESET_ROUTINE:
        self.u029_reset = True
        self.dtcs = [d for d in self.dtcs if d != 0x0129AB]
      return bytes([0x71, req[1], req[2], req[3]])
    if sid == 0x14:                       # clearDiagnosticInformation: source has none
      self.saw_clear_all = True
      return self._nrc(0x14, 0x11)        # serviceNotSupported
    if sid == 0x19:                       # read DTC information
      body = bytes([0xFF])
      for d in self.dtcs:
        body += bytes([(d >> 16) & 0xFF, (d >> 8) & 0xFF, d & 0xFF, 0x08])
      return bytes([0x59, req[1]]) + body
    return self._nrc(sid, 0x11)           # serviceNotSupported


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #
def test_preflight_pass():
  assert cbc.bms_preflight_errors({"ESP_B", "GTW_status"}, 1, 0.0, 13500) == []


@pytest.mark.parametrize("gear,speed,volt,msgs,needle", [
  (3, 0.0, 13500, {"ESP_B", "GTW_status"}, "not in Park"),
  (1, 7.0, 13500, {"ESP_B", "GTW_status"}, "moving"),
  (1, 0.0, 9000, {"ESP_B", "GTW_status"}, "12-volt"),
  (1, 0.0, 13500, {"ESP_B"}, "can't hear"),
])
def test_preflight_fail(gear, speed, volt, msgs, needle):
  errs = cbc.bms_preflight_errors(msgs, gear, speed, volt)
  assert any(needle in e for e in errs), errs


def test_preflight_unknown_gear_ok_when_stationary():
  # gear unknown (None) must not block a stopped car
  assert cbc.bms_preflight_errors({"ESP_B", "GTW_status"}, None, 0.0, 13500) == []


def test_parse_dtcs():
  # statusAvailabilityMask 0xFF, then 0x0129AB status 0x08, 0x0444 status 0x01
  raw = bytes([0xFF, 0x01, 0x29, 0xAB, 0x08, 0x00, 0x04, 0x44, 0x01])
  assert cbc.parse_dtcs(raw) == [(0x0129AB, 0x08), (0x000444, 0x01)]
  assert cbc.parse_dtcs(b"") == []


# --------------------------------------------------------------------------- #
# Probe + read + clear against the real UdsClient
# --------------------------------------------------------------------------- #
def test_probe_finds_bms_on_its_bus():
  bms = FakeBMS(bus=1)
  found, client = cbc.probe_bms(bms, [0, 1, 2], 0x602, 0x612, timeout_s=0.3)
  assert found == 1 and client is not None


def test_probe_reports_unreachable():
  bms = FakeBMS(bus=0, present=False)
  found, client = cbc.probe_bms(bms, [0, 1, 2], 0x602, 0x612, timeout_s=0.2)
  assert found is None and client is None


def test_probe_present_but_rejects_session_still_found():
  class Grumpy(FakeBMS):
    def _handle(self, req):
      if req[0] == 0x10:
        return self._nrc(0x10, 0x22)   # conditionsNotCorrect, but it IS there
      return super()._handle(req)
  bms = Grumpy(bus=0)
  found, client = cbc.probe_bms(bms, [0], 0x602, 0x612, timeout_s=0.3)
  assert found == 0 and client is not None


def test_read_stored_dtcs():
  bms = FakeBMS(bus=0, dtcs_before=(0x0129AB, 0x000444))
  _, client = cbc.probe_bms(bms, [0], 0x602, 0x612, timeout_s=0.3)
  parsed, _raw, err = cbc.read_stored_dtcs(client)
  assert err is None
  assert (0x0129AB, 0x08) in parsed and (0x000444, 0x08) in parsed


def test_clear_u029_unlocks_with_source_sequence():
  bms = FakeBMS(bus=0, dtcs_before=(0x0129AB, 0x000444), dtcs_after=(0x000444,))
  _, client = cbc.probe_bms(bms, [0], 0x602, 0x612, timeout_s=0.3)
  steps = cbc.do_clear(client, {}, [(cbc.U029_RESET_ROUTINE, "BMS_u029")])
  assert bms.seen_session and bms.unlocked and bms.u029_reset
  assert bms.reset_ids == [cbc.U029_RESET_ROUTINE]   # only u029 by default
  assert not bms.saw_clear_all                        # never sends 0x14
  assert all(res == "ok" for _, res in steps), steps
  after, _, _ = cbc.read_stored_dtcs(client)
  assert all(d != 0x0129AB for d, _ in after)


def test_clear_all_codes_runs_full_source_list_in_order():
  bms = FakeBMS(bus=0)
  _, client = cbc.probe_bms(bms, [0], 0x602, 0x612, timeout_s=0.3)
  cbc.do_clear(client, {}, cbc.BMS_RESET_ROUTINES)
  assert bms.reset_ids == [rid for rid, _ in cbc.BMS_RESET_ROUTINES]
  assert bms.unlocked and not bms.saw_clear_all


def test_clear_wrong_key_is_reported_and_nothing_reset():
  # firmware for which the fixed key is wrong: unlock fails, no routines sent
  bms = FakeBMS(bus=0, reject_key=True)
  _, client = cbc.probe_bms(bms, [0], 0x602, 0x612, timeout_s=0.3)
  steps = cbc.do_clear(client, {}, [(cbc.U029_RESET_ROUTINE, "BMS_u029")])
  assert any("rejected" in res for _, res in steps), steps
  assert not bms.unlocked and not bms.u029_reset and bms.reset_ids == []


# --------------------------------------------------------------------------- #
# main() control flow, with CAN preflight and panda plumbing stubbed
# --------------------------------------------------------------------------- #
def _patch_main(monkeypatch, bms, preflight_errors=None, info=None):
  monkeypatch.setattr(cbc, "connect_panda", lambda: bms)
  monkeypatch.setattr(cbc, "_set_script_running", lambda flag: True)
  saved = {}
  monkeypatch.setattr(cbc, "_save_record", lambda rec: (saved.update(rec), "/tmp/rec.json")[1])
  info = info or {"fresh_messages": ["ESP_B", "GTW_status"], "gear": 1, "gear_is_park": True,
                  "speed_kph": 0.0, "drive_rail_up": True, "voltage_mv": 13500}
  monkeypatch.setattr(cbc, "read_preflight", lambda panda, bus, **k: (preflight_errors or [], info))
  monkeypatch.setattr(cbc.time, "sleep", lambda *_: None)
  return saved


def test_main_readonly_does_not_clear(monkeypatch):
  bms = FakeBMS(bus=0)
  saved = _patch_main(monkeypatch, bms)
  rc = cbc.main([])
  assert rc == 0
  assert not bms.cleared and not bms.u029_reset
  assert saved["mode"] == "read-only" and saved["dtcs_before"]["parsed"]


def test_main_unreachable_returns_2_and_clears_nothing(monkeypatch):
  bms = FakeBMS(bus=0, present=False)
  saved = _patch_main(monkeypatch, bms)
  rc = cbc.main([])
  assert rc == 2
  assert saved["result"] == "bms_unreachable" and not bms.cleared


def test_main_preflight_refusal(monkeypatch):
  bms = FakeBMS(bus=0)
  saved = _patch_main(monkeypatch, bms, preflight_errors=["the car is not in Park (details: DI_gear=3)"])
  rc = cbc.main([])
  assert rc == 1
  assert saved["result"] == "refused_preflight" and not bms.cleared


def test_main_clear_requires_accept_risk(monkeypatch):
  bms = FakeBMS(bus=0)
  _patch_main(monkeypatch, bms)
  rc = cbc.main(["--clear"])            # no --accept-risk
  assert rc == 1 and not bms.cleared    # refused before touching the car


def test_main_clear_happy_path(monkeypatch):
  bms = FakeBMS(bus=0, dtcs_before=(0x0129AB,), dtcs_after=())
  saved = _patch_main(monkeypatch, bms)
  rc = cbc.main(["--clear", "--accept-risk"])
  assert rc == 0
  assert bms.cleared and bms.u029_reset
  assert saved["result"] == "cleared"
  assert "dtcs_before" in saved and "dtcs_after" in saved


if __name__ == "__main__":
  sys.exit(pytest.main([__file__, "-v"]))
