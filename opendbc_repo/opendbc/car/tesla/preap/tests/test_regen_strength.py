"""Regen is measured all through the drive, and decides when slowing for a stop starts."""
import math

import pytest

from opendbc.car.tesla.preap import regen_stop
from opendbc.car.tesla.preap.regen_strength import G, UNKNOWN, RegenStrength, drag, expected
from opendbc.car.tesla.preap.stalk_acc import STOP_SURE_FRAMES, StalkACC

MPH = 0.44704


def slow_down(s, share, mph=(45, 8), pitch=0.0, coasting=True, tells_pitch=True):
  """One slowdown with the foot off."""
  v = mph[0] * MPH
  s.update(v, 0.0, False, pitch if tells_pitch else None)
  a = 0.0
  for _ in range(6000):
    if v <= mph[1] * MPH:
      break
    a += (-(share * expected(v) + drag(v) + G * math.sin(pitch)) - a) * 0.01 / 0.3
    v += a * 0.01
    s.update(v, a, coasting, pitch if tells_pitch else None)
  s.update(v, 0.0, False, pitch if tells_pitch else None)
  return s


@pytest.mark.parametrize("share", [0.2, 0.5, 1.0])
def test_one_slowdown_is_enough(share):
  s = slow_down(RegenStrength(), share)
  assert s.measured
  for mph in (15, 25, 35):
    assert abs(s.share(mph * MPH) - share) < 0.12


def test_warms_up_in_the_course_of_the_drive():
  s = RegenStrength()
  for share in (0.2, 0.4, 0.7, 1.0):
    slow_down(s, share)
    assert abs(s.share(30 * MPH) - share) < 0.12


def test_the_end_of_a_stop_does_not_decide_about_the_start_of_the_next():
  s = slow_down(RegenStrength(), 1.0)
  before = s.accel(45 * MPH)
  slow_down(s, 0.3, mph=(14, 7))   # a car whose regen ends early
  assert abs(s.accel(45 * MPH) - before) < 0.02 and s.share(8 * MPH) < 0.5


def test_a_hill_is_not_strong_or_weak_regen():
  for pitch in (-0.04, 0.04):
    s = slow_down(RegenStrength(), 0.6, pitch=pitch)
    for _ in range(1000):
      s.update(20.0, 0.0, False, 0.0)  # flat again
    assert abs(s.share(30 * MPH) - 0.6) < 0.1
  flat, down, up = RegenStrength(), RegenStrength(), RegenStrength()
  for _ in range(1000):
    down.update(20.0, 0.0, False, -0.04)
    up.update(20.0, 0.0, False, 0.04)
  assert down.accel(15.0) < flat.accel(15.0) - 0.35 and flat.accel(15.0) < up.accel(15.0) < flat.accel(15.0) + 0.25


def test_careful_until_measured():
  s = RegenStrength()
  assert not s.measured and s.share(20.0) == UNKNOWN < 1.0
  slow_down(s, 1.0, mph=(60, 48))
  assert s.measured and s.share(10 * MPH) < 0.9        # says little about the last part
  slow_down(s, 1.0, coasting=False)                    # a pedal or cruise: says nothing
  assert s.share(10 * MPH) < 0.9


def test_wrong_numbers_change_nothing():
  s = slow_down(RegenStrength(), 0.5)
  before = s.used
  for a in (None, float("nan"), float("inf")):
    s.update(15.0, a, True, float("nan"))
  assert s.used == before and math.isfinite(s.accel(15.0)) and s.accel(0.0) >= 0.0


