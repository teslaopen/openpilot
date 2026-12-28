"""Following with stalk steps must be calm: small changes of the set speed, not surges.

Highway videos of 2026-12-23. First: 57-65 mph every 13 to 14 s behind a steady
truck. After a first fix: steady for 20 to 30 s, then sudden drops of 4 to 11 mph.
What the first simulation lacked is that the camera's distance to a car 60 m away
wanders by several per cent.
"""
from unittest.mock import PropertyMock, patch  # noqa: TID251

import numpy as np

from opendbc.car import gen_empty_fingerprint
from opendbc.car.honda.values import CAR as HONDA
from opendbc.car.car_helpers import interfaces
from opendbc.car.tesla.values import CAR as TESLA
from opendbc.car.structs import car
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.stalk_acc import DECEL_SET, StalkACC
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, PARAM_SHORT_GAP_ACCEPTED
from openpilot.selfdrive.controls.lib.longitudinal_mpc_lib.long_mpc import get_T_FOLLOW
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.radard import RADAR_TO_CAMERA
from openpilot.selfdrive.modeld.constants import ModelConstants

MPH = 0.44704
T = np.array(ModelConstants.T_IDXS)
LEAD_T = np.array(ModelConstants.LEAD_T_IDXS)


def model_and_radar(v, gap, v_lead, present=True, lane_change=False):
  model, radar = log.ModelDataV2.new_message(), log.RadarState.new_message()
  if present:
    for name in ("leadOne", "leadTwo"):
      lead = getattr(radar, name)
      lead.present, lead.dRel, lead.vRel, lead.vLead, lead.vLeadK, lead.modelProb = True, float(gap), float(v_lead - v), float(v_lead), float(v_lead), 1.0
  for j, lead in enumerate(model.init("leadsV3", 3)):
    lead.prob, lead.probTime, lead.t = float(present), ModelConstants.LEAD_T_OFFSETS[j], LEAD_T.tolist()
    lead.x, lead.v, lead.a = (gap + RADAR_TO_CAMERA + v_lead * LEAD_T).tolist(), [v_lead] * len(LEAD_T), [0.0] * len(LEAD_T)
  model.velocity.x, model.velocity.t = [v] * len(T), T.tolist()
  model.position.x, model.position.t = (v * T).tolist(), T.tolist()
  model.orientationRate.z = [0.0] * len(T)
  if lane_change:
    model.meta.laneChangeState = log.LaneChangeState.laneChangeStarting
  return model, radar


def inputs(model, radar, v, a, v_max=75 * MPH):
  return {
    "modelV2": model, "radarState": radar,
    "carState": car.CarState.new_message(vEgo=v, aEgo=a, vCruise=v_max * 3.6),
    "controlsState": log.ControlsState.new_message(longControlState="pid"),
    "selfdriveState": log.SelfdriveState.new_message(personality="standard", enabled=True),
    "vehicleParameters": log.VehicleParameters.new_message(),
  }


def preap_params():
  with patch.object(NAPConf, "use_pedal", new_callable=PropertyMock, return_value=False), \
       patch.object(NAPConf, "follow_lead_enabled", new_callable=PropertyMock, return_value=True):
    return CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)


