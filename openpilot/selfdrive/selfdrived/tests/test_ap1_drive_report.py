"""The drive report against drives with a known answer."""
import contextlib
import io
import math
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import zstandard as zstd

from openpilot.cereal import messaging
from tools.scripts import ap1_drive_report

MPH = 0.44704


def drive(seconds=90, hz=20, off=0.0, weave=0.0, period=5.0, lag=0.1, curve=0.0, inside=0.0, short=1.0, chosen=0, hand=False):
  """off: m to the right of the middle."""
  events, rng = [], np.random.default_rng(1)
  noise = np.convolve(rng.normal(0, 2e-4, seconds * hz + 200), np.ones(8) / 8, "same")

  def add(name, t, *size):
    m = messaging.new_message(name, *size)
    m.logMonoTime = int((1000 + t) * 1e9)
    events.append(m)
    return getattr(m, name)
  add("initData", 0).params.init("entries", 1)[0] = {"key": "DrivingLaneOffsetCm", "value": str(chosen).encode()}
  for i in range(seconds * hz):
    t = i / hz
    in_curve = 40 < t < 60
    ask = lambda k: (curve if 40 < k / hz < 60 else 0.0) + noise[k + 100]  # noqa: E731
    add("carControl", t).latActive = True
    add("selfdriveState", t).enabled = True
    cs = add("carState", t)
    cs.vEgo, cs.steeringPressed = 30.0, hand
    c = add("controlsState", t)
    c.desiredCurvature, c.curvature = float(ask(i)), float(ask(i - round(lag * hz)) * short)
    place = off + weave * math.sin(2 * math.pi * t / period) + (inside * math.copysign(1, curve) if in_curve else 0.0)
    m = add("drivingModelData", t)
    m.laneLineMeta.leftY, m.laneLineMeta.rightY = -1.8 - place, 1.8 - place
    m.laneLineMeta.leftProb = m.laneLineMeta.rightProb = 0.9
  return b"".join(m.to_bytes() for m in events)


class TestDriveReport(unittest.TestCase):
  def report(self, **kwargs) -> str:
    with tempfile.TemporaryDirectory() as folder:
      os.makedirs(os.path.join(folder, "0000--a--0"))
      with open(os.path.join(folder, "0000--a--0", "rlog.zst"), "wb") as f:
        f.write(zstd.compress(drive(**kwargs)))
      out = io.StringIO()
      with mock.patch.object(sys, "argv", ["ap1_drive_report.py", folder]), contextlib.redirect_stdout(out):
        ap1_drive_report.main()
      return out.getvalue()

  def test_a_good_drive(self):
    out = self.report()
    for words in ("1 minutes, 1 of them with the full log", "As chosen", "0% of the time more than 12 cm", "told to.\n", "Curves: none",
                  "would have warned 0 times"):
      assert words in out, (words, out)

  def test_where_in_the_lane(self):
    out = self.report(off=-0.25)
    assert "25 cm left of the middle" in out and "It sits 25 cm left" in out and "Lane position right by 20 cm" in out
    assert "As chosen" in self.report(off=0.2, chosen=20)
    out = self.report(off=0.0, chosen=20)
    assert "20 cm left of what you chose" in out and "Lane position right by 20 cm" in out

  def test_weaving_and_a_late_car(self):
    out = self.report(weave=0.25, period=5.0, lag=0.5)
    assert "swings of 25 cm" in out and "100% of the time" in out and "every 5 s" in out
    assert "0.50 s after it is told to. That is late" in out
    assert "0.10 s after it is told to.\n" in self.report(lag=0.1)

  def test_curves(self):
    out = self.report(curve=2.0 / 900, inside=0.3)
    assert "Curves: 1, up to 2." in out and "cuts them by 30 cm" in out and "as much as asked" in out
    out = self.report(curve=-2.0 / 900, inside=-0.4, short=0.8)
    assert "runs wide by 40 cm" in out and "20% less than asked" in out

  def test_a_hand_on_the_wheel_says_nothing(self):
    out = self.report(off=0.5, weave=0.4, hand=True)
    assert "no answer" in out and "Lane position" not in out

  def test_nothing(self):
    with tempfile.TemporaryDirectory() as folder:
      out = io.StringIO()
      with mock.patch.object(sys, "argv", ["x", folder]), contextlib.redirect_stdout(out):
        ap1_drive_report.main()
    assert "No drives found" in out.getvalue()
