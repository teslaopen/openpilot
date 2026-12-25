"""What the driving screens may say about the car, in words. No drawing.

Rules by the owner's interface agent: a message that never came or stopped coming is an
unknown, never a zero, "none" or the last value.
"""
import math


CAR_MAX_AGE_S = 1.0    # carState, carControl: 100 a second
UNKNOWN = "—"


def fresh(now: float, received: float, budget: float) -> bool:
  return received > 0 and 0 <= now - received <= budget


def speed_text(known: bool, speed: float) -> str:
  return str(round(speed)) if known and math.isfinite(speed) else UNKNOWN
