"""Open road speed tests for pre-AP stalk following (Settings > Developer > Speed tests).

Stock cruise only takes whole steps of its set speed. How smooth a speed change
feels depends on when those steps come, so this measures how the car answers
them: it sends a fixed series of steps while the log records the exact speed.
speed_test_fit.py turns the log into the values cruise_tune.py uses.

This module only decides. The car controller and the panda keep their own rules
for every step (spacing, driver's maximum, gear, cruise on).

How a test runs:
- The page arms it. Nothing happens yet. This can be done while parked.
- As soon as following and cruise are on, a chime says ready.
- The driver starts it by tapping the stalk up once. No screen needed.
- Set speed goes down by at most 10 mph and back up to where it was.
- Brake, accelerator, stalk, disengaging, Brake Now, the hard slowdown in
  stalk_acc.py or cruise going off ends it at once. The same test then gets
  ready again, for the next stretch of road, and waits for a new tap up.
- Only the Stop button, or 20 minutes without a start, disarms it.
- Several tests can wait in a row. Each needs its own tap up.

Every test is short and stands alone: 11 to 19 s, any order, any road. Most have
two halves, slower and back. speed_test_store.py saves what was driven the
moment a test ends, also when the driver took over, and counts whole halves.

It does NOT look at the road. A car ahead, the turn signal, steering, the speed
and how steady it is neither hold a test back nor end it: the project's owner
asked for that, the driver judges those. While a test sends its steps following
does not send its own, so an ordinary slowdown for a car ahead does not happen.
Such things only mark the run as noisy in the results.

It never raises the set speed above the driver's maximum.
"""
import math
from dataclasses import dataclass

DT = 0.01  # 100 Hz

UP_1 = 16
DOWN_1 = 32
DOWN_5 = 8

# States and reasons: same names as CarState.PreapSpeedTest in car.capnp
OFF, WAITING, READY, STARTING, RUNNING, DONE, ENDED = "off", "waiting", "ready", "starting", "running", "done", "ended"

# The driver did it
DRIVER_REASONS = ("brake", "gas", "stalk", "notEngaged", "stopped")
# Marks a run as noisy, worst for the measurement first
NOISE = ("notSteady", "steering", "turnSignal", "carAhead", "slowing", "none")

MPH = {"MPH": 1.0, "KPH": 1.609344}
MIN_SET = {"MPH": 18.0, "KPH": 29.0}  # cruise's own lowest set speed (stalk_acc.py, tesla_preap.h)
MAX_DROP = 10            # never further than this below the start, in cluster units
STEADY_ERROR_MPH = 0.8   # speed this close to the set speed
STEADY_ACCEL = 0.15      # m/s^2
NOT_READY_S = 0.5        # a shorter flicker does not take "ready" away
# After the driver's own press the maximum follows the cluster for 3 s
# (engagement.py, tesla_preap.h). A test step inside that would lower it.
START_MIN_S = 3.5
START_STEADY_S = 1.0     # better numbers when the speed is steady, but
START_LATEST_S = 5.0     # it starts anyway after this
START_TIMEOUT_S = 20.0
ARMED_S = 20 * 60.0
SHOW_RESULT_S = 4.0
ENOUGH_S = 3.5           # a half counts once its last step has been answered for this long
CONFIRM_S = 1.2          # a step must show in the set speed within this
MAX_RESENDS = 2
# Noisy: this for so long
STEER_PRESS_S = 0.5
LEAD_S = 0.2
SLOW_ACCEL = -0.3
SLOW_S = 0.1


@dataclass(frozen=True)
class Move:
  """`count` steps of `button`, then wait. Up without a count: back to the start speed."""
  button: int
  count: int = 0
  gap: float = 0.3         # seconds between steps
  near: float | None = None  # next step once the speed is this close to the set speed (mph), instead of gap
  hold: float = 5.0        # seconds after the last step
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
  def halves(self):
    """Direction changes, the first one included, that make this test complete."""
    return len(self.moves) - 1 if self.id == BANG_BANG else len(self.moves)

  @property
  def needs_five(self):
    return any(m.button == DOWN_5 for m in self.moves)


BANG_BANG = 7


def _taps(count, gap, hold):
  return Move(DOWN_1, count, gap, hold=hold), Move(UP_1, 0, gap, hold=hold)


