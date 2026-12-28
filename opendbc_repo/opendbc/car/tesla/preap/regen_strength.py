"""How strong is regen right now?

A cold or nearly full battery takes little back, a warm one two to four times as much,
and that changes in the course of a drive. No message of this car is known to say so. But
every time the driver's foot is off both pedals and cruise is off, nothing but regen, drag
and the hill slows the car, and the slowdown says it: with openpilot on or off, many times
in any town drive.

It is kept by speed, next to a curve that says what to expect. One number for all speeds
was wrong as soon as the speed was another: the end of one stop, at 8 mph, decided how
strong regen was expected to be at the start of the next, at 45. A new start of the
comma begins with a careful guess, because the battery may have cooled down.
"""
import math

from opendbc.car.carlog import carlog

DT = 0.01
G = 9.81

# Slowing with the foot off, m/s^2: about 50 kW in 2200 kg (a figure from the project's lead
# engineer, not measured), a torque limit, and a fade at low speed (assumed).
W_PER_KG = 50e3 / 2200
CURVE_BP = (0.0, 2.0, 5.0, 9.0)
CURVE = (0.0, 0.2, 0.7, 1.5)

SPEEDS = (4.0, 7.0, 10.0, 14.0, 19.0, 25.0, 31.0)  # m/s, 9 to 70 mph
UNKNOWN = 0.7              # share of the curve until measured: careful means slowing early
UNKNOWN_MOST = 1.0         # at a speed not measured yet, with others measured
WEAKEST, STRONGEST = 0.1, 1.3
STRONGEST_SLOW = 1.0       # below 9 m/s: the end of a stop is never better than assumed
AFTER = 80                 # frames without cruise and pedals: regen needs a moment to build up
BUILDS_S = 0.5             # while the slowing still grows by more than BUILDS (m/s^2) in this time there is more to come,
BUILDS = 0.04              # so it can only say that regen is stronger than thought. Or the alarm sounds for a moment
MIN_SPEED = 3.0            # m/s, below this the curve says too little
WEAKER_S = 0.4             # believed soon
STRONGER_S = 0.8           # and this later: too strong a number means slowing too late
MEASURED_FRAMES = 40       # of a speed before it counts as measured
PITCH_FILTER_S = 1.0
PITCH_MOST = 0.08          # rad, 8 percent
UPHILL_COUNTS = 0.5        # the hill may end before the stop
TABLE_STEP = 0.25          # m/s, the look-ahead asks for thousands of values a second
TABLE_PITCH = 0.002        # rad
REPORT_AFTER = 200         # frames of one slowdown worth a line in the log


def drag(v):
  return 0.06 + 0.00025 * v * v


def expected(v):
  """Regen of a warm car, without drag. Positive, as everything here."""
  peak = CURVE[-1]
  for x0, x1, y0, y1 in zip(CURVE_BP, CURVE_BP[1:], CURVE, CURVE[1:], strict=False):
    if v < x1:
      peak = y0 + (y1 - y0) * (v - x0) / (x1 - x0)
      break
  return min(peak, W_PER_KG / max(v, 1.0))


def _between(v):
  """(index, weight of the next one) of the two SPEEDS around v."""
  if v <= SPEEDS[0]:
    return 0, 0.0
  for i, (a, b) in enumerate(zip(SPEEDS, SPEEDS[1:], strict=False)):
    if v < b:
      return i, (v - a) / (b - a)
  return len(SPEEDS) - 2, 1.0


class RegenStrength:
  def __init__(self):
    self.shares = [UNKNOWN] * len(SPEEDS)
    self.frames = [0.0] * len(SPEEDS)
    self.used = tuple(self.shares)  # with a guess where nothing was measured
    self.pitch = 0.0
    self.table, self.table_for = [], None
    self.off_frames = 0
    self.a_late = 0.0

  @property
  def measured(self):
    """At driving speed: enough to know when to start slowing."""
    return any(n >= MEASURED_FRAMES for n in self.frames[2:])

  def share(self, v):
    i, w = _between(v)
    return self.used[i] + w * (self.used[i + 1] - self.used[i])

  def hill(self):
    """What the road adds to the slowing. Downhill counts whole."""
    a = G * math.sin(self.pitch)
    return a * UPHILL_COUNTS if a > 0 else a

  def accel(self, v):
    """Slowing to expect at this speed with the foot off, positive."""
    if self.table_for is None or self.table_for[0] is not self.used or abs(self.table_for[1] - self.pitch) > TABLE_PITCH:
      self.table_for, hill = (self.used, self.pitch), self.hill()
      self.table = [max(0.0, self.share(x) * expected(x) + drag(x) + hill) for x in (i * TABLE_STEP for i in range(round(50 / TABLE_STEP)))]
    return self.table[min(len(self.table) - 1, max(0, round(v / TABLE_STEP)))]

  def _guess(self, i):
    """Of a speed not measured yet: what the nearest ones say, the weaker one."""
    known = [j for j, n in enumerate(self.frames) if n >= MEASURED_FRAMES]
    near = [self.shares[j] for j in (max((j for j in known if j < i), default=None), min((j for j in known if j > i), default=None))
            if j is not None]
    return min(near + [UNKNOWN_MOST]) if near else UNKNOWN

  def _learn(self, v, share, builds):
    i, w = _between(v)
    for j, weight in ((i, 1.0 - w), (i + 1, w)):
      if builds and share < self.used[j]:
        continue
      new = min(STRONGEST_SLOW if SPEEDS[j] < CURVE_BP[-1] else STRONGEST, max(WEAKEST, share))
      old = self.shares[j]
      self.shares[j] += (new - old) * weight * DT / ((WEAKER_S if new < old else STRONGER_S) + DT)
      self.frames[j] += weight
    self.used = tuple(s if n >= MEASURED_FRAMES else self._guess(j) for j, (s, n) in enumerate(zip(self.shares, self.frames, strict=True)))

  def update(self, v, a_ego, coasting, pitch=None):
    """coasting: foot off both pedals, cruise off, in Drive. pitch: of the road, up is positive, None if not known."""
    if pitch is not None and math.isfinite(pitch):
      pitch = min(PITCH_MOST, max(-PITCH_MOST, pitch))
      self.pitch += (pitch - self.pitch) * DT / (PITCH_FILTER_S + DT)
    if not coasting or a_ego is None or not math.isfinite(a_ego) or not math.isfinite(v):
      if self.off_frames > AFTER + REPORT_AFTER:
        carlog.warning("regen strength: %s percent of 50 kW at %s m/s, road %.1f percent", " ".join(f"{s * 100:.0f}" for s in self.used),
                       " ".join(f"{s:.0f}" for s in SPEEDS), math.tan(self.pitch) * 100)
      self.off_frames = 0
      return
    self.a_late = self.a_late + (a_ego - self.a_late) * DT / (BUILDS_S + DT) if self.off_frames else a_ego
    self.off_frames += 1
    if self.off_frames > AFTER and v > MIN_SPEED:
      self._learn(float(v), float((-a_ego - drag(v) - G * math.sin(self.pitch)) / expected(v)),
                  self.a_late - a_ego > BUILDS)
