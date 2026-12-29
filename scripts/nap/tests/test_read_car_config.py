#!/usr/bin/env python3
"""Tests for the read-only car-configuration reader.

Pure Python: no compiled opendbc, panda or cereal needed. The golden vectors
were produced by cantools decoding tesla_preap.dbc's GTW_carConfig; an optional
check re-derives them from the repo DBC when cantools is importable.
"""

import importlib.util
import os
import pathlib

_SPEC = importlib.util.spec_from_file_location(
  "read_car_config", pathlib.Path(__file__).resolve().parents[1] / "read_car_config.py")
rcc = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rcc)


# (payload hex, {field: expected raw value}) from cantools decode of 0x398.
GOLDEN = [
  ("0102030405060708", {
    "GTW_autopilot": 0, "GTW_dasHw": 0, "GTW_forwardRadarHw": 0, "GTW_fourWheelDrive": 0,
    "GTW_rhd": 1, "GTW_euVehicle": 0, "GTW_epasType": 0, "GTW_country": 772,
    "GTW_performanceConfig": 1, "GTW_airSuspensionInstalled": 0,
  }),
  ("ffffffffffffffff", {
    "GTW_autopilot": 3, "GTW_dasHw": 3, "GTW_forwardRadarHw": 3, "GTW_fourWheelDrive": 3,
    "GTW_rhd": 1, "GTW_euVehicle": 1, "GTW_epasType": 3, "GTW_country": 65535,
    "GTW_performanceConfig": 7, "GTW_airSuspensionInstalled": 7,
  }),
  ("0000000000000000", dict.fromkeys((
    "GTW_autopilot", "GTW_dasHw", "GTW_forwardRadarHw", "GTW_fourWheelDrive", "GTW_rhd",
    "GTW_euVehicle", "GTW_epasType", "GTW_country", "GTW_performanceConfig", "GTW_airSuspensionInstalled"), 0)),
  ("a5377c1e90c3d2b4", {
    "GTW_autopilot": 3, "GTW_dasHw": 2, "GTW_forwardRadarHw": 1, "GTW_fourWheelDrive": 0,
    "GTW_rhd": 0, "GTW_euVehicle": 0, "GTW_epasType": 0, "GTW_country": 31774,
    "GTW_performanceConfig": 5, "GTW_airSuspensionInstalled": 3,
  }),
]


def test_decode_matches_golden():
  for hexs, expected in GOLDEN:
    decoded = rcc.decode_car_config(bytes.fromhex(hexs))
    for field, want in expected.items():
      assert decoded[field] == want, f"{hexs} {field}: got {decoded[field]} want {want}"


def test_decode_covers_every_field():
  decoded = rcc.decode_car_config(bytes.fromhex("a5377c1e90c3d2b4"))
  assert set(decoded) == {name for name, _, _ in rcc.FIELDS}
  assert len(rcc.FIELDS) == 24


def test_fields_fit_in_eight_bytes():
  for name, start, length in rcc.FIELDS:
    # Motorola sawtooth: the signal must not run past the end of 8 bytes.
    bit = start
    for _ in range(length):
      assert 0 <= bit < 64, f"{name} runs outside the 8-byte frame"
      bit = (bit // 8 + 1) * 8 + 7 if bit % 8 == 0 else bit - 1


def test_meanings_reference_real_fields():
  field_names = {name for name, _, _ in rcc.FIELDS}
  for name in rcc.MEANINGS:
    assert name in field_names


def test_report_is_marked_read_only_and_mentions_nav():
  report = rcc.format_report(rcc.decode_car_config(bytes.fromhex("a5377c1e90c3d2b4")), 0)
  assert "READ ONLY" in report
  assert "navigation" in report.lower()
  # The unknown/reserved fields are not shown to the user.
  assert "unknown" not in report.lower()


def test_main_reports_not_heard_without_a_frame(monkeypatch, capsys):
  monkeypatch.setattr(rcc, "read_via_cereal", lambda timeout_s: None)
  rc = rcc.main([])
  out = capsys.readouterr().out
  assert rc == 2
  assert "NOT heard" in out
  assert "sent nothing" in out.lower() or "nothing was sent" in out.lower()


def test_main_prints_config_when_heard(monkeypatch, capsys):
  monkeypatch.setattr(rcc, "read_via_cereal", lambda timeout_s: (0, bytes.fromhex("a5377c1e90c3d2b4")))
  rc = rcc.main([])
  out = capsys.readouterr().out
  assert rc == 0
  assert "CAR CONFIGURATION" in out
  assert "autopilot" in out


def test_module_sends_nothing():
  """The reader must never transmit: no CAN send / publish calls in the source."""
  src = pathlib.Path(rcc.__file__).read_text()
  for forbidden in ("can_send", "pub_sock", "PubMaster", "set_safety_mode", "security_access", "writeDataBy"):
    assert forbidden not in src, f"reader must not reference {forbidden}"


def test_decode_matches_cantools_if_available():
  try:
    import cantools
  except ImportError:
    import pytest
    pytest.skip("cantools not installed")
  import random
  repo = pathlib.Path(__file__).resolve().parents[3]
  dbc_path = repo / "opendbc_repo" / "opendbc" / "dbc" / "tesla_preap.dbc"
  if not dbc_path.exists():
    import pytest
    pytest.skip("tesla_preap.dbc not found")
  # Build a minimal one-message DBC so cantools doesn't trip on unrelated VAL_ lines.
  block = []
  grab = False
  for line in dbc_path.read_text().splitlines():
    if line.startswith("BO_ 920 "):
      grab = True
    if grab:
      block.append(line)
      if line.strip() == "" and len(block) > 1:
        break
  mini = 'VERSION ""\nBS_:\nBU_: XXX\n\n' + "\n".join(block) + "\n"
  import pytest
  try:
    db = cantools.database.load_string(mini, database_format="dbc")
  except Exception as e:
    pytest.skip(f"cantools could not parse the extracted message: {e}")
  msg = db.get_message_by_name("GTW_carConfig")
  rng = random.Random(1234)
  for _ in range(500):
    data = bytes(rng.randint(0, 255) for _ in range(8))
    ref = db.decode_message(920, data, decode_choices=False)
    mine = rcc.decode_car_config(data)
    for sig in msg.signals:
      want = int(round((ref[sig.name] - sig.offset) / sig.scale))
      assert mine[sig.name] == want, f"{data.hex()} {sig.name}"


if __name__ == "__main__":
  import pytest
  raise SystemExit(pytest.main([os.path.abspath(__file__), "-v"]))
