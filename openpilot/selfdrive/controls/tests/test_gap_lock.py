"""The gap that the driver chose, held by the speed that cruise is given (gap_lock.py)."""
from types import SimpleNamespace

from openpilot.common.params import Params
from openpilot.common.realtime import DT_MDL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.gap_lock import FASTER, SLOWER, GapLock
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.tests.test_stalk_following_calm import inputs, model_and_radar, preap_params

V = 30.0


def lead(gap, v=V, a=0.0, present=True):
  return SimpleNamespace(present=present, dRel=gap, vRel=v - V, vLead=v, aLeadK=a)


def held(leads, seconds=2.0, secs=3.0, lock=None, v=V):
  lock = lock or GapLock(DT_MDL)
  for _ in range(round(secs / DT_MDL)):
    out = lock.update(seconds, v, leads)
  return out


class TestGapLock(OpenpilotTestCase):
  def test_speed_follows_the_gap(self):
    assert abs(held([lead(60.0)]) - V) < 0.05
    assert V + 0.3 < held([lead(70.0)]) < V + 1.0
    assert V - 1.0 < held([lead(50.0)]) < V - 0.3
    assert held([lead(60.0, v=31.0)], secs=1.5) > 30.8

  def test_a_wrong_distance_changes_little(self):
    assert held([lead(600.0)]) <= V + FASTER + 1e-6
    assert held([lead(45.0)], secs=60.0) >= V - SLOWER - 1e-6

  def test_real_slowing_is_left_to_the_planner(self):
    assert held([lead(60.0, v=27.0)], secs=1.5) is None        # closing fast
    assert held([lead(60.0, a=-2.0)]) is None                   # it brakes
    assert held([lead(30.0)]) is None                           # much too near
    assert held([lead(60.0)], secs=0.5) is None                 # just seen
    assert held([lead(20.0)], v=5.0) is None                    # slower than cruise goes
    assert held([]) is None

  def test_the_nearer_car_counts(self):
    assert held([lead(60.0), lead(50.0)]) < V - 0.3
    lock = GapLock(DT_MDL)
    held([lead(60.0)], lock=lock)
    assert held([lead(40.0)], secs=0.5, lock=lock) is None      # another car, just in between

  def test_a_lost_lead_gives_no_more_speed(self):
    lock = GapLock(DT_MDL)
    assert held([lead(80.0)], lock=lock) > V
    assert held([lead(0.0, present=False)], secs=1.0, lock=lock) <= V
    assert held([lead(0.0, present=False)], secs=1.0, lock=lock) is None
    assert held([lead(float("nan"))], secs=1.0, lock=lock) is None

  def test_planner(self):
    Params().put("NAPFollowGap", 1, block=True)
    planner = LongitudinalPlanner(preap_params(), init_v=V)

    def speed(gap, v_max=40.0, secs=3.0, **kwargs):
      for _ in range(round(secs / DT_MDL)):
        planner.update(inputs(*model_and_radar(V, gap, V, **kwargs), V, 0.0, v_max=v_max))
      return planner.lock_speed

    assert abs(speed(60.0) - V) < 0.1
    assert speed(75.0) > V + 0.5
    assert abs(speed(75.0, v_max=V + 0.2) - V - 0.2) < 1e-3     # never over the driver's maximum
    assert speed(75.0, v_max=V - 3.0) == 0.0                    # slowing down to it is cruise's job
    assert speed(75.0) > V
    assert speed(75.0, secs=0.1, present=False, lane_change=True) == 0.0  # overtaking
    Params().put_bool("NAPPedalEnabled", True, block=True)
    planner = LongitudinalPlanner(preap_params(), init_v=V)
    assert speed(75.0) == 0.0                                   # only for steps of the car's cruise
