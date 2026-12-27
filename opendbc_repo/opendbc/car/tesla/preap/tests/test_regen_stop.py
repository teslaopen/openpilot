"""The brake alarm waits for regen only when regen really stops the car in time."""
import math

import pytest

from opendbc.car.tesla.preap import regen_stop
from opendbc.car.tesla.preap.regen_stop import RegenStop, regen_accel
from opendbc.car.tesla.preap.stalk_acc import StalkACC

MPH = 0.44704


class Drive:
  """Cruise off or on, a stock cruise that only cancels, and a planner that always wants the same."""
  def __init__(self, mph, gap, lead_mph=0.0, lead_accel=0.0, regen=1.0, fades_at=None, cruise=False, accel=-1.2, seen=lambda t: True):
    self.acc, self.v, self.gap, self.vl, self.al = StalkACC(), mph * MPH, gap, lead_mph * MPH, lead_accel
    self.regen, self.fades_at, self.cruise, self.accel, self.seen = regen, fades_at, cruise, accel, seen
    self.t, self.a, self.brake, self.loud, self.soon = 0.0, 0.0, 0.0, [], []
    self.planned = False  # the model plans a stop and there is no car ahead
    self.acc.update(**self._args(cruise=True, accel=0.0))  # following was on
    if not cruise:  # and has cancelled cruise
      self.acc.regen_drop, self.acc.drop_seen, self.acc.cancel_frame = True, True, 0

  def _args(self, cruise, accel):
    return dict(frame=round(self.t * 100), active=True, accel=accel, v_ego_units=self.v / MPH,
                set_speed_units=max(18.0, round(self.v / MPH)), max_speed_units=65.0, speed_units="MPH",
                di_cruise_state="ENABLED" if cruise else "STANDBY", gas_pressed=False, brake_pressed=self.brake > 0,
                a_ego=self.a, stop_ahead=self.planned,
                stop_targets=((self.gap, self.vl, self.al, 0.0 if self.planned else 1e-3),) if self.seen(self.t) else ())

  def run(self, seconds, brakes_after=None):
    for _ in range(round(seconds * 100)):
      self.t += 0.01
      self.acc.update(**self._args(self.cruise, self.accel))
      if self.acc.cancel_request or self.v < 17 * MPH:
        self.cruise = False
      if self.acc.brake_now:
        self.loud.append(self.t)
      if self.acc.brake_soon:
        self.soon.append(self.t)
      if brakes_after is not None and self.loud and self.t - self.loud[0] > brakes_after:
        self.brake = 4.0
      regen = self.regen * regen_accel(self.v)
      if self.fades_at is not None and self.v < self.fades_at * MPH:
        regen = 0.1
      want = -(max(self.brake, 0.5 if self.cruise else regen))
      self.a += (want - self.a) * 0.01 / 0.4
      self.v = max(0.0, self.v + self.a * 0.01)
      self.vl = max(0.0, self.vl + self.al * 0.01)
      self.gap += (self.vl - self.v) * 0.01
      if self.v == 0:
        break
    return self


def test_no_alarm_below_18_mph_while_regen_stops_the_car():
  # what the driver reported: cruise off, slowing on regen, and it shouted all the way
  d = Drive(18, 60).run(20)
  assert not d.loud
  assert d.v < 2.0 and d.gap > 3.0


def test_steady_slowing_is_no_proof():
  # it slows well at 15 mph, but regen fades and the car ahead stands too close
  d = Drive(18, 24).run(2.5)
  assert d.a < -0.8 and d.loud
  d = Drive(18, 24).run(20, brakes_after=1.0)
  assert d.v == 0 and d.gap > 2.0


@pytest.mark.parametrize("mph,gap,lead_mph,lead_accel", [
  (17, 25, 0, 0), (30, 50, 0, 0), (45, 110, 0, 0), (60, 200, 0, 0), (45, 35, 45, -3.5), (65, 60, 65, -3),
])
@pytest.mark.parametrize("cruise", [False, True])
def test_alarm_leaves_time_to_brake_when_regen_can_not_do_it(mph, gap, lead_mph, lead_accel, cruise):
  d = Drive(mph, gap, lead_mph, lead_accel, cruise=cruise, accel=-3.0).run(40, brakes_after=1.2)
  assert d.loud and d.gap > 1.5 and d.v == 0


@pytest.mark.parametrize("mph,gap", [(18, 50), (30, 90), (45, 180)])
@pytest.mark.parametrize("regen,fades_at", [(0.35, None), (0.0, None), (1.0, 14), (1.0, 9)])
def test_alarm_comes_when_regen_is_weaker_than_expected(mph, gap, regen, fades_at):
  # a full or cold battery, or regen that fades earlier than the assumed curve
  d = Drive(mph, gap, regen=regen, fades_at=fades_at).run(60, brakes_after=1.2)
  assert d.v < 0.2 and d.gap > 0.5
  if d.gap < 5:
    assert d.loud


def test_calm_cue_comes_before_the_last_part():
  d = Drive(18, 45).run(20)
  assert d.soon and not (d.loud and d.loud[0] < d.soon[0])


