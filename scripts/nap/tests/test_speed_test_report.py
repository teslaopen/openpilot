"""Speed test report on files like the comma writes them: rlog.zst and qlog.zst, one folder a minute."""
import os

import pytest
import zstandard

from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap.tests.test_speed_test import Drive, FakeCar
from openpilot.cereal import messaging
from scripts.nap import speed_test_report as report


def write_logs(root, tests, cut=False):
  """tests: (test id, seconds until a car ahead shows up or None)."""
  minutes: dict[int, list] = {}
  t = 0.0

  def add(m, when):
    m.logMonoTime = int((1000 + when) * 1e9)
    minutes.setdefault(int(when // 60), []).append(m)

  for i, (test_id, lead_after) in enumerate(tests):
    d = Drive(five_down=False, car=FakeCar(seed=i, hill=0.02))
    d.start(test_id)
    begun = d.frame
    while d.test.state != st.OFF and d.frame - begun < 6000:
      sent = len(d.sent)
      d.tick(lead=lead_after is not None and d.frame - begun > lead_after * 100)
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


def test_empty(tmp_path):
  out = report.analyse(report.collect(str(tmp_path), say=lambda _: None))
  assert not out["ok"] and "No finished" in report.text(out)
