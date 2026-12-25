"""What following does with a gesture of the cruise stalk (stalk_push.py says what it was).

goal(): the car has moved its own set speed, by 5 for a full push and maybe only by 1 for a
long small one. Put it where the gesture meant it, as fast as the car and the panda take
steps, once the lever is idle: a step in between could look like another push to the car.
Up, following still decides: no step while it wants to slow down.

hold(): a full push down is being held, with an experimental choice. Stock cruise goes off,
which gives the regen of lifting off, for as long as the lever is held. Then cruise is set
at the speed the car has. The driver's brake ends this for good, and the brake alarm
watches as always. While a push up is held no step can go out, so where following wants to
slow, cruise goes off as well.
"""
import math

from opendbc.car.carlog import carlog

NONE, WEAK, TOO_SLOW = "none", "weak", "tooSlow"  # carState.preapStalkPush.shown, before what stalk_push.py says
DOWN_1, DOWN_5, UP_1 = 32, 8, 16

MPH = {"MPH": 1.0, "KPH": 1.609344}
LOWEST = {"MPH": 18.0, "KPH": 29.0}  # stock cruise holds no less
# Regen that is worth the name. Lifting off gives 1 m/s^2 and more; a cold or full
# battery gives much less, and downhill the car may not slow at all.
WEAK_ACCEL = -0.35
WEAK_ABOVE_MPH = 25.0
WEAK_FRAMES = 100
CRUISE_WEAK_FRAMES = 250     # the same where cruise has to do it
# After the release
RESUME_FRAMES = 400
RESUME_REPEAT_FRAMES = 100
RESUME_TRIES = 3
RESUME_ACCEL = -0.3          # following wants to slow more than this: cruise stays off
LEFT_BEHIND_MPH = 2.5        # set speed this far below the car: set it again
# If the car switches cruise on again while the lever is still held down
FIGHT_BELOW_MPH = 10.0
STEP_FRAMES = 30             # panda: 200 ms, and frames go out every 100 ms
FIVE_FRAMES = 60             # panda: 500 ms before and after one
ANSWER_FRAMES = {DOWN_1: 60, DOWN_5: 60, UP_1: 100}  # panda: an unanswered step up blocks the next for 1 s
GOAL_WAIT_FRAMES = 40        # for the car's own jump to show
GOAL_LATE_FRAMES = 100       # it may still come this late
GOAL_FRAMES = 1500           # a held click is 20 units at most, a held push up to 40
GOAL_UNANSWERED = 3
GOAL_FIVE = 3.5              # this much too fast: 5 at once, and up again where needed
GOAL_SLOWING = -0.15         # following wants to slow: no step up
GOAL_AHEAD_MPH = 2.5         # the set speed this far above the car: following does the rest, at its own pace
CANCEL_SHOWS_FRAMES = 60     # a cancel is sent, taken and on the bus by then
LOST_FRAMES = 200            # cruise that went off this soon after a push down went off because of it
LOST_TRIES = 2
LOST_REPEAT_FRAMES = 60
# A push up is being held and following wants to slow
UP_FRAMES = 100
UP_SLOWING = -0.5
UP_SLOWING_FRAMES = 50


