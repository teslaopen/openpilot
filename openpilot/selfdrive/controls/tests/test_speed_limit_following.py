"""Cruise that follows the road's speed limit: down and back up, never above the driver's speed, no effect without a limit.

Real planner and StalkACC, a simple car. Not a real car."""
import time

import numpy as np

from opendbc.car.tesla.preap.stalk_acc import DECEL_SET, StalkACC
from openpilot.cereal import messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.tests.test_stalk_following_calm import MPH, inputs, model_and_radar, preap_params
from openpilot.selfdrive.speedlimit.hold import Driver, Hold
from openpilot.selfdrive.speedlimit.matcher import Status

ASSIST, OFFSET = "NAPSpeedLimitAssist", "NAPSpeedLimitOffset"


class Messages(dict):
  """What the planner uses of a SubMaster."""
  def __init__(self, values, limit, age=0.0, valid=True):
    msg = messaging.new_message('speedLimitMap').speedLimitMap
    msg.speedLimit = limit or 0.0
    super().__init__(values | {'speedLimitMap': msg})
    self.recv_time = {'speedLimitMap': time.monotonic() - age}
    self.valid = {'speedLimitMap': valid}


class TestSpeedLimitFollowing(OpenpilotTestCase):
  def _drive(self, limit, seconds, v0=60.0, maximum=70.0, assist=True, offset=0, stiffness=0.3, lead=None, **kw):
    """limit(t) in mph or None; v0 and maximum in mph; lead(t): (gap in m, speed in mph) or None. Arrays of speed, set speed (mph) and request (m/s^2)."""
    params = Params()
    params.put_bool(ASSIST, assist, block=True)
    params.put(OFFSET, offset, block=True)
    planner, acc = LongitudinalPlanner(preap_params(), init_v=v0 * MPH), StalkACC()
    v, a, set_speed, cruise, switch, out = v0 * MPH, 0.0, float(round(v0)), True, None, []
    self.alarms, self.cancels = [], []
    for i in range(round(seconds * 100)):
      t = i / 100
      if i % 5 == 0:
        now = limit(t)
        gap, v_lead = (lead(t) or (0, 0)) if lead else (0, 0)
        model, radar = model_and_radar(v, gap, v_lead * MPH, present=gap > 0)
        planner.update(Messages(inputs(model, radar, v, a, v_max=maximum * MPH), now * MPH if now else None, **kw))
      button = acc.update(frame=i, active=True, accel=float(planner.output_a_target), v_ego_units=v / MPH,
                          set_speed_units=set_speed, max_speed_units=maximum, speed_units="MPH",
                          di_cruise_state="ENABLED" if cruise else "STANDBY", gas_pressed=False, brake_pressed=False, a_ego=a)
      if button is not None:
        set_speed += -1 if button == DECEL_SET else 1
      if acc.brake_now or acc.brake_soon:
        self.alarms.append(t)
      if acc.cancel_request:
        self.cancels.append(t)
        switch = (i + 15, False)
      if acc.resume_request:
        switch = (i + 20, True)
      if switch and i == switch[0]:
        cruise, set_speed = switch[1], float(round(v / MPH))
      full = -min(50e3 / (2200 * max(v, 1.0)), 1.6) - 0.1
      target = float(np.clip(stiffness * (set_speed - v / MPH), max(-1.2, full), 0.65)) if cruise else full
      a += (target - a) * 0.01 / 0.7
      v = max(v + a * 0.01, 0.0)
      out.append((v / MPH, set_speed, float(planner.output_a_target)))
    return np.array(out).T

  def test_down_to_the_limit_and_back_up_to_the_drivers_speed(self):
    for stiffness in (0.1, 0.3, 0.5):
      with self.subTest(stiffness=stiffness):
        v, set_speed, accel = self._drive(lambda t: 45 if 10 < t < 60 else 65, 130, v0=65, stiffness=stiffness)
        assert abs(v[900] - 65) < 1.5
        assert np.all(abs(v[4500:6000] - 45) < 1.6), (v[4500:6000].min(), v[4500:6000].max())
        assert abs(v[-1] - 65) < 1.5 and v.max() < 66.6
        taps = np.diff(set_speed)
        assert np.count_nonzero(taps[4500:6000]) <= 2         # holds it, no back and forth
        assert not np.any(taps[1000:4000] > 1) and accel.min() >= -0.5
        assert not self.alarms and not self.cancels

  def test_a_large_drop_sounds_no_alarm_and_keeps_cruise(self):
    v, _, accel = self._drive(lambda t: 70 if t < 5 else 25, 80, v0=70)
    assert abs(v[-1] - 25) < 1.6 and accel.min() >= -0.5
    assert not self.alarms and not self.cancels

  def test_never_above_the_drivers_speed(self):
    v, set_speed, _ = self._drive(lambda t: 75, 60, v0=50, maximum=60, offset=15)
    assert set_speed.max() <= 60 and abs(v[-1] - 60) < 1.5

  def test_offset(self):
    for offset in (-5, 5):
      with self.subTest(offset=offset):
        v, *_ = self._drive(lambda t: 45, 60, v0=55, offset=offset)
        assert abs(v[-1] - 45 - offset) < 1.6

  def test_below_the_lowest_cruise_speed(self):
    # a 15 mph road: cruise can't go below 18, and that is no reason for full regen or an alarm
    v, set_speed, _ = self._drive(lambda t: 15, 80, v0=35)
    assert set_speed[-1] == 18 and abs(v[-1] - 18) < 1 and not self.alarms and not self.cancels

  def test_a_car_ahead_still_counts(self):
    # 45 mph lead on a 55 mph road
    gap = [60.0]
    v, *_ = self._drive(lambda t: 55, 60, v0=55, lead=lambda t: (gap[0], 45))
    assert v[-1] < 47

  def test_no_limit_is_the_same_as_off(self):
    base = self._drive(lambda t: None, 40, v0=50, assist=False)
    for name, kw in {"off": {"mph": 30, "assist": False}, "not known": {"mph": None}, "old": {"mph": 30, "age": 11.0},
                     "not valid": {"mph": 30, "valid": False}, "nonsense": {"mph": 200}}.items():
      with self.subTest(name):
        mph = kw.pop("mph")
        assert np.array_equal(self._drive(lambda t, mph=mph: mph, 40, v0=50, **kw), base)

  def test_no_limit_holds_the_last_one_or_goes_to_the_drivers_speed(self):
    # a 35 mph road, then a street the map has no limit for
    for held in (True, False):
      with self.subTest(held=held):
        hold = Hold()

        def limit(t, held=held, hold=hold):
          status, speed = (Status.known, 35 * MPH) if t < 15 else (Status.noLimit, 0.0)
          return hold.update(status, speed, held, 0.0, Driver(35 * MPH, False, 70 * MPH))[1] / MPH
        v, *_ = self._drive(limit, 70, v0=35)
        assert abs(v[1400] - 35) < 1.6
        assert abs(v[1500:] - 35).max() < 1.6 if held else v[-1] > 60

  def test_switched_while_driving(self):
    def limit(t):
      if t in (20.0, 60.0):
        Params().put_bool(ASSIST, t == 20.0, block=True)
      return 45
    v, *_ = self._drive(limit, 100, v0=60, maximum=60, assist=False)
    assert abs(v[1900] - 60) < 1.5 and abs(v[5900] - 45) < 1.6 and abs(v[-1] - 60) < 1.5
