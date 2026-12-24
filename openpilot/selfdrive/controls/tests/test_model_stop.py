"""Red lights in stalk following: the model may slow the car for a stop, and nothing else."""
from unittest.mock import MagicMock, PropertyMock, patch  # noqa: TID251

import numpy as np

from opendbc.car import gen_empty_fingerprint
from opendbc.car.structs import car
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.preap.nap_conf import NAPConf
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.lib.model_stop import ModelStop, plans_to_stop
from openpilot.selfdrive.modeld.constants import ModelConstants

T = np.array(ModelConstants.T_IDXS)
V = 20.0  # m/s, 45 mph


class TestModelStop(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    self.params = Params()

  def _planner(self, pedal=False):
    self.params.put_bool("NAPPedalEnabled", pedal, block=True)
    # nap_conf keeps its own Params, made before the test's prefix was set
    with patch.object(NAPConf, "use_pedal", new_callable=PropertyMock, return_value=pedal), \
         patch.object(NAPConf, "follow_lead_enabled", new_callable=PropertyMock, return_value=True):
      CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)
    assert CP.openpilotLongitudinalControl
    return LongitudinalPlanner(CP, init_v=V)

  def _run(self, planner, seconds, decel=0.0, desired=None, yaw_rate=0.0, vCruise=V, foot=False):
    out = []
    for _ in range(round(seconds * 20)):
      model = log.ModelDataV2.new_message()
      model.velocity.x = np.maximum(V - decel * T, 0.0).tolist()
      model.velocity.t = model.position.t = T.tolist()
      model.position.x = (V * T).tolist()
      model.orientationRate.z = [yaw_rate] * len(T)
      for lead in model.init('leadsV3', 3):  # nobody ahead
        lead.t = ModelConstants.LEAD_T_IDXS
        lead.x, lead.v, lead.a = [200.0] * 6, [V] * 6, [0.0] * 6
      model.action.desiredAcceleration = -decel if desired is None else desired
      planner.update({
        'modelV2': model, 'radarState': log.RadarState.new_message(),
        'carState': car.CarState.new_message(vEgo=V, vCruise=vCruise * 3.6),
        'controlsState': log.ControlsState.new_message(longControlState='off' if foot else 'pid'),
        'selfdriveState': log.SelfdriveState.new_message(personality='standard', enabled=True),
        'vehicleParameters': log.VehicleParameters.new_message(),
      })
      out.append(float(planner.output_a_target))
    return out

  def test_light_with_no_car_ahead_slows_the_car(self):
    self.params.put("DrivingDecelProfile", 0, block=True)  # Smooth must not hold it back either
    planner = self._planner()
    out = self._run(planner, 3.0, decel=2.0)
    assert min(out[:8]) > -0.5            # not before the stop has lasted a moment
    assert -1.45 < min(out[:25])          # then steps only: not enough to cancel cruise yet
    assert abs(out[-1] + 2.0) < 0.05      # then all of it
    assert planner.mpc.source == log.LongitudinalPlan.LongitudinalPlanSource.e2e
    assert min(self._run(planner, 3.0)[-10:]) > -0.1  # light turned green

  def test_planned_stop_is_published_for_stalk_following_only(self):
    def published(planner):
      sm, pm = MagicMock(), MagicMock()
      sm.logMonoTime = {'modelV2': 0}
      sm.all_checks.return_value = True
      model, radar = log.ModelDataV2.new_message(), log.RadarState.new_message()
      model.position.x, model.velocity.x = [0.0, 40.0, 60.0, 65.0], [V, 10.0, 0.2, 0.0]
      radar.leadOne.present, radar.leadOne.dRel, radar.leadOne.vLead, radar.leadOne.aLeadK = True, 30.0, 12.0, 0.5
      sm.__getitem__.side_effect = {'modelV2': model, 'radarState': radar}.get
      planner.publish(sm, pm)
      plan = pm.send.call_args[0][1].longitudinalPlan
      targets = list(plan.preapStopTargets)  # the car ahead, and where the model plans to stand
      assert targets == ([] if not planner._stalk_following else [30.0, 12.0, 0.0, 0.0] + [60.0, 0.0, 0.0, 0.0] * plan.preapStopAhead)
      return plan.preapStopAhead
    planner = self._planner()
    self._run(planner, 1.0)
    assert not published(planner)
    self._run(planner, 3.0, decel=2.0)
    assert published(planner)
    self._run(planner, 3.0)
    assert not published(planner)
    pedal = self._planner(pedal=True)
    self._run(pedal, 3.0, decel=2.0)
    assert not published(pedal)

  def test_red_light_is_seen_with_the_foot_on_the_accelerator(self):
    planner = self._planner()
    self._run(planner, 3.0, decel=2.0, foot=True)
    assert planner.model_stop.active
    self._run(planner, 3.0, foot=True)
    assert not planner.model_stop.active

  def test_one_bad_frame_does_nothing(self):
    planner = self._planner()
    self._run(planner, 1.0)
    out = []
    for _ in range(10):
      out += self._run(planner, 0.05, decel=4.0) + self._run(planner, 0.95)
    assert min(out) > -0.1

  def test_model_does_not_set_the_speed_otherwise(self):
    planner = self._planner()
    # eases off, or wants a curve taken slower, without planning a stop
    assert min(self._run(planner, 3.0, decel=0.6)) > -0.1
    assert min(self._run(planner, 3.0, desired=-0.5, yaw_rate=0.2)) > -0.1
    # and never adds speed, not even during a planned stop
    assert max(self._run(planner, 3.0, decel=2.0, desired=1.5)) <= 0.05

  def test_pedal_cars_are_unchanged(self):
    assert min(self._run(self._planner(pedal=True), 3.0, decel=2.0)) > -0.1

  def test_stop_plan(self):
    assert plans_to_stop(20.0, [20.0, 10.0, 0.5])
    assert plans_to_stop(20.0, [20.0, 14.0, 7.9])      # not at zero yet, but most of the speed is gone
    assert not plans_to_stop(20.0, [20.0, 14.0, 9.0])
    assert not plans_to_stop(20.0, [])
    stop = ModelStop()
    assert not any(stop.update(20.0, [20.0, 0.0]) for _ in range(9))
    assert stop.accel(-3.0) == -1.4 and stop.accel(0.7) == 0.0

  def test_top_speed_setting_defaults_to_75(self):
    # a comma that never saved the setting
    from opendbc.car.tesla.preap.nap_params import NAPParamKeys, DEFAULTS
    assert self.params.get(NAPParamKeys.FOLLOW_MAX_SPEED, return_default=True) == 75 == DEFAULTS[NAPParamKeys.FOLLOW_MAX_SPEED]
