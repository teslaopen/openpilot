"""openpilot's speed control follows the road's limit: never above the driver's speed, no effect without a limit or with the car's own cruise.

Also: the plan stays valid without a speed limit map, with the real SubMaster. An invalid plan keeps the car from engaging."""
import time
from unittest import mock

import openpilot.cereal.messaging as messaging
from opendbc.car import gen_empty_fingerprint
from opendbc.car.tesla.interface import CarInterface  # a car where openpilot can do gas and brake: on the Maverick it never does
from openpilot.cereal.services import SERVICE_LIST
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib import longitudinal_planner
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.lib.speed_limit import clamp_speed_limit_offset_mph, speed_limit_cap_ms
from openpilot.selfdrive.controls.plannerd import make_submaster
from openpilot.selfdrive.modeld.constants import ModelConstants
from openpilot.selfdrive.speedlimit.speedlimitd import StalkTaps

LIMIT = 'speedLimitMap'
MPH = CV.MPH_TO_MS


def model(v):
  m = messaging.new_message('modelV2').modelV2
  t = ModelConstants.T_IDXS
  zeros = [0.0] * len(t)
  m.position.x, m.position.y, m.position.z, m.position.t = [v * x for x in t], zeros, zeros, t
  m.velocity.x, m.velocity.y, m.velocity.z, m.velocity.t = [v] * len(t), zeros, zeros, t
  m.acceleration.x, m.acceleration.y, m.acceleration.z = zeros, zeros, zeros
  m.orientationRate.x, m.orientationRate.y, m.orientationRate.z = zeros, zeros, zeros
  m.action.desiredAcceleration = 1.0
  m.meta.disengagePredictions.gasPressProbs = [1.0] * 6
  for lead in m.init('leadsV3', 3):
    lead.t = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]
    lead.x, lead.y, lead.v, lead.a = [0.0] * 6, [0.0] * 6, [0.0] * 6, [0.0] * 6
    lead.xStd, lead.yStd, lead.vStd, lead.aStd = [1.0] * 6, [1.0] * 6, [1.0] * 6, [1.0] * 6
  return m


def run(sm, seconds=12.0, missing=(LIMIT,), each=None, invalid=(), until=0.0, v=20.0, limit=13.4):
  """One update for each modelV2, as plannerd polls it, on a made-up clock that ends now. v(t) or a number, in m/s."""
  steps = round(seconds / 0.05)
  start = time.monotonic() + until - seconds
  for i in range(steps):
    msgs, now = [], v() if callable(v) else v
    for s in sm.services:
      every = max(1, round(20 / SERVICE_LIST[s].frequency))
      if s in missing or i % every:
        continue
      msg = messaging.new_message(s, valid=s not in invalid)
      if s == 'carState':
        msg.carState.vEgo, msg.carState.vCruise = now, 70 * CV.MPH_TO_KPH
      elif s == 'controlsState':
        msg.controlsState.longControlState = 'pid'
      elif s == LIMIT:
        msg.speedLimitMap.speedLimit = limit
      elif s == 'modelV2':
        msg.modelV2 = model(now)
      msgs.append(msg.as_reader())
    sm.update_msgs(start + i * 0.05, msgs)
    if each is not None and sm.updated['modelV2']:
      each(sm)
  return sm


