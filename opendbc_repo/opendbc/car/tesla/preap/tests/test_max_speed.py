"""The comma's maximum and the car's own cruise must agree on what the driver did.

Video, 2026-12-23: a double pull at 47 mph brought cruise back at its old 31 mph and
the comma's MAX went to 31 too. On the highway MAX fell from 75 to 68, and after a
lane change the car did not go back to its speed.
"""
import pytest

from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.tests.test_regen_drop import CANCEL, ENABLED, IDLE, MAIN, STANDBY, UP, Car

DOWN = 32


class RealCar(Car):
  """Stock cruise that also answers the driver's lever, as the car's does: a pull
  resumes the old set speed, up or down moves it (or sets the present speed)."""
  last_lever = IDLE
  max_units = None

  def step(self, accel=0.0, lever=IDLE, frames=1):
    for _ in range(frames):
      if lever != self.last_lever:
        if lever == MAIN and self.cruise == STANDBY and self.set_speed:
          self.cruise = ENABLED
        elif lever == CANCEL:
          self.cruise = STANDBY
        elif lever in (UP, DOWN, 4, 8) and self.cruise == ENABLED:
          self.set_speed += {UP: 1, DOWN: -1, 4: 4, 8: -4}[lever]  # through the first detent: 5 in all
        self.last_lever = lever
      super().step(accel=accel, lever=lever)
    self.max_units = self.CS.preapDriverMaxSpeed * (2.23694 if self.units == "MPH" else 3.6)
    return self.CS

  def pull_twice(self, gap=15):
    for lever, frames in ((IDLE, 10), (MAIN, 10), (IDLE, gap), (MAIN, 10), (IDLE, 10)):
      self.step(lever=lever, frames=frames)


@pytest.mark.parametrize("units, old, speed", [("MPH", 31, 47), ("MPH", 75, 47), ("KPH", 50, 76)])
@pytest.mark.parametrize("gap", [5, 15, 25])
def test_double_pull_takes_the_present_speed_not_the_old_set_speed(monkeypatch, units, old, speed, gap):
  c = RealCar(monkeypatch, mph=speed, units=units)
  c.set_speed = old
  c.pull_twice(gap)
  assert c.CS.cruiseState.enabled
  assert c.max_units == pytest.approx(speed, abs=0.01)
  c.step(frames=250)
  assert c.cruise == ENABLED and c.set_speed == speed
  assert c.CS.cruiseState.enabled and c.max_units == pytest.approx(speed, abs=0.01)
  cancels = [i for i, x in enumerate(c.sent) if x == CANCEL]
  assert len(cancels) <= 2


def test_our_second_cancel_waits_so_the_panda_takes_it_as_ours(monkeypatch):
  c, sent = RealCar(monkeypatch, mph=47), []
  c.set_speed = 31
  for lever, frames in ((IDLE, 10), (MAIN, 10), (IDLE, 15), (MAIN, 10), (IDLE, 300)):
    for _ in range(frames):
      n = len(c.sent)
      c.step(lever=lever)
      sent += [(round(c.t * 100), x) for x in c.sent[n:]]
  first, second = [t for t, x in sent if x == CANCEL]
  assert second - first > 100


def test_brake_while_cruise_is_corrected_leaves_it_off(monkeypatch):
  c = RealCar(monkeypatch, mph=47)
  c.set_speed = 31
  c.pull_twice()
  c.brake = True
  c.cruise = STANDBY
  c.sent.clear()
  c.step(frames=200)
  assert UP not in c.sent and c.cruise == STANDBY


