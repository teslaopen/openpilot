"""Open road speed tests for pre-AP stalk following (Settings > Developer > Speed tests).

Stock cruise only takes whole steps of its set speed. How smooth a speed change
feels depends on when those steps come, so this measures how the car answers
them: it sends a fixed series of steps while the log records the exact speed.
speed_test_fit.py turns the log into the values cruise_tune.py uses.

This module only decides. The car controller and the panda keep their own rules
for every step (spacing, driver's maximum, gear, cruise on).

How a test runs:
- The page arms it. Nothing happens yet. This can be done while parked.
- Once the car holds a steady speed with nothing ahead, a chime says ready.
- The driver starts it by tapping the stalk up once. No screen needed.
- Set speed goes down by at most 10 mph and back up to where it was.
- The driver ends it with anything: brake, accelerator, stalk, firm steering,
  turn signal. That also disarms it: nothing starts again until the page is
  used again.
- A car ahead, or following wanting to slow for anything, ends it as well and
  following takes over in the same frame. The test stays armed for a new try.

It never raises the set speed above the driver's maximum, and Brake Now and the
hard slowdown in stalk_acc.py keep running during a test.
"""
import math
from dataclasses import dataclass

DT = 0.01  # 100 Hz

UP_1 = 16
DOWN_1 = 32
DOWN_5 = 8

# States and reasons: same names as CarState.PreapSpeedTest in car.capnp
OFF, WAITING, READY, STARTING, RUNNING, DONE, ENDED = "off", "waiting", "ready", "starting", "running", "done", "ended"

# The driver did it: disarm
DRIVER_REASONS = ("brake", "gas", "stalk", "steering", "turnSignal", "notEngaged", "stopped")

MPH = {"MPH": 1.0, "KPH": 1.609344}
MIN_BASE_MPH = 40.0      # start a test at this speed or faster
MAX_BASE_MPH = 75.0
MIN_SET_MPH = 30.0       # never step below this
MAX_DROP = 10            # nor further than this below the start, in cluster units
STEADY_ERROR_MPH = 0.8   # speed this close to the set speed
STEADY_ACCEL = 0.15      # m/s^2
READY_S = 2.0            # everything right for this long
NOT_READY_S = 0.5        # a shorter flicker does not take "ready" away
# After the driver's own press the maximum follows the cluster for 3 s
# (engagement.py, tesla_preap.h). A test step inside that would lower it.
START_MIN_S = 3.5
START_STEADY_S = 1.0
START_TIMEOUT_S = 20.0
ARMED_S = 20 * 60.0
SHOW_RESULT_S = 4.0
CONFIRM_S = 1.2          # a step must show in the set speed within this
MAX_RESENDS = 2
STEER_PRESS_S = 0.5
LEAD_S = 0.2
# Following asks for this much slowing: it needs the car back
SLOW_ACCEL = -0.3
SLOW_S = 0.1
# Below the driver's maximum with a clear road it asks for more speed. If it
# does not, something ahead matters.
HELD_ACCEL = -0.05
HELD_BELOW_MPH = 1.5
HELD_S = 0.5


@dataclass(frozen=True)
class Move:
  """`count` steps of `button`, then wait. Up without a count: back to the start speed."""
  button: int
  count: int = 0
  gap: float = 0.3         # seconds between steps
  near: float | None = None  # next step once the speed is this close to the set speed (mph), instead of gap
  hold: float = 8.0        # seconds after the last step
  cross: bool = False      # hold only until the speed is halfway to the new set speed


@dataclass(frozen=True)
class Test:
  __test__ = False  # not for pytest
  id: int
  name: str
  what: str
  seconds: int
  moves: tuple[Move, ...]

  @property
  def needs_five(self):
    return any(m.button == DOWN_5 for m in self.moves)


def _taps(gap):
  return Move(DOWN_1, 5, gap), Move(UP_1, 0, gap)