class PushFollow:
  def __init__(self, acc):
    self.acc = acc
    self.fight = False       # this car switches cruise on again while the lever is held down
    self.goal_id = self.done_id = 0
    self.goal_frame = self.step_frame = -10**9
    self.status = NONE
    self.holding = False
    self.spent = False       # the driver braked during this push
    self.resuming = False
    self.low = False
    self.lost = self.weak = False
    self.off_frames = self.hold_frames = 0
    self.push_frame = self.release_frame = -10**9
    self.resume_tries = 0
    self.corrected = False
    self.up_frames = self.up_slowing = 0

  def _begin(self, frame, push):
    if push.goal_id != self.goal_id:
      self.goal_id = push.goal_id
      self.goal_frame = frame
      self.jumped = not push.goal_jump
      self.sent = None           # (button, set speed when it was sent)
      self.unanswered = 0
      self.lost_tries = 0

  def cruise_lost(self, frame, push, *, coasting, cruise_off, v, units):
    """Should cruise be set again? A jump of 5 down to less than cruise can hold makes the car switch it off."""
    if push.goal is None or push.goal_id == self.done_id or not push.goal_jump or push.goal > push.goal_from:
      return False
    self._begin(frame, push)
    if not coasting:
      self.done_id = self.goal_id  # the driver's foot has taken over
      return False
    if (not cruise_off or not push.lever_idle or v <= LOWEST.get(units, LOWEST["MPH"]) or frame - self.goal_frame > LOST_FRAMES or
        self.lost_tries >= LOST_TRIES or frame - self.step_frame < LOST_REPEAT_FRAMES or self.acc.cancel_tries):
      return False
    self.lost_tries += 1
    self.step_frame = frame
    return True

  def goal(self, frame, push, *, accel, v, set_speed, max_speed, units):
    """Returns (following waits, stalk step or None)."""
    if not push.lever_idle:
      return True, None
    if push.goal is None or push.goal_id == self.done_id:
      return False, None
    self._begin(frame, push)
    if push.goal == -math.inf:
      return self._done()
    lowest = LOWEST.get(units, LOWEST["MPH"])
    since = frame - self.goal_frame
    self.jumped |= abs(set_speed - push.goal_from) >= 1.5
    if since > GOAL_FRAMES or self.unanswered >= GOAL_UNANSWERED:
      return self._done()
    if since < GOAL_WAIT_FRAMES and not self.jumped:
      return True, None
    target = max(lowest, min(push.goal, max_speed))
    over = set_speed - target
    if over > 0.5:
      button = DOWN_5 if over >= GOAL_FIVE and set_speed - 5.0 >= lowest else DOWN_1
    elif over < -0.5 and math.isfinite(push.goal) and accel >= GOAL_SLOWING and set_speed - v < GOAL_AHEAD_MPH * MPH.get(units, 1.0):
      button = UP_1
    elif over >= -0.5 and not self.jumped and since < GOAL_LATE_FRAMES:
      return True, None
    else:
      return self._done()
    waited = frame - self.step_frame
    if self.sent is not None and set_speed == self.sent[1]:
      if waited < ANSWER_FRAMES[self.sent[0]]:
        return True, None
      self.unanswered += 1
      self.sent = None
    elif self.sent is not None:
      self.unanswered = 0
    spacing = FIVE_FRAMES if button == DOWN_5 or self.acc.last_five else STEP_FRAMES
    if frame - self.acc.last_step_frame < spacing:
      return True, None
    self.step_frame = self.acc.last_step_frame = frame
    self.acc.last_five = button == DOWN_5
    self.sent = (button, set_speed)
    return True, button

  def _done(self):
    self.done_id = self.goal_id
    self.acc._hold()
    return False, None

  def hold(self, frame, push, *, active, gas, brake, accel, v, set_speed, units, cruise_on, a_ego, cancel_allowed, stop_ahead):
    """Returns (nothing else to do this frame, stalk step or None)."""
    acc = self.acc
    self.status = NONE
    if not push.slowing:
      self.spent = False
      self.push_frame = -10**9
    if not active or gas or brake or not (math.isfinite(accel) and math.isfinite(v)):
      self.spent |= brake and push.slowing
      self.holding = self.resuming = self.low = False
      return False, None
    if push.slowing and not self.spent:
      if not self.holding:
        acc._clear_drop()
        self.holding, self.resuming, self.low = True, False, False
        if self.push_frame < 0:  # not after a moment with the foot on the accelerator
          self.push_frame = frame
          self.weak = self.lost = self.corrected = False
          self.resume_tries = 0
          self.off_frames = self.hold_frames = 0
        carlog.warning("stalk push: slowing at %.1f, cruise %s at %s", v, "on" if cruise_on else "off", set_speed)
      return True, self._slow(frame, accel, v, set_speed, units, cruise_on, a_ego, cancel_allowed)
    self._held_up(frame, push, accel, cruise_on, cancel_allowed)
    if self.holding:
      self.holding, self.resuming, self.release_frame = False, True, frame
      carlog.warning("stalk push: released at %.1f, cruise %s, went off %s", v, "on" if cruise_on else "off", self.lost)
    if self.resuming:
      self._resume(frame, push, accel, v, set_speed, units, cruise_on, cancel_allowed, stop_ahead)
    self.low = self.low and not cruise_on and v <= LOWEST.get(units, LOWEST["MPH"]) + 2.0 * MPH.get(units, 1.0)
    if self.low:
      self.status = TOO_SLOW
    return False, None

  def _slow(self, frame, accel, v, set_speed, units, cruise_on, a_ego, cancel_allowed):
    acc, mph = self.acc, MPH.get(units, 1.0)
    self.hold_frames += 1
    button = None
    if not cruise_on:
      self.lost = True
      self.off_frames += 1
      acc.regen_drop = acc.drop_seen = True
    else:
      # On again although the lever only stayed where it was: this car takes the first frame
      # after our cancel for a new push and sets the present speed. Another cancel would end
      # the same way, so cruise is stepped down instead, now and in later pushes.
      if not self.fight and (self.lost or acc.cancel_tries and frame - acc.cancel_frame > CANCEL_SHOWS_FRAMES):
        self.fight = True
        carlog.warning("stalk push: cruise came on again with the lever held down")
        acc._clear_drop()
      if not self.fight:
        acc._request_cancel(frame, cancel_allowed)
      elif set_speed is not None and set_speed > max(LOWEST.get(units, LOWEST["MPH"]), v - FIGHT_BELOW_MPH * mph) and frame - self.step_frame >= STEP_FRAMES:
        self.step_frame = acc.last_step_frame = frame
        button = DOWN_1
    acc._hold()
    acc._update_a_ego(a_ego)
    acc._after_drop(accel, a_ego, v, units)
    acc._update_alarm(frame, cruise_on)
    slow = acc.a_ego_filtered is None or acc.a_ego_filtered > WEAK_ACCEL
    self.weak |= v > WEAK_ABOVE_MPH * mph and slow and (self.off_frames > WEAK_FRAMES or self.hold_frames > CRUISE_WEAK_FRAMES)
    self.status = TOO_SLOW if v <= LOWEST.get(units, LOWEST["MPH"]) else WEAK if self.weak else NONE
    return button

  def _resume(self, frame, push, accel, v, set_speed, units, cruise_on, cancel_allowed, stop_ahead):
    acc = self.acc
    if frame - self.release_frame > RESUME_FRAMES:
      self.resuming = False
    elif cruise_on:
      if acc.regen_drop and not acc.drop_seen:
        return  # our cancel is on its way
      if set_speed is not None and set_speed < v - LEFT_BEHIND_MPH * MPH.get(units, 1.0) and not self.corrected:
        acc._clear_drop()
        acc._request_cancel(frame, cancel_allowed)
        self.corrected = acc.cancel_request
      else:
        self.resuming = False
    else:
      acc.regen_drop = acc.drop_seen = True
      if v <= LOWEST.get(units, LOWEST["MPH"]):
        self.low, self.resuming = True, False
      elif (push.lever_idle and accel >= RESUME_ACCEL and not stop_ahead and not acc.brake_now and
            self.resume_tries < RESUME_TRIES and frame - acc.resume_frame >= RESUME_REPEAT_FRAMES):
        self.resume_tries += 1
        acc._request_resume(frame, accel)

  def _held_up(self, frame, push, accel, cruise_on, cancel_allowed):
    self.up_frames = self.up_frames + 1 if push.held_up else 0
    self.up_slowing = self.up_slowing + 1 if self.up_frames and accel < UP_SLOWING else 0
    if self.up_frames > UP_FRAMES and self.up_slowing > UP_SLOWING_FRAMES and cruise_on:
      self.acc._request_cancel(frame, cancel_allowed)
