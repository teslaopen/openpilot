"""How stock cruise answers the stalk, and how gently following uses it.

One place for these numbers, so that a measured road test or the driver can fill them
in: the NAPCruiseTune setting holds a JSON object with the values that differ from the
defaults. The car controller reads it twice a second and eases over to a change (ease),
so the comma 3X can adjust it while driving (selfdrive/ui/lib/live_tune.py).

No value here can touch the brake warning, the hard slowdown that switches cruise off,
the driver's maximum or the panda's limits: none of those read it.

Speeds are in mph here, also on a car that shows km/h.
"""
import json
import math
from dataclasses import dataclass, fields, replace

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
  "up_strength": (0.7, 1.5),
  "up_soon": (0.4, 2.5),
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
  up_strength: float = 1.0  # share of the usual strongest speeding up
  up_soon: float = 1.0      # how soon speeding up starts: more waits less for a small request to last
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


# What the speed tests of 2026-12-24 on a comma 3X add up to (docs-nap/speed-tests.md). Not
# the default: the driver picks it. The fit said 0.17 +-0.03, but the response times of the
# same runs fit anything from 0.17 to 0.7, so this is halfway to the default. The other
# measured values were too uncertain, or equal to the default within their spread.
FROM_TEST_DRIVES = {"gain_down": 0.22}

# A change is eased in at this share of the default per second: one step of the comma 3X's
# buttons takes 1 to 2 s, and all the way from one end to the other about 6 s.
EASE_PER_S = 0.2


def ease(now, wanted, seconds):
  """`now` moved towards `wanted` for this long. five_down is no amount and stays."""
  values = {}
  for f in fields(CruiseTune):
    if f.name == "five_down":
      continue
    a, b, most = getattr(now, f.name), getattr(wanted, f.name), EASE_PER_S * f.default * seconds
    if a != b:
      values[f.name] = b if abs(b - a) <= most else a + math.copysign(most, b - a)
  return replace(now, **values)


def calm(tune):
  """For calm traffic: speeds up no more eagerly than this. Slowing stays as it is."""
  return replace(tune, jerk_up=min(tune.jerk_up, 0.20), up_strength=min(tune.up_strength, 0.8), up_soon=min(tune.up_soon, 0.7))