TESTS = (
  Test(1, "Single 1 mph steps", "1 down, 1 up, twice", 33, (Move(DOWN_1, 1), Move(UP_1), Move(DOWN_1, 1), Move(UP_1))),
  Test(2, "Fast taps", "5 taps down and up, 0.3 s apart", 19, _taps(0.3)),
  Test(3, "Medium taps", "5 taps down and up, 1 s apart", 24, _taps(1.0)),
  Test(4, "Slow taps", "5 taps down and up, 2 s apart", 32, _taps(2.0)),
  Test(5, "One 5 mph step", "5 down in one step, then back up", 22, (Move(DOWN_5, 1, hold=10.0), Move(UP_1, 0, 0.3, hold=10.0))),
  Test(6, "Two 5 mph steps", "second step timed from the car's speed", 25, (Move(DOWN_5, 2, near=2.5, hold=8.0), Move(UP_1, 0, 0.6))),
  Test(7, "Bang-bang", "3 down, 3 up, switched by the car's speed", 19,
       (Move(DOWN_1, 3, 0.2, cross=True), Move(UP_1, 0, 0.2, cross=True)) * 5),
)
BY_ID = {t.id: t for t in TESTS}

# Shown on the page and in the alerts
REASON_TEXT = {
  "none": "",
  "brake": "You braked",
  "gas": "You pressed the accelerator",
  "stalk": "You used the stalk",
  "steering": "You steered",
  "turnSignal": "Turn signal",
  "notEngaged": "Pull the stalk twice to engage",
  "stopped": "Stopped",
  "cruiseOff": "Cruise is off",
  "carAhead": "Car ahead",
  "slowing": "Following needed to slow down",
  "notSteady": "Waiting for a steady speed",
  "tooSlow": "Set 40 to 75 mph",
  "tooFast": "Set 40 to 75 mph",
  "noResponse": "Cruise did not take a step",
  "noSpeed": "No speed reading",
  "timeout": "Not started within 20 minutes",
}


def available_tests(five_down: bool):
  return tuple(t for t in TESTS if five_down or not t.needs_five)


def parse_request(text):
  """'start:3:12345' -> ('start', 3). The last part only makes each press different."""
  if isinstance(text, bytes):
    text = text.decode("utf-8", "replace")
  parts = (text or "").split(":")
  if parts[0] == "stop":
    return "stop", 0
  if parts[0] in ("start", "all") and len(parts) >= 2 and parts[1].isdigit() and int(parts[1]) in BY_ID:
    return parts[0], int(parts[1])
  return None


