"""Lifting off the accelerator: cruise takes over at the speed the car has, unless it has to slow."""
import pytest

from opendbc.car.tesla.preap.tests.test_regen_drop import CANCEL, ENABLED, STANDBY, UP, Car


class Drive(Car):
  """The car's speed follows the foot, cruise, or regen."""
  def __init__(self, monkeypatch, mph=43, top=60, cruise_on=False, **kw):
    super().__init__(monkeypatch, mph=top, **kw)
    self.double_pull()
    if not cruise_on:
      self.step(accel=-2.5, frames=70)  # our own cancel in a hard slowdown
      assert self.cruise == STANDBY
    self.speed, self.top, self.a = mph, top, 0.0
    self.pedal_now = 0.0
    self.sent.clear()
    self.said = []

  def go(self, seconds, pedal=0.0, accel=0.0, seen=None):
    """pedal: percent. accel: mph/s that the foot asks for."""
    for _ in range(round(seconds * 100)):
      self.pedal_now = pedal
      want = accel if pedal > 2 else (0.7 * (self.set_speed - self.speed) if self.cruise == ENABLED else -3.0)
      self.a += (max(-3.0, min(3.0, want)) - self.a) * 0.03
      self.speed = max(0.0, self.speed + self.a * 0.01)
      self.said.append(str(self.step(accel=0.0 if pedal > 2 else min(0.5, 0.3 * (self.top - self.speed))).preapCruiseReturn))
    return self

  def lift(self, pedal=20.0, seconds=0.25, accel=0.0):
    for i in range(round(seconds * 100)):
      self.go(0.01, pedal=pedal * (1 - i / (seconds * 100)), accel=accel)
    return self


@pytest.mark.parametrize("mph", [25, 43, 57])
@pytest.mark.parametrize("cruise_on", [False, True])
def test_no_dip_when_the_foot_comes_up(monkeypatch, mph, cruise_on):
  c = Drive(monkeypatch, mph=mph, cruise_on=cruise_on)
  if cruise_on:
    c.set_speed = mph - 6  # the driver went faster than the car's cruise was set
  c.go(4, pedal=20)
  assert c.cruise == ENABLED and c.set_speed == mph  # already waiting under the foot
  c.lift().go(1)
  assert min(mph - 0.5, c.speed) == mph - 0.5 and c.cruise == ENABLED
  c.go(20)
  assert c.speed > min(mph + 4, 59) and c.set_speed <= 60  # and climbs to the driver's maximum, not past it


@pytest.mark.parametrize("mph", [25, 43])
def test_accelerating_foot_sets_the_speed_of_that_moment(monkeypatch, mph):
  c = Drive(monkeypatch, mph=mph - 6)
  while c.speed < mph:
    c.go(0.1, pedal=25, accel=2.5)
  assert c.sent == []  # nothing while the speed still changes
  c.lift(pedal=25, accel=1.0).go(0.6)
  assert c.cruise == ENABLED and abs(c.set_speed - mph) <= 1.5 and c.speed > mph - 0.5


def test_car_that_takes_no_set_with_the_pedal_down(monkeypatch):
  c = Drive(monkeypatch)
  c.refuses_under_foot = True
  c.go(12, pedal=20)
  tries = c.sent.count(UP)
  assert 0 < tries <= 12 and c.cruise == STANDBY
  c.go(20, pedal=20)
  assert c.sent.count(UP) == tries  # learned
  c.lift().go(0.3)
  assert c.cruise == ENABLED and c.speed > 42


def test_red_light_seen_with_the_foot_down(monkeypatch):
  # the drive of 2026-12-24 13:49: cruise off, steady at 43, then slowing with a light
  # foot for a light and braking cars. The planned stop comes and goes.
  c = Drive(monkeypatch)
  c.go(5, pedal=20)
  assert c.said.count("ready") <= 300 and c.cruise == ENABLED
  c.stop_ahead = True
  c.go(1.5, pedal=20)
  assert c.cruise == STANDBY and c.sent[-1] == CANCEL
  c.said.clear()
  for stop in (True, False, True, False, True):
    c.stop_ahead = stop
    c.go(1.5, pedal=5, accel=-1.5)
  assert set(c.said) == {"slowingStop"}
  c.lift(pedal=5).go(2)
  assert c.cruise == STANDBY and "ready" not in c.said and c.CS.cruiseState.enabled
  # green again: it takes over as ever
  c.stop_ahead = False
  while c.speed < 30:
    c.go(0.5, pedal=20, accel=2)
  c.go(4, pedal=20).lift().go(1)
  assert c.cruise == ENABLED and c.set_speed >= 30


def test_one_noisy_frame_is_no_stop(monkeypatch):
  c = Drive(monkeypatch)
  for i in range(60):
    c.stop_ahead = i % 10 == 0
    c.go(0.05, pedal=20)
  assert not {"slowingStop", "slowingLead"} & set(c.said)
  c.lift().go(0.5)
  assert c.cruise == ENABLED


def test_slower_car_ahead_keeps_regen(monkeypatch):
  c = Drive(monkeypatch)
  c.targets = [45.0, 8.0, -1.0, 0.1]
  c.go(3, pedal=20).lift().go(1)
  assert c.cruise == STANDBY and UP not in c.sent and "slowingLead" in c.said and "ready" not in c.said
  # one that drives as fast is no reason
  c = Drive(monkeypatch)
  c.targets = [60.0, 19.3, 0.0, 1.5]
  c.go(3, pedal=20).lift().go(1)
  assert c.cruise == ENABLED


def test_brake_ends_it(monkeypatch):
  c = Drive(monkeypatch)
  c.go(4, pedal=20)
  c.brake = True
  c.go(0.5)
  c.brake = False
  c.sent.clear()
  c.go(3, pedal=20).lift().go(5)
  assert c.sent == [] and c.cruise == STANDBY and c.CS.cruiseState.enabled


def test_not_below_18_and_not_steering_only(monkeypatch):
  c = Drive(monkeypatch, mph=16)
  c.go(4, pedal=10).lift().go(1)
  assert c.sent == []
  c = Drive(monkeypatch)
  c.CI.CS.engagement.enableLongControl = False
  c.go(4, pedal=20).lift().go(1)
  assert c.sent == []


def test_faster_than_the_maximum_leaves_cruise_alone(monkeypatch):
  c = Drive(monkeypatch, mph=70, top=60, cruise_on=True)
  c.go(5, pedal=30)
  assert CANCEL not in c.sent and c.set_speed == 60


def test_ready_is_said_for_a_moment_only(monkeypatch):
  c = Drive(monkeypatch, mph=30)
  c.refuses_under_foot = True
  c.go(20, pedal=20)
  assert 0 < c.said.count("ready") <= 300


def test_messages_do_not_contradict_the_pedal(monkeypatch):
  # full regen is not what happens while the driver accelerates
  c = Drive(monkeypatch, mph=30)
  c.go(1, pedal=20)
  assert c.CS.preapCruiseDropped or c.cruise == ENABLED
  assert c.CS.gasPressed
