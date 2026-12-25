#!/usr/bin/env python3
import time

import numpy as np

import openpilot.cereal.messaging as messaging
from opendbc.car.interfaces import ACCEL_MIN, ACCEL_MAX
from openpilot.common.constants import CV
from openpilot.common.filter_simple import FirstOrderFilter
from openpilot.common.options import OptionKeys
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.modeld.constants import ModelConstants
from openpilot.selfdrive.controls.lib.accel_boost import AccelBoost
from openpilot.selfdrive.controls.lib.curve_speed import CurveSpeed
from openpilot.selfdrive.controls.lib.longcontrol import LongCtrlState
from openpilot.selfdrive.controls.lib.longitudinal_mpc_lib.long_mpc import LongitudinalMpc, LongitudinalPlanSource, MPC_SOURCES
from openpilot.selfdrive.controls.lib.longitudinal_mpc_lib.long_mpc import T_IDXS as T_IDXS_MPC
from openpilot.selfdrive.controls.lib.drive_helpers import CONTROL_N, get_accel_from_plan, should_stop
from openpilot.selfdrive.controls.lib.driving_prefs import (DrivingPrefs, FullAuthorityLatch, apply_longitudinal_caps,
                                                            is_emergency_braking, needs_full_braking_authority, read_driving_prefs)
from openpilot.selfdrive.controls.lib.slower_reason import LIMIT_MARGIN, MODEL_MARGIN, MODEL_SPEEDS_UP, Reason as SlowReason, SlowerReason
from openpilot.selfdrive.controls.lib.speed_limit import clamp_speed_limit_offset_mph, speed_limit_cap_ms
from openpilot.selfdrive.car.cruise import V_CRUISE_MAX, V_CRUISE_UNSET
from openpilot.common.swaglog import cloudlog

J_CRUISE_VALS = [1.6, 1.2, 0.8, 0.6]
J_CRUISE_BP = [0., 10.0, 25., 40.]
A_CRUISE_MIN = -0.5
A_FORCE_DECEL_MIN = -1.2  # unresponsive driver, soft disable
CONTROL_N_T_IDX = ModelConstants.T_IDXS[:CONTROL_N]


def get_cruise_accel(v_cruise, v_ego, a_cruise_prev, a_target_prev, dt, a_min=A_CRUISE_MIN):
  target_accel = np.clip(v_cruise - v_ego, a_min, ACCEL_MAX)
  j_cruise = np.interp(v_ego, J_CRUISE_BP, J_CRUISE_VALS)
  target_accel = float(np.clip(target_accel, min(a_cruise_prev, a_target_prev) - j_cruise * dt, a_cruise_prev + j_cruise * dt))

  return target_accel


