"""What the rails of the 3X's side view may say (NAPNewLook). No drawing.

Rules by the owner's interface agent: a message that never came or stopped coming is an
unknown, never a zero, "none" or the last value.
"""
import math

from openpilot.common.constants import CV

CAR_MAX_AGE_S = 1.0    # carState, carControl: 100 a second
RADAR_MAX_AGE_S = 0.5  # 20 a second
GAP_MIN_SPEED = 2.0    # m/s, below this a gap in seconds says nothing
UNKNOWN = "—"
FEET = 3.28084

ON, OFF, PAUSED, WAITS = "ON", "OFF", "PAUSED", "WAITS"
CRUISE_WAITS = ("waiting", "ready", "slowingStop", "slowingLead")  # carState.preapCruiseReturn


def fresh(now: float, received: float, budget: float) -> bool:
  return received > 0 and 0 <= now - received <= budget


def speed_text(known: bool, speed: float) -> str:
  return str(round(speed)) if known and math.isfinite(speed) else UNKNOWN


def steering_state(known: bool, lat_active: bool, signal_paused: bool) -> str:
  return UNKNOWN if not known else ON if lat_active else PAUSED if signal_paused else OFF


def following_state(known: bool, long_active: bool, override: bool, car_state) -> str:
  """OFF with steering alone: longActive says no more than that openpilot is engaged. PAUSED while the driver's foot
  is on the accelerator, WAITS while the car's cruise is off for a stop and comes back by itself."""
  if not known:
    return UNKNOWN
  if not (car_state.pedalLongActive or car_state.preapDriverMaxSpeed > 0):
    return OFF
  if override:
    return PAUSED
  if not long_active or car_state.teslaCCNotArmed:
    return OFF
  if car_state.preapCruiseDropped or str(car_state.preapCruiseReturn) in CRUISE_WAITS:
    return WAITS
  return ON if car_state.pedalLongActive or car_state.preapStockCruiseOn else OFF  # a double pull at 10 mph sets no cruise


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
    gap = f"{distance:.0f} m" if metric else f"{distance * FEET:.0f} ft"
  speed = max(0.0, lead_speed) * (CV.MS_TO_KPH if metric else CV.MS_TO_MPH)
  return gap, f"{speed:.0f} {'km/h' if metric else 'mph'}"
