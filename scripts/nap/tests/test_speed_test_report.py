"""Speed test report on files like the comma writes them: rlog.zst and qlog.zst, one folder a minute."""
import os
import shutil
from dataclasses import replace

import pytest
import zstandard

from opendbc.can import CANPacker
from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap.tests.test_speed_test import Drive, FakeCar
from openpilot.cereal import messaging
from openpilot.selfdrive.car import speed_test_store as store
from scripts.nap import speed_test_report as report


def can(packer, nm):
  """A raw frame as the comma logs it, with the same message on another bus and our own echo."""
  m = messaging.new_message("can", 3)
  for c, value, src in zip(m.can, (nm, 300, 300), (0, 1, 128), strict=True):
    c.address, c.dat, _ = packer.make_can_msg("DI_torque1", 0, {"DI_torqueMotor": value, "DI_torqueDriver": 700, "DI_motorRPM": 6000})
    c.src = src
  return m


def write_logs(root, tests, cut=False, torque=True, busy=None, slope=None, base=1000, route="00000012--abcdef1234"):
  """tests: (test id, seconds until a hard slowdown or None). slope: seconds -> percent."""
  minutes: dict[int, list] = {}
  packer = CANPacker("tesla_preap")
  t = 0.0

  def add(m, when):
    m.logMonoTime = int((base + when) * 1e9)
    minutes.setdefault(int(when // 60), []).append(m)

  for i, (test_id, slow_after) in enumerate(tests):
    d = Drive(five_down=False, car=FakeCar(seed=i, hill=0.02, slope=slope))
    d.start(test_id)
    begun = d.frame
    for k in range(300 if torque else 0):  # the motor before the test
      add(can(packer, d.torque[k - 300][1]), t + k * 0.01)
    t += 3
    while d.test.state in (st.RUNNING, st.DONE, st.ENDED) and d.frame - begun < 6000:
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
      m = messaging.new_message("carControl")
      m.carControl.orientationNED = [0.01, d.pitch[-1][1], 1.5]
      add(m, t + 0.006)
      if torque:
        add(can(packer, d.torque[-1][1]), t + 0.004)
    t += 5
  for number, messages in minutes.items():
    folder = root / f"{route}--{number}"
    folder.mkdir()
    for kind, part in (("rlog", messages), ("qlog", messages[::10])):
      raw = b"".join(m.as_reader().as_builder().to_bytes() for m in part)
      (folder / f"{kind}.zst").write_bytes(zstandard.compress(raw[:-37] if cut and number == max(minutes) else raw))
    os.utime(folder / "rlog.zst", (1798100000 + 60 * number,) * 2)


def read(tmp_path, keep=False):
  return report.analyse(report.gather(str(tmp_path), str(tmp_path / "saved"), keep, say=lambda _: None))


def test_report(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None), (3, 5.8), (4, None), (7, None)], cut=True)
  out = read(tmp_path)
  assert out["ok"], out["why"]
  assert out["saved"] == out["runs"] == 5 and out["part"] == 1
  assert [(r["test"], r["far"]) for r in out["tests"]] == [(1, "done"), (2, "done"), (3, "cut short"), (4, "done"), (7, "done")]
  assert out["values"]["gain_up"] == pytest.approx(0.25, abs=0.05)
  assert out["values"]["gain_down"] == pytest.approx(0.35, abs=0.06)
  assert out["pid"]["period_s"] > 1 and out["timing"]["tap_gap_s"] > 0.3
  assert "Good enough" in report.text(out) and "first half" not in report.text(out)
  assert out["used_torque"] and out["accel_per_nm"] == pytest.approx(0.008, rel=0.1)
  for r in out["tests"]:
    assert 0 < r["torque_idle"] < r["torque_jump"] < 60 and r["torque_low"] < r["torque_high"] < 120
    assert 53 < r["speed_low"] < 60 < r["speed_high"] < 62
    assert abs(r["slope"]) < 1.0
  assert "Motor torque" in report.text(out)


