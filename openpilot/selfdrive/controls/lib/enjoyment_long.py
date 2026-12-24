"""Driving-enjoyment longitudinal helpers: curve speed, speed-limit
assist, conditional experimental. Pure functions, shared/car-agnostic
so they port to the Autopilot branch; the planner wires them in.

Hard rules baked in here:
- Everything off by default at the parameter level; these helpers
  return None (no effect) unless explicitly enabled with sane data.
- Never above the driver's set maximum speed.
- Stale, absent or implausible speed-limit data = no effect, and the
  speed-limit cap can only slow the car, never accelerate it.
- Curve cap is never positive.
- Stop-sign/light conditional-experimental trigger only counts with
  real brake authority (pedal box / iBooster). A vacuum-booster car
  gets no stopping promise.
"""

MPH_TO_MS = 0.44704
CURVE_STRENGTH_SCALES = (0.5, 1.0, 1.5)  # gentle, standard, firm
CURVE_CAP_FLOOR = -1.0  # m/s^2, strongest curve slowdown request
SPEED_LIMIT_MAX_AGE_S = 10.0
SPEED_LIMIT_MAX_MS = 70.0  # ~157 mph; above this the data is bogus


def clamp_curve_strength(value) -> int:
  try:
    return max(0, min(2, int(value)))
  except (TypeError, ValueError):
    return 1


def clamp_speed_limit_offset_mph(value) -> int:
  try:
    return max(-10, min(15, int(value)))
  except (TypeError, ValueError):
    return 0


def curve_accel_cap(curve_offset, strength=1, enabled=False):
  """Acceleration cap (m/s^2, <= 0) for a sharp curve ahead, or None.

  curve_offset comes from CurveSpeed: 0 normally, down to -0.5 when
  the model sees lateral acceleration over its threshold in the next
  few seconds. Strength scales how firmly we ask to slow.
  """
  if not enabled or curve_offset is None or curve_offset >= -0.01:
    return None
  cap = float(curve_offset) * CURVE_STRENGTH_SCALES[clamp_curve_strength(strength)]
  return max(CURVE_CAP_FLOOR, min(0.0, cap))


def speed_limit_cap_ms(limit_ms, offset_mph=0, driver_max_ms=None,
                       valid=True, age_s=0.0, enabled=False):
  """Speed cap (m/s) from a navigation speed limit, or None.

  Capped by the driver's set maximum, always. Absent/stale/bogus
  limit, or no driver maximum to cap against, means no effect.
  """
  if not enabled or not valid:
    return None
  if limit_ms is None or driver_max_ms is None:
    return None
  if age_s is None or age_s < 0 or age_s > SPEED_LIMIT_MAX_AGE_S:
    return None
  if not (0 < float(limit_ms) <= SPEED_LIMIT_MAX_MS):
    return None
  if not (0 < float(driver_max_ms) <= SPEED_LIMIT_MAX_MS + 15 * MPH_TO_MS):
    return None
  cap = float(limit_ms) + clamp_speed_limit_offset_mph(offset_mph) * MPH_TO_MS
  return max(0.0, min(float(driver_max_ms), cap))


def speed_limit_accel(v_ego_ms, cap_ms):
  """Gentle slowdown request when over the cap; None otherwise.

  Never positive: speed-limit assist cannot accelerate the car, it
  can only ask to slow toward the cap. Normal cruise/following
  handles speeding up, bounded by the driver's set maximum.
  """
  if cap_ms is None or v_ego_ms is None or v_ego_ms <= cap_ms:
    return None
  return max(-0.8, min(0.0, (float(cap_ms) - float(v_ego_ms)) * 0.3))


def conditional_experimental_active(enabled=False, trigger_curve=False, trigger_lead=False,
                                    trigger_stop=False, curve_offset=0.0, lead_present=False,
                                    stop_ahead=False, brake_authority=False):
  """Experimental model speed behaviour only while a chosen trigger holds.

  Chill (normal planner) otherwise. The stop trigger is ignored
  without real brake authority, so a vacuum-booster car is never
  promised a stop it cannot make.
  """
  if not enabled:
    return False
  if trigger_curve and curve_offset is not None and curve_offset < -0.05:
    return True
  if trigger_lead and lead_present:
    return True
  if trigger_stop and stop_ahead and brake_authority:
    return True
  return False


def bound_experimental_accel(accel, v_ego_ms, driver_max_ms):
  """Never let the experimental candidate push past the set maximum."""
  if driver_max_ms is not None and v_ego_ms is not None and v_ego_ms >= driver_max_ms - 0.5:
    return min(float(accel), 0.0)
  return float(accel)
