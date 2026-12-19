#!/usr/bin/env python3
"""Driving-feel preferences: pure, dependency-free logic.

Shared param names/semantics with the pre-AP implementation so a driver
moving between branches sees the same settings:

  NAPFollowDistance   INT 1..7, default 5   (following time gap)
  DrivingAccelProfile INT 0..2, default 1   (0 Gentle, 1 Standard, 2 Brisk)
  DrivingDecelProfile INT 0..2, default 1   (0 Smooth, 1 Standard, 2 Firm)
  DrivingLaneOffsetCm INT -60..60 step 10, default 0 (+ = right of centre)

Defaults reproduce current behaviour: follow step 5 is 1.45 s, exactly the
standard/relaxed T_FOLLOW in long_mpc.get_T_FOLLOW (step 4 is 1.25 s, the
aggressive value), accel/jerk factors are 1.0, and lane offset 0 produces
exactly zero lateral correction (see lateral_offset.py, integrated with
centering_at_zero=False).

AP1 honesty note: on this branch stock Tesla TACC normally controls speed
and openpilot only steers. The longitudinal prefs below are therefore only
applied by the planner when openpilot longitudinal control is active
(CP.openpilotLongitudinalControl, the experimental Autospeed mode); they do
nothing to stock TACC, which keeps its own settings. The lane offset applies
whenever openpilot steers.

Safety bounds, by construction:
  * Accel factor scales the positive accel clip bound but is capped at the
    existing ceiling, so Brisk can never command more accel than today; its
    feel comes from the lower jerk cost. Gentle lowers the cap to 0.65x.
  * The comfort decel cap only bounds the planner's *output target* in
    non-emergency braking. It never scales the MPC a_min parameter, the
    danger-zone cost, or the final PID accel limits in longcontrol, and
    emergency braking (see is_emergency_braking) always keeps full
    authority down to the existing ACCEL_MIN.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# Param names (registered in openpilot/common/params_keys.h, PERSISTENT INT).
PARAM_FOLLOW_DISTANCE = "NAPFollowDistance"
PARAM_ACCEL_PROFILE = "DrivingAccelProfile"
PARAM_DECEL_PROFILE = "DrivingDecelProfile"
PARAM_LANE_OFFSET_CM = "DrivingLaneOffsetCm"

FOLLOW_MIN, FOLLOW_MAX, FOLLOW_DEFAULT = 1, 7, 5
PROFILE_MIN, PROFILE_MAX, PROFILE_DEFAULT = 0, 2, 1
LANE_OFFSET_MIN_CM, LANE_OFFSET_MAX_CM, LANE_OFFSET_STEP_CM = -60, 60, 10

# Following time gap per step, seconds. Step 5 (default) = 1.45 s and step 4
# = 1.25 s match long_mpc.get_T_FOLLOW standard/aggressive exactly, so the
# default is current behaviour, not an approximation of it.
FOLLOW_SECONDS = {1: 0.7, 2: 0.9, 3: 1.1, 4: 1.25, 5: 1.45, 6: 1.7, 7: 1.9}

ACCEL_CAP_FACTORS = {0: 0.65, 1: 1.0, 2: 1.25}   # Gentle / Standard / Brisk
# Jerk-cost multipliers fed to LongitudinalMpc.set_weights: >1 penalises jerk
# and accel changes more (smoother), <1 lets accel build/release faster.
ACCEL_JERK_COST_FACTORS = {0: 1.6, 1: 1.0, 2: 0.6}
DECEL_JERK_COST_FACTORS = {0: 1.6, 1: 1.0, 2: 0.7}
# Comfort decel cap on the planner output target, m/s^2 (negative).
COMFORT_DECEL_CAPS = {0: -1.0, 1: -1.5, 2: -1.5}  # Smooth / Standard / Firm

# Mirrors long_mpc COMFORT_BRAKE / STOP_DISTANCE, duplicated here so this
# module stays dependency-free (long_mpc imports the acados solver). Keep in
# sync if those change.
_COMFORT_BRAKE = 2.5
_STOP_DISTANCE = 6.0


def _clamp_int(value, lo: int, hi: int, default: int) -> int:
  """Validate a raw param value: anything non-finite/non-numeric -> default,
  otherwise rounded and clamped into [lo, hi]."""
  try:
    v = float(value)
  except (TypeError, ValueError):
    return default
  if not math.isfinite(v):
    return default
  return max(lo, min(hi, int(round(v))))


def clamp_follow_distance(value) -> int:
  return _clamp_int(value, FOLLOW_MIN, FOLLOW_MAX, FOLLOW_DEFAULT)


def clamp_profile(value) -> int:
  return _clamp_int(value, PROFILE_MIN, PROFILE_MAX, PROFILE_DEFAULT)


def clamp_lane_offset_cm(value) -> int:
  v = _clamp_int(value, LANE_OFFSET_MIN_CM, LANE_OFFSET_MAX_CM, 0)
  return int(round(v / LANE_OFFSET_STEP_CM) * LANE_OFFSET_STEP_CM)


def follow_seconds(follow_distance) -> float:
  return FOLLOW_SECONDS[clamp_follow_distance(follow_distance)]


def accel_cap_factor(accel_profile) -> float:
  return ACCEL_CAP_FACTORS[clamp_profile(accel_profile)]


def accel_cap(accel_profile, existing_ceiling: float) -> float:
  """Positive accel clip bound: scaled by profile, never above the existing
  ceiling (so Brisk's 1.25x is capped back to today's maximum)."""
  return min(existing_ceiling, existing_ceiling * accel_cap_factor(accel_profile))


def jerk_cost_factor(accel_profile, decel_profile) -> float:
  """Combined jerk-cost multiplier for MPC weights. Geometric mean of the
  accel/decel factors so one profile alone moves it partway and both
  together move it fully; Standard/Standard is exactly 1.0."""
  a = ACCEL_JERK_COST_FACTORS[clamp_profile(accel_profile)]
  d = DECEL_JERK_COST_FACTORS[clamp_profile(decel_profile)]
  return math.sqrt(a * d)


def comfort_decel_cap(decel_profile) -> float:
  return COMFORT_DECEL_CAPS[clamp_profile(decel_profile)]


def safe_follow_gap(v_ego: float, v_lead: float, t_follow: float) -> float:
  """Desired bumper gap to a lead, same formula as long_mpc:
  get_safe_obstacle_distance(v_ego, t_follow) - stopped-equivalence(v_lead).
  At equal speeds this is t_follow * v + STOP_DISTANCE."""
  return (v_ego ** 2) / (2 * _COMFORT_BRAKE) + t_follow * v_ego + _STOP_DISTANCE \
    - (max(v_lead, 0.0) ** 2) / (2 * _COMFORT_BRAKE)


def is_emergency_braking(v_ego: float, lead_present: bool, d_rel: float,
                         v_lead: float, t_follow: float,
                         fcw: bool = False, force_decel: bool = False) -> bool:
  """Whether comfort limits must not apply and full braking authority is kept.

  Emergency if any of:
    * FCW is active (MPC crash counter), or
    * forceDecel (unresponsive driver / soft disable) -- that path must
      never be softened by a comfort preference, or
    * a lead is present and the actual gap is at or inside the desired
      safe follow gap for the chosen following distance. Inside the desired
      gap the MPC is already asking for at least comfort braking to restore
      it, and if the lead brakes harder the required decel grows quickly;
      capping the output there could delay exactly the braking that matters.
      Outside the desired gap, braking harder than the comfort cap is by
      definition not needed to maintain the gap, so capping it only removes
      harshness (e.g. e2e/curve braking), never needed authority.
  Non-finite inputs fail toward emergency (full authority), never toward
  capping.
  """
  if fcw or force_decel:
    return True
  if not lead_present:
    return False
  if not all(math.isfinite(x) for x in (v_ego, d_rel, v_lead, t_follow)):
    return True
  return d_rel <= safe_follow_gap(v_ego, v_lead, t_follow)


def apply_longitudinal_caps(a_target: float, accel_profile, decel_profile,
                            existing_accel_max: float, existing_accel_min: float,
                            emergency: bool) -> float:
  """Clip a planner accel target by the prefs.

  Upper bound: accel_cap() (<= existing ceiling). Lower bound: the comfort
  decel cap when not emergency, else the existing ACCEL_MIN untouched.
  With Standard/Standard and emergency=True this is exactly the historical
  clip to [ACCEL_MIN, ACCEL_MAX]."""
  hi = accel_cap(accel_profile, existing_accel_max)
  lo = existing_accel_min if emergency else max(existing_accel_min, comfort_decel_cap(decel_profile))
  return max(lo, min(hi, a_target))


@dataclass(frozen=True)
class DrivingPrefs:
  follow_distance: int = FOLLOW_DEFAULT
  accel_profile: int = PROFILE_DEFAULT
  decel_profile: int = PROFILE_DEFAULT
  lane_offset_cm: int = 0

  @classmethod
  def from_raw(cls, follow_distance=None, accel_profile=None,
               decel_profile=None, lane_offset_cm=None) -> "DrivingPrefs":
    return cls(
      follow_distance=clamp_follow_distance(FOLLOW_DEFAULT if follow_distance is None else follow_distance),
      accel_profile=clamp_profile(PROFILE_DEFAULT if accel_profile is None else accel_profile),
      decel_profile=clamp_profile(PROFILE_DEFAULT if decel_profile is None else decel_profile),
      lane_offset_cm=clamp_lane_offset_cm(0 if lane_offset_cm is None else lane_offset_cm),
    )

  @property
  def t_follow(self) -> float:
    return follow_seconds(self.follow_distance)

  @property
  def jerk_cost_factor(self) -> float:
    return jerk_cost_factor(self.accel_profile, self.decel_profile)


def read_driving_prefs(params) -> DrivingPrefs:
  """Read + validate all four params. `params` is duck-typed (Params.get
  with return_default) so this stays testable without the params library.
  Any read failure falls back to defaults rather than raising into a
  control loop."""
  try:
    return DrivingPrefs.from_raw(
      follow_distance=params.get(PARAM_FOLLOW_DISTANCE, return_default=True),
      accel_profile=params.get(PARAM_ACCEL_PROFILE, return_default=True),
      decel_profile=params.get(PARAM_DECEL_PROFILE, return_default=True),
      lane_offset_cm=params.get(PARAM_LANE_OFFSET_CM, return_default=True),
    )
  except Exception:
    return DrivingPrefs()