# As short as they can be: long enough after the last step to see the answer,
# and at least 3 s from first to last step where evenness is what counts.
TESTS = (
  Test(1, "Single 1 mph steps", "1 down, then 1 up", 10, (Move(DOWN_1, 1), Move(UP_1))),
  Test(2, "Fast taps", "5 taps down, 5 up, 0.3 s apart", 13, _taps(5, 0.3, 5.0)),
  Test(3, "Medium taps", "4 taps down, 4 up, 1 s apart", 16, _taps(4, 1.0, 4.5)),
  Test(4, "Slow taps", "3 taps down, 3 up, 2 s apart", 17, _taps(3, 2.0, 4.5)),
  Test(5, "One 5 mph step", "5 down in one step, then 5 up", 14, (Move(DOWN_5, 1, hold=6.5), Move(UP_1, 0, 0.3, hold=5.0))),
  Test(6, "Two 5 mph steps", "10 down in two steps, then 10 up", 19, (Move(DOWN_5, 2, near=2.5), Move(UP_1, 0, 0.4))),
  Test(BANG_BANG, "Bang-bang", "3 down, 3 up, three times", 12, (Move(DOWN_1, 3, 0.2, cross=True), Move(UP_1, 0, 0.2, cross=True)) * 3),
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
  "slowing": "Slowing hard",
  "notSteady": "Speed was not steady",
  "tooSlow": "Cruise is at its lowest speed",
  "tooFast": "Too fast",  # only in old logs
  "noResponse": "Cruise did not take a step",
  "noSpeed": "No speed reading",
  "timeout": "Not started within 20 minutes",
}


def available_tests(five_down: bool):
  return tuple(t for t in TESTS if five_down or not t.needs_five)


def road_miles(test, mph):
  """Road one test takes at this speed, with the seconds between the tap up and the first step."""
  return (test.seconds + START_LATEST_S) * mph / 3600


