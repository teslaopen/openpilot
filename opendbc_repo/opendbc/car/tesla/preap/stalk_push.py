"""What the driver's cruise lever means, from idle to idle (the NAPStalkPush setting).

The lever is wired to the car: a full push always makes the car's own set speed jump to
the next multiple of 5, and nobody can stop that. Here it counts as something else, and
push_follow.py takes the jump back once the lever is idle again.

- Small click: 1 unit, and 1 more for each 0.3 s that it is held longer than 0.5 s.
- Full push, ONE: 1 unit, however long it is held.
- The experimental choices (nap_params.py, docs-nap/engagement.md) give it a job of its own, see
  _job(). A short full push is 1 unit too where that does not say otherwise.

The maximum is what following may never go above. After a held push down it is the
speed held, and `return_max` remembers the driver's own, so that nothing here or in the
planner can climb back by itself. The panda counts the same way from the same frames
(preap_push_frame in tesla_preap.h) and is a unit or two more generous at most.
"""
import math
from dataclasses import dataclass

from opendbc.car.tesla.preap import nap_params

UP, DOWN = (16, 4), (32, 8)
FULL = (4, 8)
# The stalk reports every 100 ms. Whatever starts after a while starts between two reports, so that a few ms
# can't decide, and the panda comes to the same answer: here with the seventh and the fifth report
HELD_MS = 650
REPEAT_FIRST_MS = 450
REPEAT_MS = 300
GAP_MS = 250            # no real frame for this long: that hold is over
MAX_CLICKS = 20
MAX_UNITS = 200.0
JUMP = 1.5              # more than one click at once
MIN_SET = {"MPH": 18.0, "KPH": 29.0}  # stock cruise holds no less
SETTLE_MS = 5000        # how long after a held push down cruise's own set speed may still lower what is held
ABOVE_MS = 1500         # a push up held this long with the car set above the maximum: say so
SHOW_MS = 2000
# by speed: from here on a push does not have to be held
FAST_SPEED = {"MPH": 35.0, "KPH": 56.0}
# calm traffic: the most it drives
CALM_MAX = {"MPH": 35.0, "KPH": 56.0}
# ramp: ms between two units, for the first few, then faster, up to this many
RAMP_MS, RAMP_SLOW_CLICKS, RAMP_FAST_MS, RAMP_CLICKS = 400, 5, 200, 40

# carState.preapStalkPush.shown
NOTHING, STEP_UP, STEP_DOWN, ABOVE_MAX = "none", "stepUp", "stepDown", "aboveMax"
SLOWING, HOLDING, TO_MAX = "slowing", "holding", "toMax"
# match traffic
MATCHED = "matched"
# calm traffic
CALM_ON, CALM_OFF = "calmOn", "calmOff"
# gap
GAP_CLOSER, GAP_FARTHER = "gapCloser", "gapFarther"
# ramp
RAMPING = "ramping"
# pass
PASSING, PASS_OVER = "passing", "passOver"

# What a full push is about. None: 1 unit
SLOW, GO = "slow", "go"


