"""What the driving screens may say about the car, in words. No drawing.

Rules by the owner's interface agent: a message that never came or stopped coming is an
unknown, never a zero, "none" or the last value.
"""
import math

from openpilot.common.constants import CV

CAR_MAX_AGE_S = 1.0    # carState, carControl: 100 a second
RADAR_MAX_AGE_S = 0.5  # 20 a second
GAP_MIN_SPEED = 2.0    # m/s, below this a gap in seconds says nothing
UNKNOWN = "—"
ON, OFF, PAUSED = "ON", "OFF", "PAUSED"


def fresh(now: float, received: float, budget: float) -> bool:
  return received > 0 and 0 <= now - received <= budget


def speed_text(known: bool, speed: float) -> str:
  return str(round(speed)) if known and math.isfinite(speed) else UNKNOWN


def steering_state(known: bool, lat_active: bool) -> str:
  return UNKNOWN if not known else ON if lat_active else OFF


def cruise_state(known: bool, openpilot_speed: bool, car_control, car_state) -> str:
  """The truck's own cruise, or openpilot's speed control where that is on. PAUSED while the driver's foot is on the accelerator."""
  if not known:
    return UNKNOWN
  if openpilot_speed:
    return PAUSED if car_control.cruiseControl.override else ON if car_control.longActive else OFF
  if not car_state.cruiseState.enabled:
    return OFF
  return PAUSED if car_state.gasPressed else ON


def car_ahead(known: bool, present: bool, distance: float, lead_speed: float, v_ego: float, metric: bool) -> tuple[str, str]:
  """The gap and the other car's speed. ("none", "") only when a fresh message says so."""
  if not known or (present and not (math.isfinite(distance) and math.isfinite(lead_speed) and math.isfinite(v_ego))):
    return UNKNOWN, ""
  if not present:
    return "none", ""
  distance = max(0.0, distance)
  if v_ego >= GAP_MIN_SPEED:
    gap = f"{min(distance / v_ego, 99.0):.1f} s"
  else:
    gap = f"{distance:.0f} m" if metric else f"{distance * CV.METER_TO_FOOT:.0f} ft"
  speed = max(0.0, lead_speed) * (CV.MS_TO_KPH if metric else CV.MS_TO_MPH)
  return gap, f"{speed:.0f} {'km/h' if metric else 'mph'}"
