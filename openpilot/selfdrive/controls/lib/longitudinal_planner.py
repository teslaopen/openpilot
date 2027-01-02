#!/usr/bin/env python3
import math
import time

import numpy as np

import openpilot.cereal.messaging as messaging
from openpilot.cereal import log
from opendbc.car.interfaces import ACCEL_MIN, ACCEL_MAX
from openpilot.common.constants import CV
from openpilot.common.filter_simple import FirstOrderFilter
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.modeld.constants import ModelConstants
from openpilot.selfdrive.controls.lib.accel_boost import AccelBoost
from openpilot.selfdrive.controls.lib.curve_speed import CurveSpeed
from openpilot.selfdrive.controls.lib.slower_reason import LIMIT_MARGIN, Reason as SlowReason, SlowerReason
from openpilot.selfdrive.controls.lib.longcontrol import LongCtrlState
from openpilot.selfdrive.controls.lib.longitudinal_mpc_lib.long_mpc import LongitudinalMpc, LongitudinalPlanSource, MPC_SOURCES
from openpilot.selfdrive.controls.lib.longitudinal_mpc_lib.long_mpc import get_safe_obstacle_distance
from openpilot.selfdrive.controls.lib.longitudinal_mpc_lib.long_mpc import T_IDXS as T_IDXS_MPC
from openpilot.selfdrive.controls.lib.driving_prefs import (accel_clip_bound, clamp_accel_profile, clamp_decel_profile,
                                                             clamp_follow_distance, comfort_decel_cap, e2e_autospeed_allowed,
                                                             jerk_cost_factor, preap_follow_seconds, read_follow_step, DECEL_SMOOTH,
                                                             DEFAULT_ACCEL_PROFILE, DEFAULT_DECEL_PROFILE, FOLLOW_DISTANCE_MIN,
                                                             FOLLOW_DISTANCE_SHORTEST)
from openpilot.selfdrive.controls.lib.driving_prefs import ACCEL_GENTLE
from openpilot.selfdrive.controls.lib.enjoyment_long import (bound_experimental_accel, clamp_curve_strength,
                                                              clamp_speed_limit_offset_mph,
                                                              conditional_experimental_active, curve_accel_cap,
                                                              speed_limit_cap_ms)
from openpilot.selfdrive.controls.lib.float_gap import FloatGap
from openpilot.selfdrive.controls.lib.gap_lock import GapLock
from openpilot.selfdrive.controls.lib.model_stop import FIRST_SIGN_ACCEL, ModelStop, begins_to_stop
from openpilot.selfdrive.controls.lib.stop_targets import stop_targets
from openpilot.common.params import Params
from openpilot.selfdrive.controls.lib.drive_helpers import CONTROL_N, get_accel_from_plan, should_stop
from openpilot.selfdrive.car.cruise import V_CRUISE_MAX, V_CRUISE_UNSET
from openpilot.common.swaglog import cloudlog

LaneChangeState = log.LaneChangeState

J_CRUISE_VALS = [1.6, 1.2, 0.8, 0.6]
J_CRUISE_BP = [0., 10.0, 25., 40.]
A_CRUISE_MIN = -0.5
LIMIT_AHEAD_S = 1.5  # a tap still pulls this long: aiming where the car will be, not where it is, keeps it from going 2 mph past the limit
LOCK_LIMIT_NEAR = 1.0  # m/s over the road's limit or the driver's maximum: from there on slowing down is cruise's job
A_FORCE_DECEL_MIN = -1.2  # unresponsive driver, soft disable
CONTROL_N_T_IDX = ModelConstants.T_IDXS[:CONTROL_N]

# Pre-AP follow-mode accel cap: imported lazily to avoid circular deps.
# The constants live in opendbc (car-specific); if the pinned opendbc
# does not provide them, the cap is skipped rather than invented here.
_preap_follow_cache = None
def _get_preap_follow_limit(v_ego):
  global _preap_follow_cache
  if _preap_follow_cache is None:
    try:
      from opendbc.car.tesla.preap.constants import ACCEL_PREAP_BP, ACCEL_PREAP_FOLLOW
      _preap_follow_cache = (ACCEL_PREAP_BP, ACCEL_PREAP_FOLLOW)
    except ImportError:
      _preap_follow_cache = (None, None)
  bp, v = _preap_follow_cache
  if bp is None:
    return None
  return float(np.interp(v_ego, bp, v))