class TestStalkFollowingCalm(OpenpilotTestCase):
  def _drive(self, lead_v, v0, gap, seconds, stiffness=0.3, camera_lag=1.0, follow=5, wander=0.0, leaves=1e9, lane_change=False):
    """Real planner and StalkACC, a simple car, and a camera that sees relative speed late.
    lead_v(t) in m/s. wander: relative error of the camera's distance. The lead is gone from
    leaves (s) on. Returns arrays of speed (mph), set speed (mph) and gap (m)."""
    Params().put(PARAM_FOLLOW_DISTANCE, follow, block=True)
    planner, acc, rng = LongitudinalPlanner(preap_params(), init_v=v0), StalkACC(), np.random.default_rng(0)
    v, a, set_speed, v_rel, error, out = v0, 0.0, float(round(v0 / MPH)), None, 0.0, []
    self.cancelled, cruise, switch = [], True, None
    for i in range(round(seconds * 100)):
      t = i / 100
      vl = lead_v(t)
      if i % 5 == 0:
        v_rel = vl - v if v_rel is None else v_rel + (vl - v - v_rel) * 0.05 / camera_lag
        error += -error * 0.05 / 2.0 + rng.normal() * wander * np.sqrt(0.05)
        model, radar = model_and_radar(v, gap * (1 + error), v + v_rel, present=t < leaves, lane_change=lane_change and abs(t - leaves) < 2.5)
        planner.update(inputs(model, radar, v, a))
      button = acc.update(frame=i, active=True, accel=float(planner.output_a_target), v_ego_units=v / MPH,
                          set_speed_units=set_speed, max_speed_units=75.0, speed_units="MPH",
                          di_cruise_state="ENABLED" if cruise else "STANDBY", gas_pressed=False, brake_pressed=False, a_ego=a,
                          follow_speed=planner.lock_speed / MPH,
                          stop_targets=((gap * (1 + error), v + v_rel, 0.0, 1.5),) if t < leaves else ())
      if button is not None:
        set_speed += -1 if button == DECEL_SET else 1
      if acc.cancel_request:
        self.cancelled.append(t)
        switch = (i + 15, False)
      if acc.resume_request:
        switch = (i + 20, True)
      if switch and i == switch[0]:
        cruise, set_speed = switch[1], float(round(v / MPH))
      full = -min(50e3 / (2200 * max(v, 1.0)), 1.6) - 0.1
      target = float(np.clip(stiffness * (set_speed - v / MPH), max(-1.2, full), 0.65)) if cruise else full
      a += (target - a) * 0.01
      v = max(v + a * 0.01, 0.0)
      gap += (vl - v) * 0.01
      out.append((v / MPH, set_speed, gap))
    return np.array(out).T

  def test_settles_behind_a_steady_lead(self):
    # stiffness 0.1 is what an older log suggested, 0.3 the video, 0.5 margin
    for stiffness in (0.1, 0.3, 0.5):
      with self.subTest(stiffness=stiffness):
        v, set_speed, _ = self._drive(lambda t: 60 * MPH, 64 * MPH, 90.0, 60, stiffness=stiffness)
        assert np.ptp(v[3000:]) < 3.0, np.ptp(v[3000:])
        assert np.abs(np.diff(set_speed[3000:])).sum() <= 6  # taps in 30 s

  def test_shaky_camera_distance_gives_single_small_steps(self):
    v0 = 67 * MPH
    v, set_speed, gap = self._drive(lambda t: v0, v0, 3.0 * v0 + 6.0, 90, wander=0.08)
    taps = np.flatnonzero(np.diff(set_speed))
    # 6.1 mph and 30 taps before
    assert np.ptp(v[1000:]) < 4.0, np.ptp(v[1000:])
    assert len(taps) <= 15, len(taps)
    assert not self.cancelled
    assert 2.0 * v0 < min(gap[1000:]) and max(gap[1000:]) < 4.3 * v0

  def test_one_change_then_quiet(self):
    # a car ahead that drives 4 mph slower: one change of speed, no back and forth
    v0 = 67 * MPH
    v, set_speed, gap = self._drive(lambda t: 63 * MPH, v0, 3.0 * v0 + 6.0, 60)
    steps = np.diff(set_speed)
    assert steps.min() < 0 and np.count_nonzero(steps) <= 10, np.flatnonzero(steps)
    assert np.ptp(v[4000:]) < 1.5, np.ptp(v[4000:])
    assert min(gap) > 2.0 * v0

  def test_keeps_the_gap_when_the_lead_slows(self):
    for follow, seconds in ((7, 4.0), (5, 3.0), (1, 2.0)):
      with self.subTest(follow=follow):
        v0 = 65 * MPH
        _, _, gap = self._drive(lambda t: max(45 * MPH, v0 - 0.4 * max(t - 5.0, 0.0)), v0, seconds * v0 + 8.0, 45, follow=follow)
        assert min(gap) > seconds * 45 * MPH, min(gap)

  def test_holds_the_gap_that_is_set(self):
    # The driver, 2026-12-27: hold what is set, and adjust more often. Before, 2.0 s went from 2.2 to 2.9 s in this drive
    v0 = 65.4 * MPH  # between two set speeds
    for follow, seconds in ((1, 2.0), (5, 3.0)):
      for stiffness, wander in ((0.3, 0.0), (0.3, 0.05), (0.5, 0.05), (0.2, 0.05)):
        with self.subTest(follow=follow, stiffness=stiffness, wander=wander):
          v, set_speed, gap = self._drive(lambda t: v0, v0, (seconds + 0.3) * v0, 90, stiffness=stiffness, wander=wander, follow=follow)
          held = gap[3000:] / (v[3000:] * MPH)
          assert seconds - 0.25 < min(held) and max(held) < seconds + 0.25, (min(held), max(held))
          assert np.ptp(v[3000:]) < 4.0, np.ptp(v[3000:])
          assert np.abs(np.diff(set_speed)).max() <= 1
          assert not self.cancelled

  def test_two_seconds_do_not_turn_into_four(self):
    # Reported from the freeway on 2026-12-27. Before, in the same drives: 2.9 s for good, 3.6 and 4.8 s at most
    v0 = 65 * MPH
    _, _, gap = self._drive(lambda t: v0, v0, 2.9 * v0, 60, follow=1)
    assert 1.8 * v0 < min(gap) and gap[-1] < 2.4 * v0, gap[-1] / v0
    for stiffness, slow, fast, longest in ((0.5, 55, 70, 3.1), (0.3, 45, 65, 3.6)):
      with self.subTest(fast=fast):
        v, _, gap = self._drive(lambda t, s=slow, f=fast: min(f, s + 2.0 * max(0.0, t - 5.0)) * MPH, slow * MPH, 2.2 * slow * MPH, 75,
                                stiffness=stiffness, follow=1)
        seconds = gap / (v * MPH)
        assert max(seconds) < longest, max(seconds)
        assert max(seconds[6000:]) < 2.3, max(seconds[6000:])

  def test_speed_comes_back_after_a_lane_change(self):
    # 70 mph up to a 40 mph car, into the free lane: it kept slowing to a stop
    for lane_change in (True, False):  # with and without the turn signal
      with self.subTest(lane_change=lane_change):
        v, _, _ = self._drive(lambda t: 40 * MPH, 70 * MPH, 90.0, 40, leaves=4.0, lane_change=lane_change)
        assert self.cancelled
        assert min(v) > 50, min(v)
        assert max(v[3000:]) > 72 and v[-1] > 72, v[-1]


