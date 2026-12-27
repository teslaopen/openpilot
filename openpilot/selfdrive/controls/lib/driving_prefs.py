#!/usr/bin/env python3
"""Pure, dependency-free logic for the "Driving feel" preferences.

Defaults: follow distance 5 (= 3.0 s, pre-AP cars only), accel profile Standard, decel
profile Standard, lane offset 0 cm.

Everything here is a pure function of the raw param values so it can be
unit-tested off-car (selfdrive/controls/tests/test_driving_prefs.py) and
shared by the longitudinal planner and the settings UI. The UI imports
this module for labels/clamping; it must stay free of cereal/numpy/raylib
imports.

Safety boundaries (do not weaken):
  * Accel factor only scales the planner's positive output clip bound and
    the result is capped at the existing get_max_accel() ceiling.
  * Comfort decel cap never reduces braking in an emergency: emergency
    always returns the full -1.5 m/s^2 (the pedal's PID floor), and the
    planner then does not apply the cap at all.
  * Nothing here touches the MPC a_min/a_max, the planner emergency
    (negative) clip path in an emergency, or danger-zone costs.
"""
from __future__ import annotations

import math

# Param keys (registered PERSISTENT in common/params_keys.h)
PARAM_FOLLOW_DISTANCE = "NAPFollowGap"
PARAM_SHORT_GAP_ACCEPTED = "NAPShortGapAccepted"
PARAM_ACCEL_PROFILE = "DrivingAccelProfile"
PARAM_DECEL_PROFILE = "DrivingDecelProfile"
PARAM_LANE_OFFSET_CM = "DrivingLaneOffsetCm"

# Defaults = previous behaviour, except following distance (tester request 2026-12-22)
DEFAULT_FOLLOW_DISTANCE = 5   # 3.0 s
DEFAULT_ACCEL_PROFILE = 1   # Standard
DEFAULT_DECEL_PROFILE = 1   # Standard
DEFAULT_LANE_OFFSET_CM = 0

# Pre-AP cars have no brakes openpilot can use, so 2 s is the shortest gap without
# a warning and 3 s the default (2026-12-23). The steps under 1 are shorter than that
# (owner, 2026-12-27) and count only once their warning was accepted, see follow_step().
# They are numbered downwards, so that every saved step still means the same seconds, and
# an older version takes them for its shortest. The older NAPFollowDistance setting (0.7 to 4 s)
# is no longer read, so everyone starts at the default. Pre-AP only: cars with
# Autopilot hardware keep the distances of get_T_FOLLOW (long_mpc.py).
FOLLOW_DISTANCE_MIN = 1
FOLLOW_DISTANCE_MAX = 7
FOLLOW_DISTANCE_SHORTEST = -4
PREAP_FOLLOW_SECONDS = (0.7, 1.0, 1.2, 1.5, 1.8,            # steps -4..0, behind the warning
                        2.0, 2.2, 2.5, 2.8, 3.0, 3.5, 4.0)  # steps 1..7

ACCEL_GENTLE, ACCEL_STANDARD, ACCEL_BRISK = 0, 1, 2
DECEL_SMOOTH, DECEL_STANDARD, DECEL_FIRM = 0, 1, 2
ACCEL_PROFILE_LABELS = ("Gentle", "Standard", "Brisk")
DECEL_PROFILE_LABELS = ("Smooth", "Standard", "Firm")

LANE_OFFSET_MIN_CM = -60
LANE_OFFSET_MAX_CM = 60
LANE_OFFSET_STEP_CM = 10

# Positive-accel clip factors. Gentle caps output accel at 65% of the
# current bound; Brisk may raise a bound that other logic lowered (coast /
# adaptive-follow) by 25%, but never above the get_max_accel() ceiling.
_ACCEL_CAP_FACTORS = {ACCEL_GENTLE: 0.65, ACCEL_STANDARD: 1.0, ACCEL_BRISK: 1.25}

# Jerk / accel-change cost factors for the longitudinal MPC. Higher cost =
# smoother (MPC penalises jerk and accel changes more). Standard = 1.0 so
# default weights are bit-identical to today. Gentle/Smooth 1.6x, Brisk/
# Firm 0.6x; accel and decel factors multiply (range 0.36x .. 2.56x).
_ACCEL_JERK_FACTORS = {ACCEL_GENTLE: 1.6, ACCEL_STANDARD: 1.0, ACCEL_BRISK: 0.6}
_DECEL_JERK_FACTORS = {DECEL_SMOOTH: 1.6, DECEL_STANDARD: 1.0, DECEL_FIRM: 0.6}

# Comfort decel caps (m/s^2). -1.5 is the existing pre-AP PID floor
# (opendbc preap interface get_pid_accel_limits), i.e. the most braking
# following can ever request today. Smooth asks for no more than -1.0 in
# non-emergency following; Standard/Firm keep -1.5. Firm cannot exceed
# -1.5 (that would need PID/carcontroller changes) -- it differs from
# Standard only through the lower jerk cost above.
EMERGENCY_DECEL_CAP = -1.5
_DECEL_CAPS = {DECEL_SMOOTH: -1.0, DECEL_STANDARD: -1.5, DECEL_FIRM: -1.5}


def _clamp_int(value, lo, hi, default):
  """Validate a raw param value: non-numeric/NaN/inf -> default."""
  try:
    v = float(value)
  except (TypeError, ValueError):
    return default
  if not math.isfinite(v):
    return default
  return int(max(lo, min(hi, round(v))))


def clamp_follow_distance(value, shortest=FOLLOW_DISTANCE_MIN) -> int:
  return _clamp_int(value, shortest, FOLLOW_DISTANCE_MAX, DEFAULT_FOLLOW_DISTANCE)