def test_only_reading_writes_nothing(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None)])
  assert read(tmp_path)["saved"] == 2
  assert not (tmp_path / "saved").exists()


def test_tests_outlast_the_drive_logs(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None), (3, 6.5), (4, None)])
  first = read(tmp_path, keep=True)
  names = [x["path"] for x in store.saved(str(tmp_path / "saved"))]
  assert len(names) == 4 and store.progress(str(tmp_path / "saved")) == {1: (1, 2), 2: (1, 2), 3: (0, 1), 4: (1, 2)}
  assert read(tmp_path, keep=True)["saved"] == 4  # not a second time
  for folder in tmp_path.glob("0000*"):
    shutil.rmtree(folder)
  again = read(tmp_path)
  assert again["saved"] == 4 and again["ok"] and again["values"] == pytest.approx(first["values"], abs=0.02)
  assert [r["far"] for r in again["tests"]] == ["done", "done", "first half", "done"]
  assert "3  Medium taps          first half" in report.text(again)


def test_a_test_saved_while_driving_is_not_read_twice(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None)])
  runs = report.collect(str(tmp_path), say=lambda _: None)
  live = replace(runs[0], mono=runs[0].mono + 20_000_000)  # the process may miss the first messages
  store.save(live, str(tmp_path / "saved"))
  assert read(tmp_path)["saved"] == 2


def test_a_later_drive_adds_to_it(tmp_path):
  (tmp_path / "a").mkdir()
  (tmp_path / "b").mkdir()
  write_logs(tmp_path / "a", [(1, None)])
  write_logs(tmp_path / "b", [(2, None), (1, None)], base=90000, route="00000013--abcdef1234", slope=lambda t: 1.5)
  saved = str(tmp_path / "saved")
  report.gather(str(tmp_path / "a"), saved, True, say=lambda _: None)
  out = report.analyse(report.gather(str(tmp_path / "b"), saved, True, say=lambda _: None))
  assert out["saved"] == 3 and out["ok"], out["why"]
  assert sorted(round(r["slope"]) for r in out["tests"]) == [0, 2, 2]


def test_damaged_files_are_skipped(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None)])
  read(tmp_path, keep=True)
  first = store.saved(str(tmp_path / "saved"))[0]["path"]
  with open(first, "w") as f:
    f.write('{"version": 1, "t": [1,')
  (tmp_path / "saved" / "logs_read.json").write_text("nonsense")
  assert len(report.gather(str(tmp_path / "none"), str(tmp_path / "saved"), False, say=lambda _: None)) == 1


def test_noisy_runs_still_count(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None), (4, None)], busy={"turn_signal": True})
  out = read(tmp_path)
  assert out["ok"] and out["runs"] == out["noisy"] == 3 and out["tests"][0]["noisy"] == "turnSignal"
  assert "Test 1 is noisy: turn signal" in report.text(out)


def test_without_torque(tmp_path):
  write_logs(tmp_path, [(1, None), (2, None), (4, None)], torque=False)
  out = read(tmp_path)
  assert out["ok"] and not out["used_torque"] and out["tests"][0]["torque_jump"] is None
  assert "No motor torque" in report.text(out)


def test_motor_torque_bytes():
  packer = CANPacker("tesla_preap")
  for nm in (0, 0.25, 91.75, -72.25, 750, -750):
    assert store.motor_torque(packer.make_can_msg("DI_torque1", 0, {"DI_torqueMotor": nm, "DI_soptState": 7})[1]) == nm
  assert store.motor_torque(bytes([0, 0, 0, 0x10, 0, 0, 0, 0])) is None  # no value
  assert store.motor_torque(b"") is None


def test_empty(tmp_path):
  out = read(tmp_path)
  assert not out["ok"] and "No speed test" in report.text(out)