def test_max_follows_every_stalk_move(monkeypatch):
  """With NAPStalkPush at the car's own 5 mph. The other choices: test_stalk_push.py."""
  monkeypatch.setattr(NAPConf, "stalk_push", property(lambda s: 0))
  c = RealCar(monkeypatch, mph=50)
  c.pull_twice()
  c.step(frames=300)
  assert c.set_speed == 50
  for levers, expected in (((UP,), 51), ((UP,), 52), ((UP, 4), 57), ((DOWN,), 56), ((DOWN, 8), 51)):
    c.speed = c.set_speed
    for lever in levers:
      c.step(lever=lever, frames=12)
    c.step(frames=20)
    c.speed = c.set_speed
    c.step(frames=320)
    assert c.set_speed == expected
    assert c.max_units == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("push, full", [(0, 5), (1, 1)])
@pytest.mark.parametrize("units, to_units", [("MPH", 2.23694), ("KPH", 3.6)])
def test_the_drivers_taps_are_added_up_and_nothing_else_is(monkeypatch, units, to_units, push, full):
  """What the held speed limit goes by. Also with MAX at the top speed setting, where MAX itself doesn't show a tap up."""
  monkeypatch.setattr(NAPConf, "stalk_push", property(lambda s: push))
  top = 75 if units == "MPH" else 120
  c = RealCar(monkeypatch, mph=top, units=units)
  c.pull_twice()
  c.step(frames=300)
  assert c.CS.preapDriverMoved == 0 and c.max_units == pytest.approx(top, abs=0.01)
  total = 0
  for levers, step in (((UP,), 1), ((UP, 4), full), ((DOWN,), -1), ((DOWN, 8), -full), ((DOWN,), -1)):
    for lever in levers:
      c.step(lever=lever, frames=12)
    c.step(frames=900)  # a tap right after a step of our own is taken for its echo, by MAX too
    total += step
    assert c.CS.preapDriverMoved * to_units == pytest.approx(total, abs=0.01)
  c.sent.clear()
  c.speed = c.set_speed
  c.step(accel=-0.5, frames=800)
  assert c.sent                                    # our own steps
  c.pull_twice()
  c.step(lever=CANCEL, frames=20)
  c.step(lever=UP, frames=20)                      # cruise is off: not a move of the maximum either
  assert c.CS.preapDriverMoved * to_units == pytest.approx(total, abs=0.01)


def test_cruise_comes_back_and_climbs_after_a_hard_slowdown(monkeypatch):
  c = RealCar(monkeypatch, mph=70)
  c.pull_twice()
  c.step(frames=300)
  c.step(accel=-2.5, frames=100)
  assert c.cruise == STANDBY and c.CS.preapCruiseDropped
  c.speed = 55
  c.step(accel=0.5, frames=300)      # new lane, nobody ahead
  assert c.cruise == ENABLED and not c.CS.preapCruiseDropped
  for _ in range(60):
    c.step(accel=0.5, frames=50)
    c.speed = c.set_speed
  assert c.set_speed == 70 and c.max_units == pytest.approx(70, abs=0.01)


def test_double_pull_after_a_hard_slowdown_keeps_the_maximum(monkeypatch):
  c = RealCar(monkeypatch, mph=70)
  c.pull_twice()
  c.step(frames=300)
  c.step(accel=-2.5, frames=100)
  c.speed = 55
  c.brake = True
  c.step(accel=-1.0, frames=20)
  c.brake = False
  c.pull_twice()
  assert c.max_units == pytest.approx(70, abs=0.01)
  c.step(frames=200)
  assert c.set_speed == 55  # no jump: it climbs from the present speed


def test_maximum_survives_firm_steering_but_not_a_cancel(monkeypatch):
  for lever, expected in ((None, 70), (CANCEL, 55)):
    c = RealCar(monkeypatch, mph=70)
    c.pull_twice()
    c.step(frames=300)
    if lever is None:
      c.CI.CS.engagement.handle_steering_disengage(True, round(c.t * 1000))
    else:
      c.step(lever=lever, frames=10)
    c.speed = 55
    c.step(frames=100)
    c.pull_twice()
    assert c.max_units == pytest.approx(expected, abs=0.01), lever