class SpeedTest:
  def __init__(self, five_down=False):
    self.five_down = five_down
    self.request_seen = None
    self.first_update = True
    self._off()
    self.reason = "none"
    self.test_id = 0

  # What the caller reads
  @property
  def active(self):
    """A test owns the steps: following must not send its own."""
    return self.state == RUNNING

  def status(self):
    return {"state": self.state, "test": self.test_id, "reason": self.reason, "series": self.series,
            "step": self.steps_sent, "startSet": float(self.base or 0.0)}

  def _off(self):
    self.state = OFF
    self.series = False
    self.button = None
    self.armed_frame = 0
    self._reset_run()

  def _reset_run(self):
    self.state_frame = 0
    self.good_frames = 0
    self.bad_frames = 0
    self.steady_frames = 0
    self.lead_frames = 0
    self.slow_frames = 0
    self.held_frames = 0
    self.steer_frames = 0
    self.base = None
    self.move_i = 0
    self.sent = 0               # steps sent in this move
    self.steps_sent = 0
    self.resends = 0
    self.step_frame = -10**9
    self.expected = None        # set speed the last step must bring
    self.before = None
    self.last_button = None
    self.cross_at = None

  def _go(self, state, frame):
    self.state = state
    self.state_frame = frame

  def _arm(self, test_id, series, frame):
    self._off()
    self.test_id = test_id
    self.series = series
    self.reason = "none"
    self.armed_frame = frame
    self._go(WAITING, frame)

  def _end(self, reason, frame):
    if reason in DRIVER_REASONS:
      self.series = False
      self.armed_frame = -10**9  # disarmed
    self.reason = reason
    self.button = None
    self._go(ENDED, frame)

  def _next_test(self):
    later = [t.id for t in available_tests(self.five_down) if t.id > self.test_id]
    return later[0] if self.series and later else None

  def update(self, *, frame, request, v, set_speed, max_speed, units, accel, a_ego,
             long_active, cruise_on, lead, gas, brake, steering_pressed, steering_override,
             turn_signal, driver_up, driver_stalk, following_busy):
    """One call per car controller frame. Sets .button (a step to send, or None).

    v, set_speed, max_speed: cluster units. accel: what following asks for, m/s^2.
    driver_up: the driver tapped the stalk up this frame. driver_stalk: any stalk press by the driver.
    following_busy: Brake Now, or cruise cancelled for full regen.
    """
    self.button = None
    if self.first_update:  # what was there at startup is old
      self.first_update = False
      self.request_seen = request
    if request != self.request_seen:
      self.request_seen = request
      cmd = parse_request(request)
      if cmd is not None:
        if cmd[0] == "stop":
          if self.state in (STARTING, RUNNING):
            self._end("stopped", frame)
          else:
            self._off()
            self.reason = "stopped"
        elif self.state not in (STARTING, RUNNING):
          test = BY_ID[cmd[1]]
          if self.five_down or not test.needs_five:
            self._arm(test.id, cmd[0] == "all", frame)
    if self.state == OFF:
      return

    since = (frame - self.state_frame) * DT
    if self.state in (DONE, ENDED):
      if since < SHOW_RESULT_S:
        return
      armed = (frame - self.armed_frame) * DT < ARMED_S
      following = self._next_test() if self.state == DONE else self.test_id
      if armed and following is not None:
        # a new try does not extend the 20 minutes, a finished test does
        armed_frame = frame if self.state == DONE else self.armed_frame
        self._arm(following, self.series, frame)
        self.armed_frame = armed_frame
      else:
        test_id, reason = self.test_id, self.reason
        self._off()
        self.test_id, self.reason = test_id, reason
      return

    numbers = (v, set_speed, max_speed, accel, a_ego)
    known = all(x is not None and math.isfinite(x) for x in numbers)
    unit = MPH.get(units, 1.0)
    stop = self._stop_reason(known, unit, v, set_speed, max_speed, accel, long_active, cruise_on, lead, gas, brake,
                             steering_pressed, steering_override, turn_signal, following_busy)

    if self.state in (WAITING, READY):
      if (frame - self.armed_frame) * DT >= ARMED_S:
        self._off()
        self.reason = "timeout"
        return
      why = stop or self._not_steady(unit, v, set_speed, max_speed, a_ego)
      self.good_frames = 0 if why else self.good_frames + 1
      self.bad_frames = self.bad_frames + 1 if why else 0
      if self.state == WAITING:
        self.reason = why or "none"
        if self.good_frames * DT >= READY_S:
          self._go(READY, frame)
      elif driver_up and not stop:
        # The tap itself already moved the maximum, so "steady" is for STARTING to judge
        self._reset_run()
        self.reason = "none"
        self.armed_frame = frame
        self._go(STARTING, frame)
      elif self.bad_frames * DT >= NOT_READY_S:
        self.reason = why
        self._go(WAITING, frame)
      return

    # A test is starting or running: anything the driver does ends it
    if driver_stalk:
      stop = "stalk"
    if stop:
      self._end(stop, frame)
      return

    if self.state == STARTING:
      why = self._not_steady(unit, v, set_speed, max_speed, a_ego)
      self.steady_frames = 0 if why else self.steady_frames + 1
      if since >= START_MIN_S and self.steady_frames * DT >= START_STEADY_S:
        self.base = set_speed
        self._go(RUNNING, frame)
      elif since >= START_TIMEOUT_S:
        self._end(why or "notSteady", frame)
      return

    self._run(frame, unit, v, set_speed, max_speed)

  def _stop_reason(self, known, unit, v, set_speed, max_speed, accel, long_active, cruise_on, lead, gas, brake,
                   steering_pressed, steering_override, turn_signal, following_busy):
    self.steer_frames = self.steer_frames + 1 if steering_pressed else 0
    self.lead_frames = self.lead_frames + 1 if lead else 0
    if brake:
      return "brake"
    if gas:
      return "gas"
    if steering_override or self.steer_frames * DT >= STEER_PRESS_S:
      return "steering"
    if not long_active:
      return "notEngaged"
    if following_busy:
      return "slowing"
    if not cruise_on:
      return "cruiseOff"
    if turn_signal:
      return "turnSignal"
    if not known:
      return "noSpeed"
    if self.lead_frames * DT >= LEAD_S:
      return "carAhead"
    self.slow_frames = self.slow_frames + 1 if accel < SLOW_ACCEL else 0
    held = accel < HELD_ACCEL and v < max_speed - HELD_BELOW_MPH * unit
    self.held_frames = self.held_frames + 1 if held else 0
    if self.slow_frames * DT >= SLOW_S or self.held_frames * DT >= HELD_S:
      return "slowing"
    if v < (MIN_SET_MPH - 3) * unit:
      return "tooSlow"
    if v > (MAX_BASE_MPH + 4) * unit:
      return "tooFast"
    return None

  @staticmethod
  def _not_steady(unit, v, set_speed, max_speed, a_ego):
    if max_speed < MIN_BASE_MPH * unit - 0.5:
      return "tooSlow"
    if max_speed > MAX_BASE_MPH * unit + 1.5:
      return "tooFast"
    if abs(set_speed - max_speed) > 0.5 or abs(v - set_speed) > STEADY_ERROR_MPH * unit or abs(a_ego) > STEADY_ACCEL:
      return "notSteady"
    return None

  def _run(self, frame, unit, v, set_speed, max_speed):
    test = BY_ID[self.test_id]
    if self.move_i >= len(test.moves):
      self.reason = "none"
      self._go(DONE, frame)
      return
    move = test.moves[self.move_i]
    down = move.button != UP_1
    since_step = (frame - self.step_frame) * DT

    # Did the last step land? The 5 mph detent may round to a multiple of 5.
    landed = True
    if self.expected is not None:
      landed = set_speed <= self.expected if self.last_button != UP_1 else set_speed >= self.expected
      if landed:
        self.expected = None
      elif since_step >= CONFIRM_S:
        if self.resends >= MAX_RESENDS:
          self._end("noResponse", frame)
          return
        self.resends += 1
        self._step(frame, self.last_button, set_speed, self.expected)
        return

    if down:
      size = 5 if move.button == DOWN_5 else 1
      floor = max(MIN_SET_MPH * unit, self.base - MAX_DROP)
      more = self.sent < move.count and set_speed - size >= floor - 0.01
    else:
      size = 1
      more = set_speed + size <= min(self.base, max_speed) + 0.01 and (move.count == 0 or self.sent < move.count)
      # sent already, not in the readback yet
      if self.expected is not None and self.expected >= self.base - 0.01:
        more = False

    if more:
      if self.sent > 0:
        if move.near is not None:
          if not landed or v - set_speed > move.near * unit:
            return
        elif since_step < move.gap - DT / 2:
          return
      # The panda takes the next up step only once it has seen the last one
      if not down and not landed:
        return
      if self.sent == 0:
        self.before = set_speed
      target = (self.before - (self.sent + 1) if size == 1 else set_speed - 1) if down else set_speed + 1
      self.sent += 1
      self.steps_sent += 1
      self._step(frame, move.button, set_speed, target)
      return

    if not landed:
      return
    done = since_step >= move.hold
    if move.cross and self.before is not None:
      middle = (self.before + set_speed) / 2
      done = done or (v <= middle if down else v >= middle)
    if done:
      self.move_i += 1
      self.sent = 0
      self.before = None
      self.expected = None

  def _step(self, frame, button, set_speed, target):
    self.button = button
    self.last_button = button
    self.step_frame = frame
    self.expected = target
