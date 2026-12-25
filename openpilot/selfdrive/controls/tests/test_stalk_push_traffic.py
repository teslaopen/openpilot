"""The full stalk push behind another car: real planner, car interface and panda code, on the simulated car of push_rig.py."""
import pytest

from opendbc.car.tesla.preap import nap_params
from opendbc.car.tesla.preap.tests.push_rig import DOWN5, UP5, PushCar
from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.tests.test_speed_limit_following import Messages
from openpilot.selfdrive.controls.tests.test_stalk_following_calm import MPH, inputs, model_and_radar, preap_params


def follow(monkeypatch, choice, lever, held, lead_mph=40.0, maximum=60, gap_s=3.0):
  """Behind a car that does not change its speed. Returns speeds in mph and gaps in seconds, from the push on."""
  with OpenpilotPrefix():
    Params().put("NAPFollowGap", 5, block=True)
    c = PushCar(monkeypatch, choice=choice, mph=lead_mph)
    c.engage(maximum)
    planner = LongitudinalPlanner(preap_params(), init_v=c.v)
    gap, out = gap_s * c.v, []

    def drive(lever, seconds):
      nonlocal gap
      for i in range(round(seconds * 100)):
        if i % 5 == 0:
          values = inputs(*model_and_radar(c.v, gap, lead_mph * MPH), c.v, c.a, v_max=c.CS.preapDriverMaxSpeed)
          values["carState"].preapStalkPush.calm = c.CS.preapStalkPush.calm
          planner.update(Messages(values, None))
        c.accel = float(planner.output_a_target)
        c.step(lever)
        gap += (lead_mph * MPH - c.v) * 0.01
        out.append((c.speed, gap / max(c.v, 1.0)))
    drive(0, 5)
    out.clear()
    drive(lever, held)
    drive(0, 40)
    return c, planner, [x for x, _ in out], [x for _, x in out]


@pytest.mark.parametrize("choice", [x for x in nap_params.STALK_PUSH_CHOICES if x != nap_params.STALK_PUSH_OFF])
@pytest.mark.parametrize("lever, held", [(UP5, 0.3), (UP5, 2.5), (DOWN5, 0.3)])
def test_the_gap_stays(monkeypatch, choice, lever, held):
  c, _, speeds, gaps = follow(monkeypatch, choice, lever, held)
  assert min(gaps) > 1.6, min(gaps)
  assert max(speeds) < 47
  assert not c.CS.preapBrakeNow


def test_calm_traffic_is_one_step_more_distance_and_gentle(monkeypatch):
  c, planner, speeds, _ = follow(monkeypatch, nap_params.STALK_PUSH_CALM, DOWN5, 0.3, lead_mph=30.0)
  assert c.CS.preapStalkPush.calm and planner.nap_follow_dist == 6 and planner.driving_accel_profile == 0
  assert max(speeds) < 36
