"""What the driver's cruise lever means, from idle to idle (the NAPStalkPush setting).

The lever is wired to the car: a full push always makes the car's own set speed jump to
the next multiple of 5, and nobody can stop that. Here it counts as something else, and
push_follow.py takes the jump back once the lever is idle again.

- Small click: 1 unit, and 1 more for each 0.3 s that it is held longer than 0.5 s.
- Full push, ONE: 1 unit, however long it is held.

The maximum is what following may never go above. The panda counts the same way from the
same frames (preap_push_frame in tesla_preap.h) and is at most one unit more generous.
"""
from dataclasses import dataclass

UP, DOWN = (16, 4), (32, 8)
FULL = (4, 8)
REPEAT_FIRST_MS = 500
REPEAT_MS = 300
GAP_MS = 250            # no real frame for this long: that hold is over
MAX_CLICKS = 20
MAX_UNITS = 200.0
MIN_SET = {"MPH": 18.0, "KPH": 29.0}  # stock cruise holds no less
SHOW_MS = 2000

# carState.preapStalkPush.shown
NOTHING, STEP_UP, STEP_DOWN = "none", "stepUp", "stepDown"


@dataclass
class Gesture:
  direction: int
  base: float               # maximum before it
  set_from: float | None    # the cluster's set speed before it, None while cruise is off
  from_ms: int
  wait_ms: int = REPEAT_FIRST_MS
  count: int = 1            # clicks so far
  counted: float = 0.0      # units of it that `moved` has reported
  full: bool = False        # it reached the second detent
  over: bool = False        # a frame was lost: it counts no more until the lever has been idle

  def clicks(self, units):
    """Up positive. A held click down ends where cruise does."""
    if self.direction > 0:
      return float(self.count)
    return -max(1.0, min(float(self.count), self.base - MIN_SET.get(units, MIN_SET["MPH"])))


class StalkPush:
  def __init__(self, choice=0):
    self.choice = choice       # 0 off: the maximum moves by 1 or 5 per push, as the car does (engagement.py)
    self.goal_id = 0
    self.shown, self.shown_until_ms = NOTHING, -1
    self.reset()

  def reset(self):
    self.gesture = None
    self.moved = 0.0           # units this frame, for the held speed limit
    self.frame_ms = -10**9
    self.frame_id = None
    self.lever_idle = True
    self.goal = None           # where the set speed belongs after the last gesture
    self.goal_from = None      # the set speed before it
    self.goal_jump = False     # a full push: the car jumps by itself first

  def __eq__(self, other):
    return isinstance(other, StalkPush) and vars(self) == vars(other)

  @property
  def on(self):
    return self.choice != 0

  def update(self, *, lever, frame_id, own_echo, now_ms, maximum, set_units, prev_set, units, cap=None):
    """One control frame. Returns the maximum in display units, None if the driver has none.

    lever: the newest stalk value on the bus, frame_id changes with every frame, own_echo: it is what we sent.
    set_units: the cluster's set speed, None while cruise is off. prev_set: the same, one control frame ago.
    cap: the top speed setting.
    """
    self.moved = 0.0
    if now_ms >= self.shown_until_ms:
      self.shown = NOTHING
    if maximum is None:
      self.reset()
      return None
    if frame_id != self.frame_id and not own_echo:
      self.frame_id = frame_id
      maximum = self._frame(lever, now_ms, maximum, prev_set, units, cap)
    g = self.gesture
    if g is not None and g.direction < 0 and not g.full and g.set_from is not None and set_units is not None:
      g.count = max(g.count, int(g.set_from - set_units))  # the car repeats a held click by itself, and faster
    return maximum

  def _frame(self, lever, now_ms, maximum, prev_set, units, cap):
    """One frame of the driver's lever."""
    direction = 1 if lever in UP else -1 if lever in DOWN else 0
    lost = now_ms - self.frame_ms > GAP_MS
    self.frame_ms = now_ms
    self.lever_idle = lever == 0
    g = self.gesture
    if g is not None and g.direction != direction:
      self._end(g, units)
      g = self.gesture = None
    if direction == 0:
      return maximum
    if g is None:
      self.goal = None
      if direction < 0 and cap:  # down from what counts now, or taps above the top speed setting do nothing
        maximum = min(maximum, cap)
      g = self.gesture = Gesture(direction, maximum, prev_set, now_ms)
    elif lost:
      g.over = True
    if lever in FULL and not g.full:
      g.full = True
      self.show(STEP_UP if direction > 0 else STEP_DOWN, now_ms)
    if not g.full and not g.over and now_ms - g.from_ms >= g.wait_ms and g.count < MAX_CLICKS:
      g.count += 1
      g.from_ms += g.wait_ms
      g.wait_ms = REPEAT_MS
    clicks = g.clicks(units)
    self.moved, g.counted = clicks - g.counted, clicks
    new = max(0.0, g.base + clicks)
    if direction > 0:
      new = min(new, max(g.base, cap or MAX_UNITS), MAX_UNITS)
    return new

  def _end(self, g, units):
    if g.set_from is not None:
      self.goal_id += 1
      self.goal_from, self.goal_jump = g.set_from, g.full
      self.goal = g.set_from + g.clicks(units)

  def show(self, what, now_ms):
    self.shown, self.shown_until_ms = what, now_ms + SHOW_MS