class TestFollowingGapPerCar(OpenpilotTestCase):
  def _asked_gap(self, CP, v=30.0, gap=100.0, v_lead=30.0, seconds=4):
    planner = LongitudinalPlanner(CP, init_v=v)
    with patch.object(planner.mpc, "update", wraps=planner.mpc.update) as update:
      for _ in range(round(seconds * 20)):
        planner.update(inputs(*model_and_radar(v, gap, v_lead), v, 0.0))
    return update.call_args.kwargs["t_follow"]

  def test_other_cars_keep_their_own_distances(self):
    params = Params()
    for setting in (1, 7):
      params.put(PARAM_FOLLOW_DISTANCE, setting, block=True)
      for name in (TESLA.TESLA_MODEL_3, TESLA.TESLA_MODEL_X, HONDA.HONDA_CIVIC):
        CP = interfaces[name].get_params(name, gen_empty_fingerprint(), [], True, False, False)
        assert self._asked_gap(CP) is None, name     # so the mpc uses get_T_FOLLOW
    personalities = log.LongitudinalPersonality
    assert [get_T_FOLLOW(p) for p in (personalities.relaxed, personalities.standard, personalities.aggressive)] == [1.45, 1.45, 1.25]

  def test_preap_floats_a_second_nearer_and_half_a_second_farther(self):
    Params().put(PARAM_FOLLOW_DISTANCE, 5, block=True)
    CP = preap_params()
    half = 3 / 30  # half of the planner's 6 m is taken out again on the highway
    for seconds, nearly in ((2.0, 2.0), (2.5, 2.5), (3.0, 3.0), (3.5, 3.5), (4.0, 3.5)):
      asked = self._asked_gap(CP, gap=seconds * 30 + 3) + half
      assert abs(asked - nearly) <= 0.3, (seconds, asked)  # nearly happy with the gap as it is
      assert 2.0 <= asked <= 3.5
    early, late = (self._asked_gap(CP, gap=3.6 * 30 + 3, seconds=s) + half for s in (4, 20))
    assert 3.1 < late < early - 0.1  # too long for a while: less and less happy with it

  def test_a_gap_under_two_seconds_is_never_shorter_than_chosen(self):
    params, CP = Params(), preap_params()
    for step, seconds in ((-4, 0.7), (-3, 1.0), (-2, 1.2), (-1, 1.5), (0, 1.8)):
      params.put(PARAM_FOLLOW_DISTANCE, step, block=True)
      for accepted, wanted in ((False, 2.0), (True, seconds)):
        params.put_bool(PARAM_SHORT_GAP_ACCEPTED, accepted, block=True)
        out = 0.0 if accepted else 0.1    # a short gap keeps the planner's whole 6 m
        for real in (0.5, seconds, 1.9):  # also with a car that is nearer than that
          assert self._asked_gap(CP, gap=real * 30 + 3) + out >= wanted - 1e-6, (step, accepted, real)
        assert abs(self._asked_gap(CP, gap=(wanted - out) * 30 + 6) + out - wanted) < 1e-6
        # in town the whole 6 m come on top
        assert abs(self._asked_gap(CP, v=10.0, v_lead=10.0, gap=wanted * 10 + 6) - wanted) < 1e-6

  def test_float_ends_when_it_matters(self):
    Params().put(PARAM_FOLLOW_DISTANCE, 5, block=True)
    CP = preap_params()
    assert self._asked_gap(CP, gap=2.2 * 30 + 6, v_lead=27.5) == 2.9           # closing fast
    assert self._asked_gap(CP, gap=1.5 * 30 + 6) == 2.9                        # too close
    assert abs(self._asked_gap(CP, gap=2.2 * 30 + 6, seconds=0.1) - 2.9) < 0.1  # just cut in
    Params().put(PARAM_FOLLOW_DISTANCE, 1, block=True)
    assert self._asked_gap(CP, gap=1.5 * 30 + 6) == 1.9