class Drive:
  """45 mph and cruise on, up to a stop that the model plans or a car that stands."""
  def __init__(self, share, light, mph=45, gap=260.0, measured=True, wanted=-0.2):
    self.acc, self.share, self.light, self.wanted = StalkACC(), share, light, wanted
    if measured:
      slow_down(self.acc.strength, share)
    self.v, self.gap, self.cruise, self.set, self.a, self.t = mph * MPH, gap, True, float(mph), 0.0, 0
    self.off_at = self.first_tap = None
    self.loud, self.max = [], float(mph)

  def run(self, seconds, planned=lambda t: True):
    for _ in range(round(seconds * 100)):
      seen = planned(self.t / 100)
      target = (self.gap, 0.0, 0.0, 0.0 if self.light else 1.5)
      button = self.acc.update(frame=self.t, active=True, accel=self.wanted if seen else 0.4, v_ego_units=self.v / MPH, set_speed_units=self.set,
                               max_speed_units=self.max, speed_units="MPH", di_cruise_state="ENABLED" if self.cruise else "STANDBY", gas_pressed=False,
                               brake_pressed=False, a_ego=self.a, stop_ahead=self.light and seen, stop_targets=(target,) if seen else (), pitch=0.0)
      if button is not None:
        self.set += {32: -1, 16: 1}[button]
        if self.first_tap is None:
          self.first_tap = self.t / 100
      if self.acc.cancel_request:
        self.cruise = False
        self.off_at = self.off_at or self.gap
      if self.acc.resume_request:
        self.cruise, self.set = True, float(round(self.v / MPH))
      if self.acc.brake_now:
        self.loud.append(self.t / 100)
      regen = self.share * expected(self.v) + drag(self.v)
      want = -min(regen, max(0.0, 0.3 * (self.v / MPH - self.set))) if self.cruise else -regen
      self.a += (want - self.a) * 0.01 / 0.4
      self.v = max(0.0, self.v + self.a * 0.01)
      self.gap -= self.v * 0.01
      self.t += 1
      if self.gap < 1.0 or self.v < 0.2:
        break
    return self


@pytest.mark.parametrize("light", [True, False])
def test_weak_regen_starts_earlier_than_strong(light):
  weak, strong = Drive(0.4, light).run(60), Drive(1.1, light).run(60)
  assert weak.off_at > strong.off_at + 40
  assert not strong.loud and strong.v < 1.0 and strong.gap < 40   # not far away from it either


def test_not_measured_yet_counts_as_weak():
  assert Drive(1.0, False, measured=False).run(60).off_at > Drive(1.0, False).run(60).off_at + 10


def test_taps_down_at_once_when_the_model_only_wants_to_roll():
  d = Drive(1.0, True, wanted=-0.1).run(5)
  assert d.first_tap < 0.2 and d.v < 44 * MPH and d.cruise


def test_false_stops_never_switch_cruise_off():
  # three mistakes that would need full regen if they were true
  d = Drive(1.0, True, gap=110.0)

  def planned(t):
    if t % 4 > STOP_SURE_FRAMES / 100 - 0.05:
      return False
    d.gap = max(d.gap, 100.0)
    return t < 12
  d.run(12, planned)
  assert d.off_at is None and d.v > 38 * MPH


def test_a_stop_that_needs_it_gets_full_regen_soon():
  d = Drive(1.0, True, gap=150.0).run(3)
  assert not d.cruise and 100.0 < d.off_at < 130.0


def test_waiting_until_sure_is_not_an_alarm_while_regen_still_has_time():
  d = Drive(1.0, True, gap=190.0, wanted=-1.2).run(60)
  assert d.v < 1.0 and not d.loud


def test_strength_outlasts_openpilot_off_and_is_shared():
  acc = StalkACC()
  slow_down(acc.strength, 0.4)
  acc.reset()
  assert acc.strength.measured and acc.regen_stop.strength is acc.strength is acc.handover.road.strength
  # measured with openpilot off as well
  acc, v = StalkACC(), 45 * MPH
  for i in range(600):
    a = -(0.5 * expected(v) + drag(v)) * min(1.0, i / 50)
    v += a * 0.01
    acc.update(frame=i, active=False, accel=0.0, v_ego_units=v / MPH, set_speed_units=None, max_speed_units=None, speed_units="MPH",
               di_cruise_state="STANDBY", gas_pressed=True, foot=False, brake_pressed=False, a_ego=a)
  assert acc.strength.measured and abs(acc.strength.share(v) - 0.5) < 0.1
  assert regen_stop.RegenStop().strength is not acc.strength