def shortest_follow_step(accepted) -> int:
  return FOLLOW_DISTANCE_SHORTEST if accepted else FOLLOW_DISTANCE_MIN


def follow_step(saved, accepted) -> int:
  """The step in force. One under 2 s that was saved, restored or written without its warning is 2 s."""
  return clamp_follow_distance(saved, shortest_follow_step(accepted))


def read_follow_step(params) -> int:
  return follow_step(params.get(PARAM_FOLLOW_DISTANCE, return_default=True), params.get_bool(PARAM_SHORT_GAP_ACCEPTED))


def save_follow_step(params, step: int, accepted: bool = False) -> None:
  """accepted: the driver has just accepted the warning, for a step under FOLLOW_DISTANCE_MIN."""
  if accepted:
    params.put_bool(PARAM_SHORT_GAP_ACCEPTED, True, block=True)
  params.put(PARAM_FOLLOW_DISTANCE, step, block=True)


def clamp_accel_profile(value) -> int:
  return _clamp_int(value, ACCEL_GENTLE, ACCEL_BRISK, DEFAULT_ACCEL_PROFILE)


def clamp_decel_profile(value) -> int:
  return _clamp_int(value, DECEL_SMOOTH, DECEL_FIRM, DEFAULT_DECEL_PROFILE)


def clamp_lane_offset_cm(value) -> int:
  """Clamp to -60..+60 cm in 10 cm steps (+ = right of lane centre)."""
  v = _clamp_int(value, LANE_OFFSET_MIN_CM, LANE_OFFSET_MAX_CM, DEFAULT_LANE_OFFSET_CM)
  return int(round(v / LANE_OFFSET_STEP_CM) * LANE_OFFSET_STEP_CM)


def preap_follow_seconds(follow_distance) -> float:
  """Seconds of gap for a follow-distance step in force (follow_step) on a pre-AP car."""
  return PREAP_FOLLOW_SECONDS[clamp_follow_distance(follow_distance, FOLLOW_DISTANCE_SHORTEST) - FOLLOW_DISTANCE_SHORTEST]


def accel_cap_factor(accel_profile) -> float:
  return _ACCEL_CAP_FACTORS[clamp_accel_profile(accel_profile)]


def accel_clip_bound(bound: float, accel_profile, ceiling: float) -> float:
  """Scale the planner positive clip bound, capped at the ceiling.

  Standard returns ``bound`` unchanged (exact current behaviour)."""
  factor = accel_cap_factor(accel_profile)
  if factor == 1.0 or bound <= 0.0:
    return bound
  return min(ceiling, bound * factor)


def jerk_cost_factor(accel_profile, decel_profile) -> float:
  """Multiplier for MPC jerk + accel-change costs. Standard/Standard = 1.0."""
  return (_ACCEL_JERK_FACTORS[clamp_accel_profile(accel_profile)] *
          _DECEL_JERK_FACTORS[clamp_decel_profile(decel_profile)])


def comfort_decel_cap(decel_profile, emergency: bool) -> float:
  """Most-negative comfort decel (m/s^2) allowed for this profile.

  Emergency always returns the full -1.5: the preference must never
  reduce braking when the lead is close or FCW is active."""
  if emergency:
    return EMERGENCY_DECEL_CAP
  return _DECEL_CAPS[clamp_decel_profile(decel_profile)]


def lane_offset_label(offset_cm) -> str:
  cm = clamp_lane_offset_cm(offset_cm)
  if cm == 0:
    return "Center"
  return f"{abs(cm)} cm {'right' if cm > 0 else 'left'}"


def e2e_autospeed_allowed(is_preap: bool, alpha_longitudinal_enabled: bool, brake_authority: bool = False) -> bool:
  """May the 1.0 model (e2e/autospeed) candidate actuate longitudinally?

  Upstream 1.0 always includes the model candidate in the planner's
  min(mpc, cruise, e2e) selection. On pre-AP cars without gas+brake
  authority (stalk-tap following, or stock dumb cruise) that candidate
  must be excluded: stalk taps cannot brake, stop, or hold. The one part
  stalk following does use is slowing down while the model plans to stop
  (model_stop.py), added separately in the planner.

  Autospeed is allowed on pre-AP only when the driver has explicitly
  enabled "openpilot Speed Control (gas + brake)"
  (AlphaLongitudinalEnabled, default off), which is the pedal/iBooster
  path with real brake authority. Non-pre-AP cars keep upstream 1.0
  behaviour unchanged.
  """
  if not is_preap:
    return True
  # Fail-closed (audit S1-3): alpha alone is not enough. Stalk-tap cars
  # have no brake authority, so the model must never set their speed in
  # general. Require a fitted pedal/iBooster path.
  return bool(alpha_longitudinal_enabled and brake_authority)


class FailureLogLimiter:
  """Rate-limit a repeated failure log: the first failure logs at once,
  then at most once per interval (default 10 seconds) while it keeps
  failing, instead of once per control cycle flooding the log. A success
  (reset) makes the next failure a new episode that logs at once."""

  def __init__(self, interval_seconds: float = 10.0):
    self.interval_seconds = interval_seconds
    self._last_log_time = None

  def should_log(self, now: float) -> bool:
    if self._last_log_time is None or now - self._last_log_time >= self.interval_seconds:
      self._last_log_time = now
      return True
    return False

  def reset(self) -> None:
    self._last_log_time = None


class OneTimeAlert:
  """Fire once when a condition becomes true, stay quiet while it stays
  true, and re-arm only after it has gone false again."""

  def __init__(self):
    self._alerted = False

  def update(self, active: bool) -> bool:
    if not active:
      self._alerted = False
      return False
    if self._alerted:
      return False
    self._alerted = True
    return True