# Stop signs and lights on the map (NAPMapStopSigns, speedlimitd)
MAP_STOP_AGE_S = 2.0     # s, it comes twice a second
MAP_STOP_ACCEL_MIN = -0.7  # m/s^2, still with cruise on: stalk_acc.REGEN_DROP_ACCEL is far below
MAP_STOP_SAY_S = 5.0     # s before the sign
MAP_STOP_SAY_M = 30.0    # m, at least
MAP_STOP_QUIET_S = 4.0   # s, not twice for one sign
MAP_STOP_SPEED = 3.0     # m/s, slower than this the driver is stopping
LIGHT_NEAR = 250.0       # m, as far as the plan of the driving model reaches


def get_cruise_accel(v_cruise, v_ego, a_cruise_prev, a_target_prev, dt, a_min=A_CRUISE_MIN):
  target_accel = np.clip(v_cruise - v_ego, a_min, ACCEL_MAX)
  j_cruise = np.interp(v_ego, J_CRUISE_BP, J_CRUISE_VALS)
  target_accel = float(np.clip(target_accel, min(a_cruise_prev, a_target_prev) - j_cruise * dt, a_cruise_prev + j_cruise * dt))

  return target_accel


class LongitudinalPlanner:
  def __init__(self, CP, init_v=0.0, init_a=0.0, dt=DT_MDL):
    self.CP = CP
    self.mpc = LongitudinalMpc(dt=dt)
    self.fcw = False
    self.dt = dt
    self.accel_boost = AccelBoost()
    self.curve_speed = CurveSpeed(dt)

    self.v_desired_filter = FirstOrderFilter(init_v, 2.0, self.dt)
    self.a_cruise = init_a
    self.output_a_target = init_a
    self.output_should_stop = False

    # Pre-AP (teslaopen): stalk following / pedal longitudinal. Defaults
    # reproduce pre-port behaviour; see driving_prefs.py.
    self._is_preap = (CP.brand == "tesla" and CP.carFingerprint == "TESLA_MODEL_S_PREAP")
    # Enjoyment longitudinal toggles are car-agnostic (AP-portable);
    # pre-AP specifics below stay gated on _is_preap.
    self._params = Params()
    self._alpha_longitudinal = self._params.get_bool("AlphaLongitudinalEnabled") if self._is_preap else False
    # Brake authority only with fitted pedal box or iBooster (audit S1-3).
    self._brake_authority = bool(self._is_preap and (self._params.get_bool("NAPPedalEnabled") or self._params.get_bool("NAPiBoosterEnabled")))
    # Following by stepping stock cruise: the model may only slow it for a stop.
    self._stalk_following = self._is_preap and CP.openpilotLongitudinalControl and not self._params.get_bool("NAPPedalEnabled")
    # A pedal box with stop and go (preap/stop_go.py) needs to know what is ahead
    self._pedal = self._is_preap and CP.openpilotLongitudinalControl and not self._stalk_following
    self._stop_and_go = self._pedal and self._params.get_bool("NAPStopAndGo")
    self.model_stop = ModelStop(dt)
    self.float_gap = FloatGap(dt)
    self.gap_lock = GapLock(dt)
    self.lock_speed = 0.0  # m/s, 0 for none
    self.for_map_stop = False       # a stop sign on the map holds cruise back
    self.say_map_stop = False
    self.map_stop_said_s = MAP_STOP_QUIET_S + 1.0  # since it was said
    self.nap_follow_dist = read_follow_step(self._params) if self._is_preap else None
    self.nap_adaptive_accel = self._params.get_bool("NAPAdaptiveAccel") if self._is_preap else False
    self.driving_accel_profile = clamp_accel_profile(self._params.get("DrivingAccelProfile", return_default=True)) if self._is_preap else DEFAULT_ACCEL_PROFILE
    self.driving_decel_profile = clamp_decel_profile(self._params.get("DrivingDecelProfile", return_default=True)) if self._is_preap else DEFAULT_DECEL_PROFILE
    self._decel_emergency = False
    self._frame = 0
    self.slower = SlowerReason(dt)
    self._read_enjoyment_params()

    self.v_desired_trajectory = np.zeros(CONTROL_N)
    self.a_desired_trajectory = np.zeros(CONTROL_N)
    self.j_desired_trajectory = np.zeros(CONTROL_N)

  def _read_enjoyment_params(self):
    # All off by default; stock behaviour until the driver enables one.
    self.curve_speed_enabled = self._params.get_bool("NAPCurveSpeed")
    self.curve_speed_strength = clamp_curve_strength(self._params.get("NAPCurveSpeedStrength", return_default=True))
    self.speed_limit_enabled = self._params.get_bool("NAPSpeedLimitAssist")
    self.map_stops_enabled = self._stalk_following and self._params.get_bool("NAPMapStopSigns")
    self.speed_limit_offset = clamp_speed_limit_offset_mph(self._params.get("NAPSpeedLimitOffset", return_default=True))
    self.cond_exp_enabled = self._params.get_bool("NAPConditionalExperimental")
    self.cond_exp_curve = self._params.get_bool("NAPCondExpCurve")
    self.cond_exp_lead = self._params.get_bool("NAPCondExpLead")
    self.cond_exp_stop = self._params.get_bool("NAPCondExpStop")
    self.slower.enabled = self._stalk_following and self._params.get_bool("NAPWhySlower")

  def update(self, sm):
    self._frame += 1
    if self._frame % 20 == 0:  # ~1 s cadence, live-editable
      self._read_enjoyment_params()
    if self._is_preap and self._frame % 20 == 0:
      # AlphaLongitudinalEnabled snapshotted at init (audit S1-3): no mid-drive switch-on
      self.nap_follow_dist = read_follow_step(self._params)
      self.nap_adaptive_accel = self._params.get_bool("NAPAdaptiveAccel")
      self._stop_and_go = self._pedal and self._params.get_bool("NAPStopAndGo")
      self.driving_accel_profile = clamp_accel_profile(self._params.get("DrivingAccelProfile", return_default=True))
      self.driving_decel_profile = clamp_decel_profile(self._params.get("DrivingDecelProfile", return_default=True))

      if sm['carState'].preapStalkPush.calm:  # calm traffic, see preap/stalk_push.py
        self.nap_follow_dist = clamp_follow_distance(self.nap_follow_dist + 1, FOLLOW_DISTANCE_SHORTEST)
        self.driving_accel_profile = ACCEL_GENTLE

    v_ego = sm['carState'].vEgo
    personality = sm['selfdriveState'].personality
    v_cruise_kph = min(sm['carState'].vCruise, V_CRUISE_MAX)
    v_cruise = v_cruise_kph * CV.KPH_TO_MS
    a_cruise_min = A_CRUISE_MIN
    if sm['controlsState'].forceDecel:
      v_cruise = 0.0
      a_cruise_min = A_FORCE_DECEL_MIN

    long_control_off = sm['controlsState'].longControlState == LongCtrlState.off

    # Reset current state when not engaged, or user is controlling the speed
    reset_state = long_control_off if self.CP.openpilotLongitudinalControl else not sm['selfdriveState'].enabled
    # PCM cruise speed may be updated a few cycles later, check if initialized
    v_cruise_initialized = sm['carState'].vCruise != V_CRUISE_UNSET
    reset_state = reset_state or not v_cruise_initialized or not math.isfinite(v_cruise)
    if not math.isfinite(v_cruise):
      cloudlog.warning("Longitudinal planner received a non-finite cruise speed; using current speed")
      v_cruise = v_ego

    if reset_state:
      self.v_desired_filter.x = v_ego
      self.output_a_target = np.clip(sm['carState'].aEgo, ACCEL_MIN, ACCEL_MAX)
      self.a_cruise = self.output_a_target
      self.accel_boost.reset()
      self.curve_speed.reset()
      self.slower.reset()
      # With the driver's foot on the accelerator a planned stop is still a planned
      # stop: cruise must not be offered into a red light.
      if not (self._stalk_following and sm['selfdriveState'].enabled):
        self.model_stop.reset()
      self.float_gap.reset()
      self.gap_lock.reset()

    # Prevent divergence, smooth in current v_ego
    self.v_desired_filter.x = max(0.0, self.v_desired_filter.update(v_ego))

    # No change cost when user is controlling the speed, or when standstill
    prev_accel_constraint = not (reset_state or sm['carState'].standstill)

    self.mpc.set_weights(prev_accel_constraint, personality=personality,
                         jerk_cost_factor=jerk_cost_factor(self.driving_accel_profile, self.driving_decel_profile))
    # Pre-AP only: 3 s by default, under 2 s only behind its warning. Other cars keep their own distances.
    t_follow = None
    if self._is_preap:
      t_follow = preap_follow_seconds(self.nap_follow_dist)
      if self._stalk_following:
        leads = (sm['radarState'].leadOne, sm['radarState'].leadTwo)
        locked = self.gap_lock.update(t_follow, v_ego, leads) if not reset_state else None
        t_follow = self.float_gap.update(t_follow, v_ego, leads)
    if self.CP.openpilotLongitudinalControl:
      self.mpc.set_cur_state(self.v_desired_filter.x, self.output_a_target)
      self.mpc.update(sm['modelV2'], sm['radarState'], personality=personality, t_follow=t_follow)
    else:
      self.mpc.set_cur_state(v_ego, sm['carState'].aEgo)
      self.mpc.update(None, sm['radarState'], personality=personality, t_follow=t_follow)

    self.v_desired_trajectory = np.interp(CONTROL_N_T_IDX, T_IDXS_MPC, self.mpc.v_solution)
    self.a_desired_trajectory = np.interp(CONTROL_N_T_IDX, T_IDXS_MPC, self.mpc.a_solution)
    self.j_desired_trajectory = np.interp(CONTROL_N_T_IDX, T_IDXS_MPC[:-1], self.mpc.j_solution)

    # TODO counter is only needed because radar is glitchy, remove once radar is gone
    self.fcw = self.mpc.crash_cnt > 2 and not sm['carState'].standstill
    if self.fcw:
      cloudlog.info("FCW triggered")

    # Save starting point for next iteration
    a_prev = self.output_a_target

    action_t =  self.CP.longitudinalActuatorDelay + DT_MDL
    output_a_target_mpc = get_accel_from_plan(self.v_desired_trajectory, self.a_desired_trajectory, CONTROL_N_T_IDX,
                                              action_t=action_t)
    output_should_stop_mpc = should_stop(v_ego, output_a_target_mpc)
    curve_offset = self.curve_speed.update(sm['modelV2'], sm['vehicleParameters'].roll)
    output_a_target_e2e = sm['modelV2'].action.desiredAcceleration + curve_offset
    output_should_stop_e2e = sm['modelV2'].action.shouldStop

    v_target = self._speed_limit_cruise(sm, v_cruise)
    self.a_cruise = get_cruise_accel(v_target, self.v_desired_filter.x, self.a_cruise, self.output_a_target, self.dt,
                                      min(a_cruise_min, MAP_STOP_ACCEL_MIN) if self.for_map_stop else a_cruise_min)
    cruise_should_stop = should_stop(v_ego, self.a_cruise)

    output_a_target_e2e = self.accel_boost.update(sm, output_a_target_e2e, curve_offset)

    candidates = [(output_a_target_mpc, self.mpc.source, output_should_stop_mpc),
                  (self.a_cruise, LongitudinalPlanSource.cruise, cruise_should_stop)]
    # Autospeed bounding (pre-AP): the full e2e/model candidate (incl. curve
    # slowdown) is only actuated with gas+brake authority explicitly
    # enabled, see driving_prefs.e2e_autospeed_allowed. Stalk following only
    # takes the model's own request, without curve offset or accel boost,
    # while the model plans to stop, and only to slow down. Regen cannot
    # finish a stop: stalk_acc.py tells the driver to brake.
    lead_present = sm['radarState'].leadOne.present or sm['radarState'].leadTwo.present
    model_stop = first_sign = False
    if self._stalk_following:
      velocity = sm['modelV2'].velocity
      model_stop = self.model_stop.update(v_ego, velocity.x)
      first_sign = self.model_stop.update_first_sign(not lead_present and begins_to_stop(v_ego, velocity.x, velocity.t, sm['modelV2'].orientationRate.z),
                                                     0 < self._on_map(sm, 'lightDistance') < LIGHT_NEAR)
    if e2e_autospeed_allowed(self._is_preap, self._alpha_longitudinal, self._brake_authority):
      candidates.append((output_a_target_e2e, LongitudinalPlanSource.e2e, output_should_stop_e2e))
    elif model_stop:
      candidates.append((self.model_stop.accel(sm['modelV2'].action.desiredAcceleration), LongitudinalPlanSource.e2e, output_should_stop_e2e))
    elif first_sign:
      candidates.append((FIRST_SIGN_ACCEL, LongitudinalPlanSource.e2e, False))

    # Driving-enjoyment longitudinal (all off by default). Caps only
    # ever slow the car; nothing here can exceed the driver's set
    # maximum (v_cruise) or create brake authority. On stalk
    # following a negative request drops stock cruise / uses regen:
    # it cannot friction-brake, stop or hold, and the settings say so.
    driver_max = v_cruise if v_cruise_initialized and math.isfinite(v_cruise) else None
    cond_exp = conditional_experimental_active(
      enabled=self.cond_exp_enabled, trigger_curve=self.cond_exp_curve,
      trigger_lead=self.cond_exp_lead, trigger_stop=self.cond_exp_stop,
      curve_offset=curve_offset, lead_present=lead_present,
      stop_ahead=bool(model_stop), brake_authority=self._brake_authority)
    if cond_exp and not e2e_autospeed_allowed(self._is_preap, self._alpha_longitudinal, self._brake_authority):
      # Experimental model speed only while a chosen trigger holds,
      # bounded at the driver's set maximum. Stop trigger already
      # required brake authority inside the helper.
      candidates.append((bound_experimental_accel(output_a_target_e2e, v_ego, driver_max),
                         LongitudinalPlanSource.e2e, output_should_stop_e2e and self._brake_authority))
    curve_cap = curve_accel_cap(curve_offset, self.curve_speed_strength,
                                enabled=self.curve_speed_enabled or (cond_exp and self.cond_exp_curve))
    if curve_cap is not None:
      candidates.append((curve_cap, LongitudinalPlanSource.cruise, False))

    # The car can't stop for it: said once, where the camera hasn't seen the sign by now. If it has, that is slowing the car already
    to_sign, CS = self._on_map(sm, 'stopDistance'), sm['carState']
    say = (not reset_state and 0 < to_sign < (2 if self.say_map_stop else 1) * max(MAP_STOP_SAY_S * v_ego, MAP_STOP_SAY_M) and v_ego > MAP_STOP_SPEED and
           not model_stop and not CS.gasPressed and not CS.preapDriverBrake)
    self.map_stop_said_s = 0.0 if self.say_map_stop else self.map_stop_said_s + self.dt
    self.say_map_stop = say and (self.say_map_stop or self.map_stop_said_s > MAP_STOP_QUIET_S)  # GPS moves back and forth a little

    following_car = self.mpc.source in MPC_SOURCES and lead_present
    self.slower.update((
      (output_a_target_mpc, SlowReason.traffic if following_car else SlowReason.none),
      (self.a_cruise, SlowReason.none if v_target >= v_cruise - LIMIT_MARGIN else SlowReason.stop if self.for_map_stop else SlowReason.limit),
      (self.model_stop.accel(sm['modelV2'].action.desiredAcceleration) if model_stop else FIRST_SIGN_ACCEL if first_sign else None,
       SlowReason.stop),
      (bound_experimental_accel(output_a_target_e2e, v_ego, driver_max) if cond_exp else None, SlowReason.model),
      (curve_cap, SlowReason.curve),
    ))
    if self._stalk_following:
      # The gap may only decide while nothing else asks for less
      others = [a for a, _, _ in candidates[2:]]
      overtaking = not lead_present and sm['modelV2'].meta.laneChangeState != LaneChangeState.off
      free = (v_target > v_ego - LOCK_LIMIT_NEAR and not overtaking and
              not (others and min(others) < min(output_a_target_mpc, self.a_cruise)))
      self.lock_speed = min(locked, v_target) if locked is not None and free else 0.0
    output_a_target, self.mpc.source, _ = min(candidates, key=lambda c: c[0])
    self.output_should_stop = any(should_stop for _, _, should_stop in candidates)

    if self._is_preap:
      output_a_target = self._apply_preap_bounds(sm, v_ego, personality, output_a_target)

    self.output_a_target = np.clip(output_a_target, ACCEL_MIN, ACCEL_MAX)

    self.v_desired_filter.x = self.v_desired_filter.x + self.dt * (self.output_a_target + a_prev) / 2.0

  def _on_map(self, sm, what: str) -> float:
    """What the map says of stop signs and lights, 0 for nothing or with NAPMapStopSigns off."""
    if not self.map_stops_enabled or not sm.valid['speedLimitMap'] or not 0 <= time.monotonic() - sm.recv_time['speedLimitMap'] < MAP_STOP_AGE_S:
      return 0.0
    value = float(getattr(sm['speedLimitMap'], what))
    return value if math.isfinite(value) else 0.0

  def _speed_limit_cruise(self, sm, v_cruise):
    """The speed cruise aims for: the driver's, or the road's limit plus the offset where that is lower, or less on the way to a stop
    sign on the map.

    One target for both, so that slowing down for a limit and going back to the driver's speed can't work against each
    other. The most that cruise asks for is A_CRUISE_MIN: with a harder request, a car whose cruise answers softly got
    the brake alarm, and cruise switched off for full regen, for a mere speed limit."""
    self.for_map_stop = False
    if not (self.speed_limit_enabled or self.map_stops_enabled) or v_cruise <= 0:
      return v_cruise
    age_s = time.monotonic() - sm.recv_time['speedLimitMap']
    cap = speed_limit_cap_ms(sm['speedLimitMap'].speedLimit, self.speed_limit_offset, v_cruise,
                             valid=bool(sm.valid['speedLimitMap']), age_s=age_s, enabled=self.speed_limit_enabled)
    for_stop = self._on_map(sm, 'stopSpeed')
    if for_stop > 0 and for_stop < (v_cruise if cap is None else cap):
      cap, self.for_map_stop = max(for_stop, MAP_STOP_SPEED), True
    if cap is None or cap >= v_cruise:
      return v_cruise
    # Looking ahead ends a change of speed early, but never turns it around: one tap can give 0.5 to 0.8 m/s^2, and with
    # that much the car was told to slow down while still under the limit. Tap up, tap down, and that every 5 s.
    v = self.v_desired_filter.x
    ahead = cap - LIMIT_AHEAD_S * sm['carState'].aEgo
    return min(v_cruise, max(min(cap, v), min(max(cap, v), ahead)))

  def _is_decel_emergency(self, sm, v_ego):
    if self.fcw or sm['controlsState'].forceDecel or (self._stalk_following and self.model_stop.active):
      return True
    # a shorter gap must not make the Smooth braking feel hold back for longer
    t_follow = preap_follow_seconds(max(self.nap_follow_dist, FOLLOW_DISTANCE_MIN))
    safe_dist = get_safe_obstacle_distance(v_ego, t_follow)
    for lead in (sm['radarState'].leadOne, sm['radarState'].leadTwo):
      if lead.present and lead.dRel <= 1.5 * max(safe_dist, 1.0):
        return True
    return False

  def _apply_preap_bounds(self, sm, v_ego, personality, output_a_target):
    # Driving feel accel profile: scale the positive bound. In 1.0 there
    # is no get_max_accel()/turn clip in the planner, so the ceiling is
    # ACCEL_MAX; Gentle caps at 65% of it, Standard/Brisk leave the
    # positive output unchanged here (Brisk still differs via jerk cost).
    if output_a_target > 0:
      # The camera loses a far lead for a moment now and then: speeding up at
      # once meant slowing down again when it came back. Changing lanes is the
      # exception: there the lead is really gone.
      lane_change = sm['modelV2'].meta.laneChangeState != LaneChangeState.off
      lead = sm['radarState'].leadOne.present or sm['radarState'].leadTwo.present
      if self._stalk_following and self.float_gap.just_lost and not lane_change and not lead:
        output_a_target = 0.0
      output_a_target = min(output_a_target, accel_clip_bound(ACCEL_MAX, self.driving_accel_profile, ACCEL_MAX))

    # Comfort decel cap (Smooth only, never in an emergency or for a planned
    # stop). Standard/Firm are not capped here: the pedal's -1.5 is its PID
    # floor downstream, and stalk following has no floor above ACCEL_MIN.
    self._decel_emergency = self._is_decel_emergency(sm, v_ego)
    if self.driving_decel_profile == DECEL_SMOOTH and not self._decel_emergency:
      output_a_target = max(output_a_target, comfort_decel_cap(self.driving_decel_profile, emergency=False))

    # Adaptive accel: cap positive accel when close to a lead to prevent
    # overshoot -> regen -> overshoot oscillation (pre-port logic, now
    # applied to the selected output instead of the old accel_clip).
    if self.nap_adaptive_accel and sm['radarState'].leadOne.present and output_a_target > 0:
      follow_limit = _get_preap_follow_limit(v_ego)
      if follow_limit is not None:
        t_follow = preap_follow_seconds(self.nap_follow_dist)
        safe_dist = get_safe_obstacle_distance(v_ego, t_follow)
        ratio = sm['radarState'].leadOne.dRel / max(safe_dist, 1.0)
        cap_strength = float(np.clip(1.0 - (ratio - 1.2) / 0.3, 0.0, 1.0))
        if cap_strength > 0:
          blended = output_a_target * (1.0 - cap_strength) + follow_limit * cap_strength
          output_a_target = min(output_a_target, blended)
    return output_a_target

  def publish(self, sm, pm):
    plan_send = messaging.new_message('longitudinalPlan')

    plan_send.valid = sm.all_checks()

    longitudinalPlan = plan_send.longitudinalPlan
    longitudinalPlan.modelMonoTime = sm.logMonoTime['modelV2']
    longitudinalPlan.processingDelay = (plan_send.logMonoTime - sm.logMonoTime['modelV2']) / 1e9
    longitudinalPlan.solverExecutionTime = self.mpc.solve_time

    longitudinalPlan.speeds = self.v_desired_trajectory.tolist()
    longitudinalPlan.accels = self.a_desired_trajectory.tolist()
    longitudinalPlan.jerks = self.j_desired_trajectory.tolist()

    longitudinalPlan.hasLead = sm['radarState'].leadOne.present or sm['radarState'].leadTwo.present
    longitudinalPlan.longitudinalPlanSource = self.mpc.source
    longitudinalPlan.fcw = self.fcw

    longitudinalPlan.aTarget = float(self.output_a_target)
    longitudinalPlan.shouldStop = bool(self.output_should_stop)
    longitudinalPlan.allowBrake = True
    longitudinalPlan.preapMapStop = bool(self.say_map_stop)
    longitudinalPlan.preapStopAhead = bool(self._stalk_following and self.model_stop.active)
    if self._stalk_following:
      longitudinalPlan.preapFollowSpeed = float(self.lock_speed)
      longitudinalPlan.preapSlower = self.slower.reason
      longitudinalPlan.preapStopTargets = stop_targets(sm['modelV2'], sm['radarState'], self.model_stop.where)
    elif self._stop_and_go:
      longitudinalPlan.preapStopTargets = stop_targets(sm['modelV2'], sm['radarState'], False)

    pm.send('longitudinalPlan', plan_send)
