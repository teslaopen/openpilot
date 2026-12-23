"""How stock cruise answers the stalk, and how gently following uses it.

One place for these numbers, so that a measured road test can fill them in: the
NAPCruiseTune setting holds a JSON object with the values that differ from the
defaults. It is read once when the car controller starts, never while driving.

Speeds are in mph here, also on a car that shows km/h.
"""
import json
import math
from dataclasses import dataclass, fields

# name -> (lowest, highest) value the setting may give
TUNE_LIMITS = {
  "gain_up": (0.10, 0.80),
  "gain_down": (0.10, 0.80),
  "delay_s": (0.0, 1.5),
  "lag_s": (0.1, 3.0),
  "max_up": (0.3, 1.5),
  "max_down": (0.3, 1.5),
  "jerk_up": (0.1, 1.0),
  "jerk_down": (0.1, 1.5),
  "five_down": (0, 1),
}


@dataclass(frozen=True)
class CruiseTune:
  # Measured. The defaults come from the cluster in a highway video (2026-12-23) and
  # are rough: speed changed at 0.65 m/s^2 with the set speed 2 to 3 mph away.
  gain_up: float = 0.30     # m/s^2 per mph that the set speed is above the car's speed
  gain_down: float = 0.30   # the same for slowing
  delay_s: float = 0.30     # from sending a tap until the acceleration starts to change
  lag_s: float = 0.70       # then the time to reach 63% of the new acceleration
  max_up: float = 0.65      # m/s^2, most that cruise accelerates
  max_down: float = 0.65    # m/s^2, most that cruise slows
  # Taste
  jerk_up: float = 0.30     # m/s^3, how fast acceleration may build up or fade
  jerk_down: float = 0.40   # the same for slowing; a real slowdown ignores it
  five_down: int = 0        # 1: use the 5 mph down detent for larger slowdowns

  @classmethod
  def from_json(cls, text):
    """Defaults, changed by what the setting holds. Anything unusable is ignored."""
    try:
      data = json.loads(text) if isinstance(text, (str, bytes)) else text
    except ValueError:
      data = None
    if not isinstance(data, dict):
      return cls()
    values = {}
    for f in fields(cls):
      x = data.get(f.name)
      if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        continue
      lo, hi = TUNE_LIMITS[f.name]
      values[f.name] = type(f.default)(min(hi, max(lo, x)))
    return cls(**values)
