"""Speed test through the real car interface: CAN in, stalk frames out."""
import pytest

from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.tests.test_regen_drop import CANCEL, DOWN, ENABLED, UP, Car


class TestCar(Car):
  __test__ = False
  request = None

  def __init__(self, monkeypatch, **kw):
    monkeypatch.setattr(NAPConf, "speed_test_request", property(lambda conf: self.request))
    super().__init__(monkeypatch, **kw)

  def drive(self, seconds, accel=None, until=None, **kw):
    """Cruise pulls the car to its set speed; following asks for its maximum on a clear road."""
    for _ in range(int(seconds * 100)):
      top = self.CS.preapDriverMaxSpeed * (2.23694 if self.units == "MPH" else 3.6)
      if self.cruise == ENABLED:
        self.speed += max(-1.45, min(1.45, 0.67 * (self.set_speed - self.speed))) * 0.01
      self.step(accel=min(0.6, 0.3 * (top - self.speed)) if accel is None else accel, **kw)
      if until is not None and str(self.CS.preapSpeedTest.state) == until:
        return True
    return until is None

  def arm(self, what="run:2:1"):
    self.double_pull()
    self.drive(1)
    self.request = what
    assert self.drive(5, until="ready"), self.CS.preapSpeedTest

  def tap_up(self):
    # the car takes the driver's tap too
    self.step(lever=UP, frames=10)
    self.set_speed += 1

  def begin(self, what="run:2:1"):
    self.arm(what)
    self.tap_up()
    assert self.drive(20, until="running"), self.CS.preapSpeedTest


@pytest.mark.parametrize("units", ["MPH", "KPH"])
@pytest.mark.parametrize("test_id", [1, 2, 3, 4, 7])
def test_runs_and_comes_back(monkeypatch, test_id, units):
  c = TestCar(monkeypatch, mph=60 if units == "MPH" else 100, units=units)
  c.begin(f"run:{test_id}:1")
  start, top = c.set_speed, c.CS.preapDriverMaxSpeed
  c.sent.clear()
  lowest = [start]
  for _ in range(6000):
    c.drive(0.01)
    lowest.append(c.set_speed)
    if str(c.CS.preapSpeedTest.state) == "done":
      break
  assert str(c.CS.preapSpeedTest.state) == "done", c.CS.preapSpeedTest
  assert set(c.sent) == {UP, DOWN} and c.sent.count(UP) == c.sent.count(DOWN)
  assert c.set_speed == start and max(lowest) == start and start - 6 <= min(lowest) < start
  assert c.CS.preapDriverMaxSpeed == pytest.approx(top)   # our steps are not the driver's
  assert c.CS.cruiseState.enabled


def test_following_does_not_step_during_a_test(monkeypatch):
  c = TestCar(monkeypatch)
  c.begin("run:4:1")
  c.sent.clear()
  c.drive(7)
  assert c.sent == [DOWN] * 3  # following wants the speed back up all along
  c.drive(60, until="done")


def test_brake_ends_it(monkeypatch):
  c = TestCar(monkeypatch)
  c.begin("run:1,2,3:1")
  c.drive(1)
  c.brake, c.cruise = True, 1
  c.step()
  c.step()
  assert str(c.CS.preapSpeedTest.state) == "ended" and str(c.CS.preapSpeedTest.reason) == "brake"
  c.brake = False
  c.sent.clear()
  c.drive(10)
  assert str(c.CS.preapSpeedTest.state) == "waiting" and c.CS.preapSpeedTest.test == 1 and not c.sent
  c.double_pull()  # the next stretch: engage, tap up, no page needed
  assert c.drive(5, until="ready")
  c.tap_up()
  assert c.drive(40, until="done") and c.CS.preapSpeedTest.test == 1


def test_driver_stalk_ends_it_and_following_takes_over(monkeypatch):
  c = TestCar(monkeypatch)
  c.begin("run:3:1")
  c.drive(2.55)
  c.step(lever=DOWN, frames=40)  # held longer than our own echo window
  c.set_speed -= 1
  c.drive(0.1)
  assert str(c.CS.preapSpeedTest.state) == "ended" and str(c.CS.preapSpeedTest.reason) == "stalk"
  c.drive(60)
  assert c.set_speed == round(c.CS.preapDriverMaxSpeed * 2.23694)


def test_hard_slowdown_wins(monkeypatch):
  c = TestCar(monkeypatch)
  c.begin("run:3:1")
  c.drive(1.5)
  c.sent.clear()
  c.drive(1.0, accel=-2.5)
  assert str(c.CS.preapSpeedTest.state) == "ended" and str(c.CS.preapSpeedTest.reason) == "slowing"
  assert CANCEL in c.sent and UP not in c.sent and c.CS.cruiseState.enabled


def test_nothing_without_a_request(monkeypatch):
  c = TestCar(monkeypatch)
  c.double_pull()
  c.drive(20)
  assert not c.sent and str(c.CS.preapSpeedTest.state) == "off"


def test_a_crash_in_the_test_leaves_the_car_driving(monkeypatch):
  c = TestCar(monkeypatch)
  c.begin("run:3:1")

  def boom(*a, **k):
    raise RuntimeError("boom")
  monkeypatch.setattr(c.CI.CC.speed_test, "update", boom)
  c.drive(30)
  assert c.CS.cruiseState.enabled and str(c.CS.preapSpeedTest.state) == "off"
  assert c.set_speed == round(c.CS.preapDriverMaxSpeed * 2.23694)


def test_a_car_ahead_and_a_blinking_plan_do_not_stop_it(monkeypatch):
  """Rain: the plan dips and a car shows up for a moment with every swipe of the wiper."""
  c = TestCar(monkeypatch)
  c.arm("run:2:1")
  c.tap_up()
  seen = set()
  for i in range(4000):
    c.drive(0.01, accel=-1.2 if i % 120 < 8 else 0.2)
    seen.add(str(c.CS.preapSpeedTest.state))
    if "done" in seen:
      break
  assert "done" in seen and "ended" not in seen, c.CS.preapSpeedTest
  assert c.CS.preapSpeedTest.step == 10


@pytest.mark.parametrize("mph", [30, 78])
def test_outside_the_old_speed_range(monkeypatch, mph):
  c = TestCar(monkeypatch, mph=mph)
  c.begin("run:1:1")
  assert c.drive(60, until="done"), c.CS.preapSpeedTest
