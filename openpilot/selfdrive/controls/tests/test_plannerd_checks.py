"""The plan stays valid without a speed limit map, with the real SubMaster. An invalid plan keeps the car from engaging."""
import time
from unittest import mock

import pytest

import openpilot.cereal.messaging as messaging
from openpilot.cereal.services import SERVICE_LIST
from openpilot.common.params import Params
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.plannerd import make_submaster
from opendbc.car import gen_empty_fingerprint
from opendbc.car.tesla.interface import CarInterface

LIMIT = 'speedLimitMap'


def run(sm, seconds=12.0, missing=(LIMIT,), each=None, invalid=(), until=0.0):
  """One update for each modelV2, as plannerd polls it, on a made-up clock that ends now."""
  steps = round(seconds / 0.05)
  start = time.monotonic() + until - seconds
  for i in range(steps):
    msgs = []
    for s in sm.services:
      every = max(1, round(20 / SERVICE_LIST[s].frequency))
      if s in missing or i % every:
        continue
      msg = messaging.new_message(s, valid=s not in invalid)
      if s == 'carState':
        msg.carState.vEgo, msg.carState.vCruise = 20.0, 80.0
      elif s == 'controlsState':
        msg.controlsState.longControlState = 'pid'
      elif s == LIMIT:
        msg.speedLimitMap.speedLimit = 13.4
      elif s == 'modelV2':
        msg.modelV2 = model()
      msgs.append(msg.as_reader())
    sm.update_msgs(start + i * 0.05, msgs)
    if each is not None and sm.updated['modelV2']:
      each(sm)
  return sm


def model():
  from openpilot.selfdrive.modeld.constants import ModelConstants
  m = messaging.new_message('modelV2').modelV2
  t = ModelConstants.T_IDXS
  zeros = [0.0] * len(t)
  m.position.x, m.position.y, m.position.z, m.position.t = [20.0 * x for x in t], zeros, zeros, t
  m.velocity.x, m.velocity.y, m.velocity.z, m.velocity.t = [20.0] * len(t), zeros, zeros, t
  m.acceleration.x, m.acceleration.y, m.acceleration.z = zeros, zeros, zeros
  m.orientationRate.x, m.orientationRate.y, m.orientationRate.z = zeros, zeros, zeros
  m.meta.disengagePredictions.gasPressProbs = [1.0] * 6
  for lead in m.init('leadsV3', 3):
    lead.t = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]
    lead.x, lead.y, lead.v, lead.a = [0.0] * 6, [0.0] * 6, [0.0] * 6, [0.0] * 6
    lead.xStd, lead.yStd, lead.vStd, lead.aStd = [1.0] * 6, [1.0] * 6, [1.0] * 6, [1.0] * 6
  return m


def test_plan_is_valid_without_a_speed_limit_map():
  sm = run(make_submaster())
  assert not sm.seen[LIMIT] and sm.all_checks()
  # also when speedlimitd ran and went away, or says that its data is not valid
  assert run(make_submaster(), missing=(), invalid=(LIMIT,)).all_checks()
  sm = make_submaster()
  assert run(sm, missing=(), seconds=30, until=-31).alive[LIMIT]
  assert run(sm, seconds=30).all_checks() and not sm.alive[LIMIT]


@pytest.mark.parametrize("service", [s for s in make_submaster().services if s != LIMIT])
def test_every_other_message_is_still_needed(service):
  assert not run(make_submaster(), missing=(LIMIT, service)).all_checks()
  assert not run(make_submaster(), invalid=(service,)).all_checks()


@pytest.fixture(autouse=True)
def new_options_off():
  params, keys = Params(), ("NAPCurveSpeed", "NAPSpeedLimitAssist", "NAPConditionalExperimental")
  for k in keys:
    params.remove(k)
  params.put_bool("NAPFollowLeadEnabled", True, block=True)  # stalk following, no pedal box
  yield
  for k in (*keys, "NAPFollowLeadEnabled"):
    params.remove(k)


def planner():
  CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], True, False, False)
  planner = LongitudinalPlanner(CP)
  assert CP.openpilotLongitudinalControl and planner._stalk_following
  return planner


def test_planner_runs_and_publishes_a_valid_plan_with_every_new_option_off():
  p, sent = planner(), []
  pm = mock.Mock(send=lambda name, msg: sent.append(msg))
  assert not (p.curve_speed_enabled or p.speed_limit_enabled or p.cond_exp_enabled)

  def each(sm):
    p.update(sm)
    p.publish(sm, pm)
  run(make_submaster(), each=each)
  assert len(sent) > 200 and sent[-1].valid


def test_speed_limit_assist_checks_the_map_itself():
  params = Params()
  params.put_bool("NAPSpeedLimitAssist", True, block=True)

  def slowest(**kw):
    p, accels = planner(), []

    def each(sm):
      p.update(sm)
      accels.append(p.output_a_target)
    run(make_submaster(), each=each, **kw)
    return min(accels[-20:])
  fresh, never, invalid = slowest(missing=()), slowest(), slowest(missing=(), invalid=(LIMIT,))
  # -0.5 is the most: at the -0.8 of before, a car whose cruise answers softly sounded the brake alarm for a mere limit
  assert fresh == -0.5 and never > -0.1 and invalid > -0.1
