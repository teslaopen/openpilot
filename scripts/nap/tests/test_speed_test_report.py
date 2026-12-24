"""Speed test report on files like the comma writes them: rlog.zst and qlog.zst, one folder a minute."""
import os

import pytest
import zstandard

from opendbc.can import CANPacker
from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap.tests.test_speed_test import Drive, FakeCar
from openpilot.cereal import messaging
from scripts.nap import speed_test_report as report


def can(packer, nm):
  """A raw frame as the comma logs it, with the same message on another bus and our own echo."""
  m = messaging.new_message("can", 3)
  for c, value, src in zip(m.can, (nm, 300, 300), (0, 1, 128), strict=True):
    c.address, c.dat, _ = packer.make_can_msg("DI_torque1", 0, {"DI_torqueMotor": value, "DI_torqueDriver": 700, "DI_motorRPM": 6000})
    c.src = src
  return m


def write_logs(root, tests, cut=False, torque=True, busy=None):
  """tests: (test id, seconds until a hard slowdown or None)."""
  minutes: dict[int, list] = {}
  packer = CANPacker("tesla_preap")
  t = 0.0

  def add(m, when):
    m.logMonoTime = int((1000 + when) * 1e9)
    minutes.setdefault(int(when // 60), []).append(m)

  for i, (test_id, slow_after) in enumerate(tests):
    d = Drive(five_down=False, car=FakeCar(seed=i, hill=0.02))
    d.start(test_id)
    begun = d.frame
    for k in range(300 if torque else 0):  # the motor before the test
      add(can(packer, d.torque[k - 300][1]), t + k * 0.01)
    t += 3
    while d.test.state != st.OFF and d.frame - begun < 6000:
      sent = len(d.sent)
      d.tick(following_busy=slow_after is not None and d.frame - begun > slow_after * 100, **(busy or {}))
      t += 0.01
      if len(d.sent) > sent:
        m = messaging.new_message("sendcan", 1)
        m.sendcan[0].address, m.sendcan[0].dat = 0x45, bytes([d.sent[-1][1] | 0x40] + [0] * 7)
        add(m, t + 0.02)
      m = messaging.new_message("carState")
      m.carState.vEgoRaw = m.carState.vEgo = round(d.log[-1][1] / 2.236936 * 3.6, 2) / 3.6
      m.carState.cruiseState.speed = d.car.shown / 2.236936
      for name, value in d.test.status().items():
        setattr(m.carState.preapSpeedTest, name, value)
      add(m, t)
      if torque:
        add(can(packer, d.torque[-1][1]), t + 0.004)
    t += 5
  for number, messages in minutes.items():
    folder = root / f"00000012--abcdef1234--{number}"
    folder.mkdir()
    for kind, part in (("rlog", messages), ("qlog", messages[::10])):
      raw = b"".join(m.as_reader().as_builder().to_bytes() for m in part)
      (folder / f"{kind}.zst").write_bytes(zstandard.compress(raw[:-37] if cut and number == max(minutes) else raw))
    os.utime(folder / "rlog.zst", (1798100000 + 60 * number,) * 2)


def test_report(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None), (3, 5), (4, None), (7, None)], cut=True)
  out = report.analyse(report.collect(str(tmp_path), say=lambda _: None))
  assert out["ok"], out["why"]
  assert out["runs"] == 4 and out["ended"] == 1
  assert [r["test"] for r in out["tests"]] == [1, 2, 4, 7]
  assert out["values"]["gain_up"] == pytest.approx(0.25, abs=0.05)
  assert out["values"]["gain_down"] == pytest.approx(0.35, abs=0.06)
  assert out["pid"]["period_s"] > 1 and out["timing"]["tap_gap_s"] > 0.3
  assert "Good enough" in report.text(out)
  assert out["used_torque"] and out["accel_per_nm"] == pytest.approx(0.008, rel=0.1)
  for r in out["tests"]:
    assert 0 < r["torque_idle"] < r["torque_jump"] < 60 and r["torque_low"] < r["torque_high"] < 120
    assert 53 < r["speed_low"] < 60 < r["speed_high"] < 62
  assert "Motor torque" in report.text(out)


def test_noisy_runs_still_count(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None), (4, None)], busy={"turn_signal": True})
  out = report.analyse(report.collect(str(tmp_path), say=lambda _: None))
  assert out["ok"] and out["runs"] == out["noisy"] == 3 and out["tests"][0]["noisy"] == "turnSignal"
  assert "Test 1 is noisy: turn signal" in report.text(out)


def test_without_torque(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None), (4, None)], torque=False)
  out = report.analyse(report.collect(str(tmp_path), say=lambda _: None))
  assert out["ok"] and not out["used_torque"] and out["tests"][0]["torque_jump"] is None
  assert "No motor torque" in report.text(out)


def test_motor_torque_bytes():
  packer = CANPacker("tesla_preap")
  for nm in (0, 0.25, 91.75, -72.25, 750, -750):
    assert report.motor_torque(packer.make_can_msg("DI_torque1", 0, {"DI_torqueMotor": nm, "DI_soptState": 7})[1]) == nm
  assert report.motor_torque(bytes([0, 0, 0, 0x10, 0, 0, 0, 0])) is None  # no value
  assert report.motor_torque(b"") is None


def test_empty(tmp_path):
  out = report.analyse(report.collect(str(tmp_path), say=lambda _: None))
  assert not out["ok"] and "No finished" in report.text(out)