def parse_request(text):
  """'run:4,2:12345' -> ('run', (4, 2)): these tests, in this order. The last part only makes each press different."""
  if isinstance(text, bytes):
    text = text.decode("utf-8", "replace")
  parts = (text or "").split(":")
  if parts[0] == "stop":
    return "stop", ()
  if parts[0] == "run" and len(parts) >= 2:
    ids = parts[1].split(",")
    if all(i.isdigit() and int(i) in BY_ID for i in ids):
      return "run", tuple(int(i) for i in ids)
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
    return {"state": self.state, "test": self.test_id, "reason": self.reason, "series": len(self.queue) > 1,
            "step": self.steps_sent, "startSet": float(self.base or 0.0), "noisy": self.noisy}

  def _off(self):
    self.state = OFF
    self.queue = ()             # this test and the ones after it
    self.button = None
    self.armed_frame = 0
    self._reset_run()

  def _reset_run(self):
    self.state_frame = 0
    self.bad_frames = 0
    self.steady_frames = 0
    self.lead_frames = 0
    self.slow_frames = 0
    self.steer_frames = 0
    self.noisy = "none"
    self.base = None
    self.move_i = 0
    self.sent = 0               # steps sent in this move
    self.steps_sent = 0
    self.resends = 0
    self.step_frame = -10**9
    self.expected = None        # set speed the last step must bring
    self.before = None
    self.last_button = None
    self.all_sent = False       # every step of this move

  def _go(self, state, frame):
    self.state = state
    self.state_frame = frame

  def _arm(self, queue, frame):
    self._off()
    self.test_id = queue[0]
    self.queue = queue
    self.reason = "none"
    self.armed_frame = frame
    self._go(WAITING, frame)

  def _end(self, reason, frame):
    if reason == "stopped":
      self.queue = ()
    elif self._was_enough(frame):
      self.queue = self.queue[1:]
    self.reason = reason
    self.button = None
    self._go(ENDED, frame)

  def _was_enough(self, frame):
    """Cut short, but only at the very end: nothing left to repeat."""
    if self.state != RUNNING or self.steps_sent == 0:
      return False
    test = BY_ID[self.test_id]
    answered = self.expected is None and (frame - self.step_frame) * DT >= ENOUGH_S
    return self.move_i + (1 if answered and self.all_sent else 0) >= test.halves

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
          queue = tuple(i for i in cmd[1] if self.five_down or not BY_ID[i].needs_five)
          if queue:
            self._arm(queue, frame)
    if self.state == OFF:
      return

    since = (frame - self.state_frame) * DT
    if self.state in (DONE, ENDED):
      if since < SHOW_RESULT_S:
        return
      queue = self.queue[1:] if self.state == DONE else self.queue
      if queue:
        self._arm(queue, frame)
      else:
        test_id, reason = self.test_id, self.reason
        self._off()
        self.test_id, self.reason = test_id, reason
      return

    known = all(x is not None and math.isfinite(x) for x in (v, set_speed, max_speed))
    unit = MPH.get(units, 1.0)
    stop = self._stop_reason(known, long_active, cruise_on, gas, brake, following_busy)

    if self.state in (WAITING, READY):
      if (frame - self.armed_frame) * DT >= ARMED_S:
        self._off()
        self.reason = "timeout"
        return
      self.bad_frames = self.bad_frames + 1 if stop else 0
      if self.state == WAITING:
        self.reason = stop or "none"
        if not stop:
          self._go(READY, frame)
      elif driver_up and stop not in DRIVER_REASONS:
        self._reset_run()
        self.reason = "none"
        self.armed_frame = frame
        self._go(STARTING, frame)
      elif self.bad_frames * DT >= NOT_READY_S:
        self.reason = stop
        self._go(WAITING, frame)
      return

    if self.state == STARTING:
      # Nothing is sent yet. A second tap up only starts the wait again
      if driver_stalk and not driver_up:
        stop = "stalk"
      if stop in DRIVER_REASONS:
        self._end(stop, frame)
        return
      if driver_up:
        self._go(STARTING, frame)
        self.steady_frames = 0
        return
      if stop:  # cruise coming back, or a blink in a reading
        if since >= START_TIMEOUT_S:
          self._end(stop, frame)
        return
      steady = abs(v - set_speed) <= STEADY_ERROR_MPH * unit and a_ego is not None and abs(a_ego) <= STEADY_ACCEL
      self.steady_frames = self.steady_frames + 1 if steady else 0
      settled = self.steady_frames * DT >= START_STEADY_S
      if since >= START_LATEST_S or (since >= START_MIN_S and settled):
        self.base = min(set_speed, max_speed)
        if not settled:
          self._note("notSteady")
        self._go(RUNNING, frame)
      return

    if driver_stalk:
      stop = "stalk"
    if stop:
      self._end(stop, frame)
      return
    self._watch(accel, lead, steering_pressed or steering_override, turn_signal)
    self._run(frame, unit, v, set_speed, max_speed, MIN_SET.get(units, MIN_SET["MPH"]))

  @staticmethod
  def _stop_reason(known, long_active, cruise_on, gas, brake, following_busy):
    """What a test cannot run with. The road, the traffic and the steering are the driver's to judge."""
    if brake:
      return "brake"
    if gas:
      return "gas"
    if not long_active:
      return "notEngaged"
    if following_busy:
      return "slowing"
    if not cruise_on:
      return "cruiseOff"
    if not known:
      return "noSpeed"
    return None

  def _note(self, reason):
    """Remember what may have disturbed this run. Never stops it."""
    if NOISE.index(reason) < NOISE.index(self.noisy):
      self.noisy = reason

  def _watch(self, accel, lead, steering, turn_signal):
    self.lead_frames = self.lead_frames + 1 if lead else 0
    self.slow_frames = self.slow_frames + 1 if accel is not None and accel < SLOW_ACCEL else 0
    self.steer_frames = self.steer_frames + 1 if steering else 0
    if self.steer_frames * DT >= STEER_PRESS_S:
      self._note("steering")
    if turn_signal:
      self._note("turnSignal")
    if self.lead_frames * DT >= LEAD_S:
      self._note("carAhead")
    if self.slow_frames * DT >= SLOW_S:
      self._note("slowing")

  def _run(self, frame, unit, v, set_speed, max_speed, lowest):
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
      floor = max(lowest, self.base - MAX_DROP)
      more = self.sent < move.count and set_speed - size >= floor - 0.01
      if not more and self.steps_sent == 0:  # not one step fits
        self._end("tooSlow", frame)
        return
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
      self.all_sent = False
      self._step(frame, move.button, set_speed, target)
      return

    self.all_sent = True
    if not landed:
      return
    done = since_step >= move.hold
    if move.cross and self.before is not None:
      middle = (self.before + set_speed) / 2
      done = done or (v <= middle if down else v >= middle)
    if done:
      self.move_i += 1
      self.sent = 0
      self.all_sent = False
      self.before = None
      self.expected = None

  def _step(self, frame, button, set_speed, target):
    self.button = button
    self.last_button = button
    self.step_frame = frame
    self.expected = target