def test_second_brake_of_the_car_ahead():
  d = Drive(18, 25, 18, 0.0, accel=-0.8).run(2)
  assert not d.loud
  d.al = -4.0
  d.run(20, brakes_after=1.2)
  assert d.loud and d.gap > 1.0


def test_a_lead_the_camera_loses_is_not_forgotten():
  d = Drive(35, 60, seen=lambda t: t % 2 < 1.0, accel=-2.5).run(20, brakes_after=1.2)
  assert d.loud[0] < 1.0 and d.gap > 2.0
  # nothing known about the distance: the alarm works as it did without this
  d = Drive(18, 60, seen=lambda t: False).run(1)
  assert d.loud


def test_car_ends_cruise_by_itself():
  # below its minimum the car drops cruise without our cancel: the same watch goes on
  d = Drive(19, 22, cruise=True, accel=-0.4)
  d.regen = 0.3
  d.accel = -1.0
  d.run(20, brakes_after=1.2)
  assert d.loud and d.gap > 1.0
  # the driver's brake ends it
  d = Drive(19, 60, cruise=True, accel=-0.4).run(3)
  assert not d.cruise and d.acc.regen_drop
  d.brake = 1.0
  d.run(0.1)
  assert not d.acc.regen_drop and not d.acc.brake_now
  d.brake, d.accel, d.v = 0.0, 0.5, 25 * MPH
  d.run(3)
  assert not d.acc.regen_drop and not d.acc.resume_request


def test_regen_comes_before_the_alarm():
  # a stop that cruise can not do and regen can: cruise goes off at once, nobody has to brake
  d = Drive(35, 130, cruise=True, accel=-0.9).run(1.0)
  assert not d.cruise and d.acc.regen_drop and not d.loud


def test_a_stop_only_the_model_sees_waits_a_moment():
  # it may be a mistake: 1.5 s more on cruise, tapping down, and regen still does it without the alarm
  d = Drive(35, 130, cruise=True, accel=-0.9)
  d.planned = True
  d.run(1.4)
  assert d.cruise and not d.acc.cancel_request
  d.run(0.6)
  assert not d.cruise and d.acc.regen_drop and not d.loud


def test_ordinary_traffic_keeps_cruise():
  # closing on a slower car, a cut-in, and a car just seen whose acceleration starts out rough
  for d in (Drive(65, 120, 60, cruise=True, accel=-0.6), Drive(65, 45, 65, cruise=True, accel=-0.6), Drive(72, 140, 65, cruise=True, accel=-0.6)):
    d.al = 0.0
    real = d._args
    d._args = lambda cruise, accel, real=real, d=d: real(cruise, accel) | dict(stop_targets=((d.gap, d.vl, -3.0 if d.t < 1.0 else 0.0, 0.1),))
    d.run(2.5)
    assert d.cruise and not d.loud


def test_a_car_just_seen_that_really_brakes_counts():
  s = RegenStop()
  vl = 25.0
  for i in range(100):
    vl -= 0.04
    s.update(28.0, -0.5, [(45.0 - i * 0.05, vl, -4.0, 0.0)], True, False)
  assert s.level == regen_stop.BRAKE


def test_measured_regen_counts():
  s = RegenStop()
  assert s.scale < 1.0
  for _ in range(400):
    s.update(15.0, -0.3, [], True, False)
  assert s.scale < 0.25
  for _ in range(400):
    s.update(15.0, -regen_accel(15.0), [], True, False)
  assert abs(s.scale - 1.0) < 0.05
  learned = s.scale
  s.update(15.0, -0.2, [], False, True)  # cruise on: says nothing about regen
  assert s.scale == learned


def test_curve_fades_to_nothing():
  speeds = [x * 0.5 for x in range(1, 80)]
  assert all(0 < regen_accel(v) < 2.0 and math.isfinite(regen_accel(v)) for v in speeds)
  assert regen_accel(1.0) < 0.3


def test_a_chosen_short_gap_warns_as_soon_as_regen_will_not_do():
  # traffic slows from 65 mph a little harder than regen can, 1 s ahead. A car that only cut in keeps the usual alarm
  first, hit = {}, {}
  for short in (False, True):
    d = Drive(65, 29, lead_mph=65, lead_accel=-1.5, regen=0.8, cruise=True, accel=-0.45)
    d.acc.regen_stop.short_gap = short
    d.t = 0.01
    while d.gap > 0 and d.t < 20:
      d.run(0.1)
    first[short], hit[short] = d.loud[0], d.t
  assert first[True] < first[False] - 1.0, first
  assert hit[True] - first[True] > 4.0, (first, hit)
  d.acc.reset()
  assert d.acc.regen_stop.short_gap


def test_a_chosen_short_gap_is_quiet_in_steady_traffic():
  d = Drive(65, 20.5, lead_mph=65, cruise=True, accel=0.0)
  d.acc.regen_stop.short_gap = True
  d.v = d.vl
  for i in range(300):
    d.acc.update(**d._args(True, 0.0) | {"frame": i})
    assert not d.acc.brake_now