@dataclass
class Gesture:
  direction: int
  base: float               # maximum before it
  base_return: float | None
  set_from: float | None    # the cluster's set speed before it, None while cruise is off
  v: float                  # the car's speed when it began
  from_ms: int
  wait_ms: int = REPEAT_FIRST_MS
  count: int = 1            # clicks so far
  counted: float = 0.0      # units of it that `moved` has reported
  full: bool = False        # it reached the second detent
  full_ms: int = 0          # when
  left: bool = False        # and is not there any more
  jumped: bool = False      # the car's own 5 showed
  over: bool = False        # a frame was lost: it counts no more until the lever has been idle
  job: str | None = None    # what the full push started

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
    self.calm = False          # stays through a stop, until a push up or Park
    self.reset()

  def reset(self):
    self.gesture = None
    self.return_max = None     # the driver's own maximum while a lower one is held
    self.moved = 0.0           # units this frame, for the held speed limit
    self.frame_ms = -10**9
    self.frame_id = None
    self.lever_idle = True
    self.goal = None           # where the set speed belongs after the last gesture. inf: only not above the maximum
    self.goal_from = None      # the set speed before it
    self.goal_jump = False     # a full push: the car jumps by itself first
    self.settle_until_ms = -1
    self.cruise_was_off = False
    self.gap_step = 0          # this frame: 1 one step more distance, -1 one less

  def __eq__(self, other):
    return isinstance(other, StalkPush) and vars(self) == vars(other)

  @property
  def on(self):
    return self.choice != 0

  @property
  def slowing(self):
    """A full push down is being held: full regen."""
    g = self.gesture
    return g is not None and g.job == SLOW and not g.left and not g.over

  @property
  def held_up(self):
    """A full push up is being held, and it is an experimental choice."""
    g = self.gesture
    return g is not None and g.direction > 0 and g.full and not g.left and self.choice != nap_params.STALK_PUSH_ONE

  def ceiling(self, cap, units):
    """The most that counts now: the top speed setting, or less."""
    if self.calm:
      cap = min(cap or MAX_UNITS, CALM_MAX.get(units, CALM_MAX["MPH"]))
    return cap

  def update(self, *, lever, frame_id, own_echo, now_ms, maximum, set_units, prev_set, units, v_units=0.0, foot=False, cap=None):
    """One control frame. Returns the maximum in display units, None if the driver has none.

    lever: the newest stalk value on the bus, frame_id changes with every frame, own_echo: it is what we sent.
    set_units: the cluster's set speed, None while cruise is off. prev_set: the same, one control frame ago.
    foot: the driver's foot is on the accelerator. cap: the top speed setting.
    """
    self.moved = 0.0
    self.gap_step = 0
    if now_ms >= self.shown_until_ms:
      self.shown = NOTHING
    if maximum is None:
      self.reset()
      return None
    if frame_id != self.frame_id and not own_echo:
      self.frame_id = frame_id
      maximum = self._frame(lever, now_ms, maximum, prev_set, v_units, units, self.ceiling(cap, units))
    g = self.gesture
    if g is None:
      return self._after_hold(now_ms, maximum, set_units, v_units, units, foot)
    if now_ms - self.frame_ms > GAP_MS:
      g.over = True
    if self.slowing:
      self.cruise_was_off |= set_units is None
      self.show(SLOWING, now_ms)
      return min(maximum, float(round(v_units)))
    if g.direction < 0 and g.set_from is not None and set_units is not None:
      g.jumped |= prev_set is not None and prev_set - set_units >= JUMP  # a full push, of which no frame may have come yet
      if not g.full and not g.jumped:
        g.count = max(g.count, int(g.set_from - set_units))  # the car repeats a held click by itself, and faster
    if self.held_up and now_ms - g.full_ms >= ABOVE_MS and set_units is not None and set_units > max(maximum, self.return_max or 0.0) + 0.5:
      self.show(ABOVE_MAX, now_ms)
    return maximum

  def _after_hold(self, now_ms, maximum, set_units, v_units, units, foot):
    """The speed held after a held push down."""
    if foot and self.return_max is not None and self.choice in SLOW_AND_GO:
      # the driver's own foot took the car faster: that is held from here on
      self.settle_until_ms = -1
      maximum = max(maximum, min(self.return_max, float(int(v_units))))
      if maximum >= self.return_max:
        self.return_max = None
    elif foot:
      self.settle_until_ms = -1
    elif now_ms < self.settle_until_ms:
      if set_units is None:
        self.cruise_was_off = True
      elif self.cruise_was_off:
        # cruise comes on a little slower than the car was at the release: it stays there
        self.settle_until_ms = -1
        if set_units >= MIN_SET.get(units, MIN_SET["MPH"]):
          maximum = min(maximum, set_units)
    return maximum

  def _frame(self, lever, now_ms, maximum, prev_set, v_units, units, cap):
    """One frame of the driver's lever."""
    direction = 1 if lever in UP else -1 if lever in DOWN else 0
    lost = now_ms - self.frame_ms > GAP_MS
    self.frame_ms = now_ms
    self.lever_idle = lever == 0
    g = self.gesture
    if g is not None and g.direction != direction:
      self._end(g, now_ms, units)
      g = self.gesture = None
    if direction == 0:
      return maximum
    if g is None:
      self.goal = None
      self.settle_until_ms = -1
      if direction < 0 and cap:  # down from what counts now, or taps above the top speed setting do nothing
        maximum = min(maximum, cap)
      g = self.gesture = Gesture(direction, maximum, self.return_max, prev_set, v_units, now_ms)
    elif lost:
      g.over = True
    full = lever in FULL
    if full and not g.full:
      g.full, g.full_ms = True, now_ms
      self.show(STEP_UP if direction > 0 else STEP_DOWN, now_ms)
    g.left |= g.full and not full
    if full and g.job is None and not g.left and not g.over:
      g.job = self._job(g, now_ms - g.full_ms, units)
      if g.job is not None:
        self.moved, g.counted = -g.counted, 0.0  # the click that came first does not count
        return self._start(g, now_ms, units, cap)
    if g.job is not None:
      return maximum
    self._count(g, now_ms)
    clicks = g.clicks(units)
    self.moved, g.counted = clicks - g.counted, clicks
    new = max(0.0, g.base + clicks)
    if direction > 0:
      new = min(new, max(g.base, cap or MAX_UNITS), MAX_UNITS)
      if g.base_return is not None and new >= g.base_return:
        self.return_max = None
    return new

  def _count(self, g, now_ms):
    """How many units a click is by now, from how long it has been held."""
    if self.choice == nap_params.STALK_PUSH_RAMP and g.full:
      self._ramp(g, now_ms)
      return
    if not g.full and not g.over and now_ms - g.from_ms >= g.wait_ms and g.count < MAX_CLICKS:
      g.count += 1
      g.from_ms += g.wait_ms
      g.wait_ms = REPEAT_MS

  def _ramp(self, g, now_ms):
    if g.over or g.left:
      return
    if now_ms - g.from_ms >= g.wait_ms and g.count < RAMP_CLICKS:
      g.count += 1
      g.from_ms += g.wait_ms
      g.wait_ms = RAMP_MS if g.count < RAMP_SLOW_CLICKS else RAMP_FAST_MS
    self.show(RAMPING, now_ms)

  def _job(self, g, held_ms, units):
    """What the full push is about from now on, None while it is a click."""
    # slow and go
    if self.choice == nap_params.STALK_PUSH_HELD and held_ms >= HELD_MS:
      return SLOW if g.direction < 0 else GO
    # by speed
    if self.choice == nap_params.STALK_PUSH_FAST and g.v >= FAST_SPEED.get(units, FAST_SPEED["MPH"]):
      return SLOW if g.direction < 0 else GO
    # match traffic
    if self.choice == nap_params.STALK_PUSH_MATCH:
      return MATCHED if g.direction < 0 else GO
    # calm traffic
    if self.choice == nap_params.STALK_PUSH_CALM:
      return CALM_ON if g.direction < 0 else CALM_OFF
    # gap
    if self.choice == nap_params.STALK_PUSH_GAP:
      return GAP_FARTHER if g.direction < 0 else GAP_CLOSER
    # pass
    if self.choice == nap_params.STALK_PUSH_PASS and held_ms >= HELD_MS:
      return SLOW if g.direction < 0 else PASSING
    return None

  def _start(self, g, now_ms, units, cap):
    """The full push has a job now. Returns the maximum from here on."""
    own = max(g.base, g.base_return or 0.0)
    if g.job == GO:
      self.return_max = None
      self.moved += own  # further than it can go: a held speed limit ends at the maximum
      self.show(TO_MAX, now_ms)
      return own
    if g.job == SLOW:
      self.return_max = own if self.choice in SLOW_AND_GO else None
      self.cruise_was_off = False
      return g.base
    # the others
    self.show(g.job, now_ms)
    if g.job == MATCHED:
      new = min(g.base, max(float(round(g.v)), MIN_SET.get(units, MIN_SET["MPH"])))
      self.return_max = own if new < own else None
      return new
    # calm traffic
    if g.job == CALM_ON:
      self.calm = True
      self.return_max = own  # clicks change the lower one from here on
      return g.base
    if g.job == CALM_OFF:
      self.calm, self.return_max = False, None
      return own
    # gap
    if g.job in (GAP_CLOSER, GAP_FARTHER):
      self.gap_step = 1 if g.job == GAP_FARTHER else -1
    return g.base

  def _end(self, g, now_ms, units):
    if g.job == SLOW:
      self.settle_until_ms = now_ms + SETTLE_MS
      self.show(HOLDING, now_ms)
      return
    # pass
    if g.job == PASSING:
      self.show(PASS_OVER, now_ms)
    if g.set_from is not None:
      self.goal_id += 1
      self.goal_from, self.goal_jump = g.set_from, g.full
      if g.job is None:
        self.goal = g.set_from + g.clicks(units)
      else:
        self.goal = KEEPS_JUMP.get(g.job, g.set_from)

  def show(self, what, now_ms):
    self.shown, self.shown_until_ms = what, now_ms + SHOW_MS


# The car's own jump may stay: up where the maximum allows it, down because following goes on from there
KEEPS_JUMP = {
  GO: math.inf,
  # calm traffic
  CALM_ON: -math.inf,
  CALM_OFF: math.inf,
}
# The held speed goes up with the driver's foot, and a push up ends it
SLOW_AND_GO = (
  # slow and go
  nap_params.STALK_PUSH_HELD,
  # by speed
  nap_params.STALK_PUSH_FAST,
)