class TestSpeedLimitCruise(OpenpilotTestCase):
  def planner(self, assist=True, offset=0, speed_control=True):
    params = Params()
    params.put_bool("NAPSpeedLimitAssist", assist, block=True)
    params.put("NAPSpeedLimitOffset", offset, block=True)
    CP = CarInterface.get_params("TESLA_MODEL_3", gen_empty_fingerprint(), [], speed_control, False, False)
    assert CP.openpilotLongitudinalControl == speed_control
    return LongitudinalPlanner(CP, init_v=20.0, params=params)

  def drive(self, limit_mph, seconds=60, start=60, missing=(), **kw):
    """The speed at the end, in mph, of a car that does what the planner asks for, and the hardest braking on the way."""
    p, car = self.planner(**kw), {"v": start * MPH, "least": 0.0}
    p.v_desired_filter.x = car["v"]

    def each(sm):
      with mock.patch.object(longitudinal_planner.time, "monotonic", return_value=sm.recv_time['modelV2']):
        p.update(sm)
      car["v"] = max(0.0, car["v"] + float(p.output_a_target) * 0.05)
      car["least"] = min(car["least"], float(p.output_a_target))
    run(make_submaster(), seconds, missing=missing, each=each, v=lambda: car["v"], limit=limit_mph * MPH)
    return car["v"] / MPH, car["least"]

  def test_down_to_the_limit_and_never_hard(self):
    v, hardest = self.drive(35)
    assert abs(v - 35) < 1.0 and hardest > -0.7, (v, hardest)

  def test_up_to_the_limit_and_never_above_the_drivers_speed(self):
    assert abs(self.drive(55, start=40)[0] - 55) < 1.0
    assert abs(self.drive(75, start=60)[0] - 70) < 1.0
    assert abs(self.drive(65, start=60, offset=15)[0] - 70) < 1.0

  def test_offset(self):
    for offset in (-5, 5):
      assert abs(self.drive(45, offset=offset)[0] - 45 - offset) < 1.0, offset

  def test_no_effect_when_off_or_not_known(self):
    base = self.drive(35, assist=False)
    assert abs(base[0] - 70) < 1.0
    for name, kw in {"no map": {"missing": (LIMIT,)}, "nonsense": {"limit_mph": 200}, "zero": {"limit_mph": 0}}.items():
      with self.subTest(name):
        assert self.drive(**({"limit_mph": 35} | kw)) == base

  def test_nothing_with_the_cars_own_cruise(self):
    p = self.planner(speed_control=False)
    sm = run(make_submaster(), 12, missing=(), each=p.update, limit=10 * MPH)
    assert p.speed_limit_enabled and p._speed_limit_cruise(sm, 30.0) == 30.0

  def test_cap(self):
    def cap(limit=20.0, offset=0, top=30.0, valid=True, age=0.1):
      return speed_limit_cap_ms(limit, offset, top, valid, age)
    assert cap() == 20.0 and cap(top=15.0) == 15.0 and cap(offset=10) == 20.0 + 10 * MPH
    assert cap(limit=2.0, offset=-10) == 5 * MPH  # never a request to stop
    for kw in ({"valid": False}, {"age": 11.0}, {"age": -1.0}, {"limit": 0.0}, {"limit": 80.0}, {"limit": float("nan")}):
      assert cap(**kw) == 30.0, kw
    assert cap(top=0.0) == 0.0  # "slow down now" stays that
    assert [clamp_speed_limit_offset_mph(x) for x in (None, "x", -50, 3, 90)] == [0, 0, -10, 3, 15]

  def test_plan_is_valid_without_a_speed_limit_map(self):
    sm = run(make_submaster())
    assert not sm.seen[LIMIT] and sm.all_checks()
    # also when speedlimitd ran and went away, or says that its data is not valid
    assert run(make_submaster(), missing=(), invalid=(LIMIT,)).all_checks()
    sm = make_submaster()
    assert run(sm, missing=(), seconds=30, until=-31).alive[LIMIT]
    assert run(sm, seconds=30).all_checks() and not sm.alive[LIMIT]

  def test_every_other_message_is_still_needed(self):
    for service in make_submaster().services:
      if service != LIMIT:
        with self.subTest(service):
          assert not run(make_submaster(), missing=(LIMIT, service)).all_checks()
          assert not run(make_submaster(), invalid=(service,)).all_checks()

  def test_taps_of_the_stalk(self):
    taps = StalkTaps()
    assert [round(taps.update(x), 3) for x in (None, 20.0, 20.0, 20.447, 18.0, None, 30.0, 29.0)] == [0, 0, 0, 0.447, -2.0, -2.0, -2.0, -3.0]
