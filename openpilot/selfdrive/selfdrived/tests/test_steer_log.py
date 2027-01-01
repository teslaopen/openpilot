import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

import zstandard as zstd

from openpilot.cereal import messaging
from openpilot.selfdrive.selfdrived.steer_check import CURVATURE_TO_WHEEL
from tools.scripts import steer_log


def drive(wheel_stops: bool, hands: bool = False, hz: int = 100, seconds: int = 20, exposure: float | None = None) -> bytes:
  """The car is sent into a slow curve. The wheel follows, or stops following at 8 s."""
  events: list = []

  def add(name: str, t: float, **values):
    m = messaging.new_message(name)
    m.logMonoTime = int((1000 + t) * 1e9)
    part = getattr(m, name)
    for k, v in values.items():
      setattr(part, k, v)
    return m
  for i in range(seconds * hz):
    t = i / hz
    sent = max(0.0, t - 4.0) * 2.0
    wheel = min(sent, 8.0) if wheel_stops else sent
    events += [add("carControl", t, latActive=True), add("selfdriveState", t, enabled=True)]
    m = add("carOutput", t)
    m.carOutput.actuatorsOutput.curvature = sent / CURVATURE_TO_WHEEL
    events += [m, add("controlsState", t, curvature=wheel / CURVATURE_TO_WHEEL),
               add("carState", t, vEgo=25.0, steeringPressed=hands, steerFaultTemporary=hz == 100 and t > 8)]
    if exposure is not None:
      events.append(add("wideRoadCameraState", t, exposureValPercent=exposure))
  return b"".join(m.to_bytes() for m in events)


class TestSteerLog(unittest.TestCase):
  def run_on(self, **segments: dict[str, bytes]) -> str:
    with tempfile.TemporaryDirectory() as folder:
      for name, files in segments.items():
        os.makedirs(os.path.join(folder, f"0000--{name}--0"))
        for file, data in files.items():
          with open(os.path.join(folder, f"0000--{name}--0", file), "wb") as f:
            f.write(zstd.compress(data))
      out = io.StringIO()
      with mock.patch.object(sys, "argv", ["steer_log.py", folder]), contextlib.redirect_stdout(out):
        steer_log.main()
      return out.getvalue()

  def test_the_wheel_stops(self):
    out = self.run_on(bad={"qlog.zst": drive(True, hz=10), "rlog.zst": drive(True)}, good={"qlog.zst": drive(False, hz=10)})
    assert out.count("WOULD HAVE WARNED") == 1 and "bad" in out and "good" not in out
    assert "reports a steering fault" in out and "2 recorded minutes" in out and "Warnings: 1" in out

  def test_small_log_alone(self):
    out = self.run_on(bad={"qlog.zst": drive(True, hz=10)})
    assert out.count("WOULD HAVE WARNED") == 1 and "steering fault" not in out

  def test_the_driver_holds_the_wheel(self):
    out = self.run_on(held={"qlog.zst": drive(True, hands=True, hz=10), "rlog.zst": drive(True, hands=True)})
    assert "Warnings: 0" in out and "WOULD" not in out

  def test_light(self):
    day, street = drive(False, hz=10, exposure=0.1), drive(False, hz=10, exposure=8.0)
    out = self.run_on(day={"qlog.zst": day}, street={"qlog.zst": street}, street_again={"qlog.zst": street})
    assert "0 to 0.3 %: 33% of the time" in out and "4 to 10 %: 67% of the time" in out and "10 to 30 %: 0% of the time" in out

  def test_cut_off_and_empty(self):
    data = drive(False, hz=10)
    out = self.run_on(cut={"qlog.zst": data[:-9]}, empty={"qlog.zst": b""}, none={})
    assert "Warnings: 0" in out and "2 recorded minutes" in out


if __name__ == "__main__":
  unittest.main()