class LongitudinalPlanner:
  def __init__(self, CP, init_v=0.0, init_a=0.0, dt=DT_MDL, params=None):
    self.CP = CP
    # Driving-feel prefs (driving_prefs.py). params=None (tests/sims) keeps
    # the validated defaults; plannerd passes the real Params handle.
    self._params = params
    self._prefs = DrivingPrefs()
    self._prefs_read_counter = 0
    self.speed_limit_enabled = False
    self.speed_limit_offset = 0
    self.slower = SlowerReason(dt)
    self._full_authority_latch = FullAuthorityLatch()
    self.mpc = LongitudinalMpc(dt=dt)
    self.fcw = False
    self.dt = dt
    self.accel_boost = AccelBoost()
    self.curve_speed = CurveSpeed(dt)

    self.v_desired_filter = FirstOrderFilter(init_v, 2.0, self.dt)
    self.a_cruise = init_a
    self.output_a_target = init_a
    self.output_should_stop = False

    self.v_desired_trajectory = np.zeros(CONTROL_N)
    self.a_desired_trajectory = np.zeros(CONTROL_N)
    self.j_desired_trajectory = np.zeros(CONTROL_N)

  def _update_driving_prefs(self):
    # Re-read prefs at ~1 s cadence (planner runs at DT_MDL), not every cycle.
    if self._params is not None and self._prefs_read_counter % max(1, round(1.0 / self.dt)) == 0:
      self._prefs = read_driving_prefs(self._params)
      self.speed_limit_enabled = self._params.get_bool(OptionKeys.SPEED_LIMIT_ASSIST)
      self.speed_limit_offset = clamp_speed_limit_offset_mph(self._params.get(OptionKeys.SPEED_LIMIT_OFFSET, return_default=True))
      self.slower.enabled = self.CP.openpilotLongitudinalControl and self._params.get_bool(OptionKeys.WHY_SLOWER)
    self._prefs_read_counter += 1
    # First-generation Autopilot honesty: stock Tesla Traffic-Aware Cruise
    # Control (TACC) normally controls speed and openpilot only steers.
    # Speed preferences apply only when openpilot speed control is active
    # (experimental Autospeed); with stock Tesla cruise the planner output
    # is exactly as before and stock cruise keeps its own settings.
    return self._prefs if self.CP.openpilotLongitudinalControl else None

  def update(self, sm):
    prefs = self._update_driving_prefs()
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
    reset_state = reset_state or not v_cruise_initialized

    if reset_state:
      self.v_desired_filter.x = v_ego
      self.output_a_target = np.clip(sm['carState'].aEgo, ACCEL_MIN, ACCEL_MAX)
      self.a_cruise = self.output_a_target
      self.accel_boost.reset()
      self.curve_speed.reset()
      self.slower.reset()
      self._full_authority_latch.reset()

    # Prevent divergence, smooth in current v_ego
    self.v_desired_filter.x = max(0.0, self.v_desired_filter.update(v_ego))

    # No change cost when user is controlling the speed, or when standstill
    prev_accel_constraint = not (reset_state or sm['carState'].standstill)

    self.mpc.set_weights(prev_accel_constraint, personality=personality,
                         jerk_cost_factor=prefs.jerk_cost_factor if prefs is not None else 1.0)
    if self.CP.openpilotLongitudinalControl:
      self.mpc.set_cur_state(self.v_desired_filter.x, self.output_a_target)
      self.mpc.update(sm['modelV2'], sm['radarState'], personality=personality,
                      nap_follow_dist=prefs.t_follow if prefs is not None else None)
    else:
      self.mpc.set_cur_state(v_ego, sm['carState'].aEgo)
      self.mpc.update(None, sm['radarState'], personality=personality)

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
    self.a_cruise = get_cruise_accel(v_target, self.v_desired_filter.x, self.a_cruise, self.output_a_target, self.dt, a_cruise_min)
    cruise_should_stop = should_stop(v_ego, self.a_cruise)

    output_a_target_e2e = self.accel_boost.update(sm, output_a_target_e2e, curve_offset)

    candidates = [(output_a_target_mpc, self.mpc.source, output_should_stop_mpc),
                  (self.a_cruise, LongitudinalPlanSource.cruise, cruise_should_stop),
                  (output_a_target_e2e, LongitudinalPlanSource.e2e, output_should_stop_e2e)]

    following_car = self.mpc.source in MPC_SOURCES and (sm['radarState'].leadOne.present or sm['radarState'].leadTwo.present)
    model_reason = SlowReason.stop if output_should_stop_e2e else SlowReason.curve if curve_offset < -0.05 else SlowReason.model
    self.slower.update((
      (output_a_target_mpc, SlowReason.traffic if following_car else SlowReason.none),
      (self.a_cruise, SlowReason.limit if v_target < v_cruise - LIMIT_MARGIN else SlowReason.none),
      (output_a_target_e2e + MODEL_MARGIN if output_a_target_e2e < MODEL_SPEEDS_UP else None, model_reason),
    ))
    output_a_target, self.mpc.source, _ = min(candidates, key=lambda c: c[0])
    self.output_should_stop = any(should_stop for _, _, should_stop in candidates)
    if prefs is not None:
      # Comfort cap on the output target only, and only in Smooth:
      # Standard (the default) and Firm have no comfort cap. Emergency
      # braking (forward collision warning, forced slowing for an
      # unresponsive driver, or a lead inside the desired safe gap), a
      # model-requested stop, end-to-end (e2e) model braking and curve
      # slowing always keep full authority, held for about 2 seconds
      # after they clear. The planner's a_min parameter, danger-zone
      # cost, and longcontrol limits are never scaled by a preference.
      emergency = any(
        is_emergency_braking(v_ego, lead.present, lead.dRel, lead.vLead, prefs.t_follow,
                             fcw=self.fcw, force_decel=sm['controlsState'].forceDecel)
        for lead in (sm['radarState'].leadOne, sm['radarState'].leadTwo))
      full_authority = self._full_authority_latch.update(
        needs_full_braking_authority(emergency, self.output_should_stop,
                                     output_a_target_e2e, curve_offset, prefs.decel_profile),
        self.dt)
      self.output_a_target = apply_longitudinal_caps(output_a_target, prefs.accel_profile, prefs.decel_profile,
                                                     ACCEL_MAX, ACCEL_MIN, full_authority)
    else:
      self.output_a_target = np.clip(output_a_target, ACCEL_MIN, ACCEL_MAX)

    self.v_desired_filter.x = self.v_desired_filter.x + self.dt * (self.output_a_target + a_prev) / 2.0

  def _speed_limit_cruise(self, sm, v_cruise):
    """The speed cruise aims for: the driver's, or the road's limit plus the offset where that is lower.

    One target for both, so that slowing down for a limit and going back to the driver's speed can't work against each
    other. Cruise asks for A_CRUISE_MIN at most, so a mere speed limit never brakes hard. With Tesla's own cruise, which
    sets the speed by itself, this does nothing."""
    if not self.speed_limit_enabled or not self.CP.openpilotLongitudinalControl:
      return v_cruise
    return speed_limit_cap_ms(sm['speedLimitMap'].speedLimit, self.speed_limit_offset, v_cruise,
                              valid=bool(sm.valid['speedLimitMap']), age_s=time.monotonic() - sm.recv_time['speedLimitMap'])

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
    longitudinalPlan.preapSlower = self.slower.reason

    pm.send('longitudinalPlan', plan_send)
