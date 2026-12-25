"""What the brake does to the steering, with "When you brake" on each choice: every order of brake, speed and pull.

Keep: never. Pause low: off as soon as a press is held at or below the limit, also when the car slows down to it, and it stays
off until a pull. Brake off: every press. A brake that was already down at the pull counts from its next press: that pull was
meant. (Asked for by Robot, from reports about other forks where the pause flickered at a stop or was skipped.)
"""
import random

import pytest

from opendbc.car.tesla.preap.engagement import PreAPEngagement
from opendbc.car.tesla.preap.nap_params import BRAKE_KEEP_STEERING, BRAKE_PAUSE_BELOW_SPEED, BRAKE_STEERING_OFF

KEEP, PAUSE, OFF = BRAKE_KEEP_STEERING, BRAKE_PAUSE_BELOW_SPEED, BRAKE_STEERING_OFF
MPH = 0.44704
LIMIT = 15.0  # mph
MAIN = 2


class Drive:
  """No pedal box: the car's own cruise. 100 steps a second."""
  def __init__(self, behavior, stays_on=True):
    self.e = PreAPEngagement(double_pull_enabled=True, double_pull_window_ms=400)
    self.behavior, self.stays_on = behavior, stays_on
    self.t, self.lever = 100000, 0

  def step(self, mph=30.0, brake=False, lever=0, frames=1, cruise="STANDBY"):
    for _ in range(frames):
      self.t += 10
      self.e.process_buttons(cruise_buttons=lever, prev_cruise_buttons=self.lever, curr_time_ms=self.t, v_ego=mph * MPH, speed_units="MPH",
                             use_pedal=False, pedal_long_allowed=False, long_control_allowed=True, real_brake_pressed=brake,
                             di_cruise_state=cruise, steering_stays_on=self.stays_on, brake_behavior=self.behavior,
                             steering_pause_speed_ms=LIMIT * MPH)
      self.lever = lever
    return self.steering

  def pull(self, mph=30.0, brake=False, times=2):
    for _ in range(times):
      self.step(mph, brake, MAIN, 8)
      self.step(mph, brake, 0, 8)
    return self

  @property
  def steering(self):
    return self.e.cruiseEnabled


def test_at_a_standstill_it_goes_off_once_and_stays_off():
  d = Drive(PAUSE).pull()
  seen = [d.step(mph, True) for mph in (20, 16, 15.1, 15.0, 10, 0)]
  assert seen == [True, True, True, False, False, False]
  for brake in (True, False, True, False) * 50:  # a foot that comes and goes at the light
    assert not d.step(0, brake, frames=3)
  assert not d.step(40, False, frames=100)
  assert d.pull(40).steering


def test_a_brake_already_down_at_the_pull():
  for behavior in (KEEP, PAUSE, OFF):
    d = Drive(behavior)
    d.step(0, True, frames=20)
    assert d.pull(0, brake=True).steering
    assert d.step(0, True, frames=300)
    d.step(0, False)
    assert d.step(0, True) == (behavior == KEEP)


def test_held_over_the_limit_both_ways():
  d = Drive(PAUSE).pull()
  assert d.step(40, True, frames=50) and d.step(16, True, frames=50)
  assert d.step(40, True, frames=50)  # downhill, still held
  assert not d.step(14, True)
  d = Drive(PAUSE).pull(10)           # pulled below the limit
  assert d.step(10, False, frames=50) and not d.step(10, True)


def test_two_quick_presses():
  for behavior, first, second in ((KEEP, True, True), (PAUSE, True, False), (OFF, False, False)):
    d = Drive(behavior).pull()
    assert d.step(30, True, frames=2) == first
    d.step(30, False, frames=2)
    assert d.step(14, True, frames=1) == second


def test_the_cars_cruise_is_told_to_stop_with_the_steering():
  for behavior in (PAUSE, OFF):
    d = Drive(behavior).pull()
    d.step(14, False, cruise="ENABLED", frames=5)
    d.e.preap_cc_cancel_needed = False
    d.step(14, True, cruise="ENABLED")
    assert not d.steering and d.e.preap_cc_cancel_needed


@pytest.mark.parametrize("behavior", [KEEP, PAUSE, OFF])
@pytest.mark.parametrize("stays_on", [True, False])
def test_any_order(behavior, stays_on):
  """Against the rule in the first lines of this file, written out a second time."""
  rng = random.Random(behavior * 2 + stays_on)
  counts = KEEP if behavior == KEEP and stays_on else PAUSE if behavior == PAUSE and stays_on else OFF
  for _ in range(60):
    d, mph, brake, want, fresh_press = Drive(behavior, stays_on), 30.0, False, False, False
    for _ in range(120):
      if not want and rng.random() < 0.1:
        d.pull(mph, brake)
        want, fresh_press = True, False
        assert d.steering
      mph = max(0.0, min(60.0, mph + rng.uniform(-6, 5)))
      before, brake = brake, rng.random() < (0.85 if brake else 0.15)
      fresh_press = brake and (fresh_press or not before)
      if fresh_press and (counts == OFF or (counts == PAUSE and mph <= LIMIT)):
        want = False
      assert d.step(mph, brake) == want, (mph, brake)
