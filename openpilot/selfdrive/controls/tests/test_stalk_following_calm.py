"""Following a steady lead with stalk steps must settle, not surge.

Highway video, 2026-12-23: 57-65 mph every 13 to 14 s behind a steady truck. The
cluster showed the set speed never more than 3 mph from the car's speed, while the
car changed speed at 0.65 m/s^2: stock cruise pulls about 0.3 m/s^2 per mph.
"""
from unittest.mock import PropertyMock, patch  # noqa: TID251

import numpy as np

from opendbc.car import gen_empty_fingerprint
from opendbc.car.structs import car
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.stalk_acc import DECEL_SET, StalkACC
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.radard import RADAR_TO_CAMERA
from openpilot.selfdrive.modeld.constants import ModelConstants

MPH = 0.44704
T = np.array(ModelConstants.T_IDXS)
LEAD_T = np.array(ModelConstants.LEAD_T_IDXS)


class TestStalkFollowingCalm(OpenpilotTestCase):
  def _drive(self, lead_v, v0, gap, seconds, stiffness=0.3, camera_lag=1.0, follow=13):
    """Real planner and StalkACC, a simple car, and a camera that sees relative speed late.
    lead_v(t) in m/s. Returns arrays of speed (mph), set speed (mph) and gap (m)."""
    params = Params()
    params.put("NAPFollowDistance", follow, block=True)
    with patch.object(NAPConf, "use_pedal", new_callable=PropertyMock, return_value=False), \
         patch.object(NAPConf, "follow_lead_enabled", new_callable=PropertyMock, return_value=True):
      CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)
    planner, acc = LongitudinalPlanner(CP, init_v=v0), StalkACC()
    v, a, set_speed, v_rel, out = v0, 0.0, float(round(v0 / MPH)), None, []
    for i in range(round(seconds * 100)):
      vl = lead_v(i / 100)
      if i % 5 == 0:
        v_rel = vl - v if v_rel is None else v_rel + (vl - v - v_rel) * 0.05 / camera_lag
        seen = v + v_rel
        model, radar = log.ModelDataV2.new_message(), log.RadarState.new_message()
        for name in ("leadOne", "leadTwo"):
          lead = getattr(radar, name)
          lead.present, lead.dRel, lead.vRel, lead.vLead, lead.vLeadK, lead.modelProb = True, gap, v_rel, seen, seen, 1.0
        for j, lead in enumerate(model.init("leadsV3", 3)):
          lead.prob, lead.probTime, lead.t = 1.0, ModelConstants.LEAD_T_OFFSETS[j], LEAD_T.tolist()
          lead.x, lead.v, lead.a = (gap + RADAR_TO_CAMERA + seen * LEAD_T).tolist(), [seen] * len(LEAD_T), [0.0] * len(LEAD_T)
        model.velocity.x, model.velocity.t = [v] * len(T), T.tolist()
        model.position.x, model.position.t = (v * T).tolist(), T.tolist()
        model.orientationRate.z = [0.0] * len(T)
        planner.update({
          "modelV2": model, "radarState": radar,
          "carState": car.CarState.new_message(vEgo=v, aEgo=a, vCruise=75 * MPH * 3.6),
          "controlsState": log.ControlsState.new_message(longControlState="pid"),
          "selfdriveState": log.SelfdriveState.new_message(personality="standard", enabled=True),
          "vehicleParameters": log.VehicleParameters.new_message(),
        })
      button = acc.update(frame=i, active=True, accel=float(planner.output_a_target), v_ego_units=v / MPH,
                          set_speed_units=set_speed, max_speed_units=75.0, speed_units="MPH",
                          di_cruise_state="ENABLED", gas_pressed=False, brake_pressed=False, a_ego=a)
      assert not acc.cancel_request
      if button is not None:
        set_speed += -1 if button == DECEL_SET else 1
      target = float(np.clip(stiffness * (set_speed - v / MPH), -1.2, 0.65))
      a += (target - a) * 0.01
      v += a * 0.01
      gap += (vl - v) * 0.01
      out.append((v / MPH, set_speed, gap))
    return np.array(out).T

  def test_settles_behind_a_steady_lead(self):
    # stiffness 0.1 is what an older log suggested, 0.3 the video, 0.5 margin
    for stiffness in (0.1, 0.3, 0.5):
      with self.subTest(stiffness=stiffness):
        v, set_speed, _ = self._drive(lambda t: 60 * MPH, 64 * MPH, 115.0, 60, stiffness=stiffness)
        assert np.ptp(v[3000:]) < 3.0, np.ptp(v[3000:])
        assert np.abs(np.diff(set_speed[3000:])).sum() <= 6  # taps in 30 s

  def test_keeps_the_gap_when_the_lead_slows(self):
    # closest gap in metres; the 3 to 4 s aim that surged reached 88.1 and 33.9
    for follow, seconds, closest in ((13, 4.0, 88.0), (5, 1.5, 33.9)):
      with self.subTest(follow=follow):
        v0 = 65 * MPH
        _, _, gap = self._drive(lambda t: max(45 * MPH, v0 - 0.4 * max(t - 5.0, 0.0)), v0, seconds * v0 + 8.0, 45, follow=follow)
        assert min(gap) > closest, min(gap)
