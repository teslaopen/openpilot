"""Puts the car's own set speed where a gesture of the cruise stalk meant it (stalk_push.py).

The car has moved it by itself: by 5 for a full push, and maybe only by 1 for a long small
one. The steps go out as fast as the car and the panda take them, but only once the lever
is idle: one in between could look like another push to the car. Up, following still
decides: no step while it wants to slow down.
"""
DOWN_1, DOWN_5, UP_1 = 32, 8, 16

MPH = {"MPH": 1.0, "KPH": 1.609344}
LOWEST = {"MPH": 18.0, "KPH": 29.0}  # stock cruise holds no less
STEP_FRAMES = 30             # panda: 200 ms, and frames go out every 100 ms
FIVE_FRAMES = 60             # panda: 500 ms before and after one
ANSWER_FRAMES = {DOWN_1: 60, DOWN_5: 60, UP_1: 100}  # panda: an unanswered step up blocks the next for 1 s
GOAL_WAIT_FRAMES = 40        # for the car's own jump to show
GOAL_LATE_FRAMES = 100       # it may still come this late
GOAL_FRAMES = 1200           # held for 20 clicks: 19 steps
GOAL_UNANSWERED = 3
GOAL_FIVE = 3.5              # this much too fast: 5 at once, and up again where needed
GOAL_SLOWING = -0.15         # following wants to slow: no step up
LOST_FRAMES = 200            # cruise that went off this soon after a push down went off because of it
LOST_TRIES = 2
LOST_REPEAT_FRAMES = 60
GOAL_AHEAD_MPH = 2.5         # the set speed this far above the car: following does the rest, at its own pace


class PushFollow:
  def __init__(self, acc):
    self.acc = acc
    self.goal_id = self.done_id = 0
    self.goal_frame = self.step_frame = -10**9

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
    elif over < -0.5 and accel >= GOAL_SLOWING and set_speed - v < GOAL_AHEAD_MPH * MPH.get(units, 1.0):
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
