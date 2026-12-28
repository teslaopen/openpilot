"""From the driver's accelerator to cruise without regen in between.

Without a pedal box nothing can hold off regen once the foot is up. But stock
cruise can be set with the foot still down (the owner's manual sets it that way):
the car then drives by the pedal and cruise takes over the moment it is released.

So cruise is set while the foot is down, at the speed the car has: once the speed
is steady, or as the pedal starts coming up. While the speed still changes it stays
off, and a set speed left behind is cancelled, both unnoticed under the foot. If
the car does not take a set with the pedal down, it goes out as soon as the foot
is up, which leaves a short dip. The log says which it was ("cruise handover").

Not into a stop: with a planned stop or a slower car ahead that cruise's own small
slowing can not deal with, cruise stays off and lifting off gives full regen.
"""
from opendbc.car.carlog import carlog
from opendbc.car.tesla.preap import regen_stop

DT = 0.01
FOOT_FRAMES = 20           # foot down this long before anything is done
STEADY_FRAMES = 60         # the speed has stayed within STEADY_BAND this long
STEADY_BAND = {"MPH": 0.6, "KPH": 1.0}
STALE = {"MPH": 1.5, "KPH": 2.5}       # set speed left behind by this much
OVER_MAX = {"MPH": 1.0, "KPH": 1.6}
REARM_FRAMES = 250         # between two sets for a steady speed
# The pedal is coming up: well below where it was a moment ago, and still falling.
PEDAL_WINDOW = 40
PEDAL_FROM = 5.0           # percent, less says nothing
PEDAL_LEFT = 0.65
PEDAL_FALL_FRAMES = 4
LIFT_REPEAT_FRAMES = 60
LIFT_WINDOW = 200          # keep asking this long after the foot is up
LIFT_TRIES = 4
SLOWING = -0.5             # m/s^2: slowing with a light foot is meant that way
LAND_FRAMES = 70           # a set shows in the car's cruise state by then
REFUSED_LIMIT = 2          # after that, wait until the foot is up
# Is slowing needed? The planned stop flickers: about 0.4 s of it before it counts,
# about 3 s without it before it does not.
STOP_UP, STOP_DOWN, STOP_ON, STOP_MAX = 1.0, 0.25, 40.0, 75.0
BLOCKED_FRAMES = 30        # cruise already set goes off again after this long
MESSAGE_FRAMES = 300       # tell the driver once, for 3 s

NOTHING, STOP, LEAD = range(3)


class Handover:
  def __init__(self, strength=None):
    self.refused = 0               # sets the car did not take with the pedal down
    self.road = regen_stop.RegenStop(remember_plan=False, strength=strength)
    self.reset()

  def reset(self):
    self.arm = False               # one frame: set cruise now
    self.disarm = False            # one frame: cancel it, the foot is on the pedal
    self.ready = False             # say so: let go and cruise takes over
    self.slowing_for = NOTHING
    self.clear = True              # nothing to slow for right now, without waiting whether it comes back
    self.stop_score = 0.0
    self.foot_frames = 0
    self.lift_frame = -10**9
    self.steady_from = 0
    self.steady_speed = None
    self.pedal = []
    self.arm_frame = self.disarm_frame = -10**9
    self.arm_pending = False
    self.lift_tries = 0
    self.blocked_frames = 0
    self.message_frames = 0
    self.lift_speed = 0.0
    self.reported = True
    self.road.reset()

  def _look(self, v_ms, a_ego, stop_ahead, targets):
    """Does lifting off have to slow the car?"""
    self.stop_score = min(STOP_MAX, self.stop_score + STOP_UP) if stop_ahead else max(0.0, self.stop_score - STOP_DOWN)
    if self.slowing_for == STOP:
      stop = self.stop_score > 0.0
    else:
      stop = self.stop_score >= STOP_ON
    level = self.road.update(v_ms, a_ego, targets, False, True)
    lead = level >= regen_stop.REGEN_LATER or self.road.late or self.road.tight
    self.slowing_for = STOP if stop else LEAD if lead else NOTHING
    self.clear = not stop_ahead and not lead

  @property
  def foot_was_down(self):
    """Down now, or until a moment ago: then what this says about slowing counts."""
    return self.foot_frames >= FOOT_FRAMES

  def _releasing(self, pedal):
    self.pedal = (self.pedal + [pedal])[-PEDAL_WINDOW:]
    if len(self.pedal) <= PEDAL_FALL_FRAMES:
      return False
    peak = max(self.pedal)
    return peak >= PEDAL_FROM and pedal < PEDAL_LEFT * peak and pedal < self.pedal[-1 - PEDAL_FALL_FRAMES] - 0.3

  def _steady(self, frame, v, band):
    if self.steady_speed is None or abs(v - self.steady_speed) > band:
      self.steady_speed, self.steady_from = v, frame
    return frame - self.steady_from >= STEADY_FRAMES

  def _result(self, frame, cruise_on, foot, v):
    """Did the car take the set? Counted, and logged once per release."""
    if self.arm_pending and (cruise_on or frame - self.arm_frame > LAND_FRAMES):
      self.arm_pending = False
      if foot:
        self.refused = 0 if cruise_on else self.refused + 1
        carlog.warning("cruise handover: set with the pedal down %s after %d ms at %.1f",
                       "taken" if cruise_on else "NOT taken", (frame - self.arm_frame) * 10, v)
    if not foot and not self.reported and (cruise_on or frame - self.lift_frame > LIFT_WINDOW):
      self.reported = True
      if cruise_on:
        carlog.warning("cruise handover: cruise on %d ms after the pedal was up, %.1f then, %.1f now",
                       (frame - self.lift_frame) * 10, self.lift_speed, v)
      else:
        carlog.warning("cruise handover: cruise stayed off, slowing for %s", ("nothing", "a stop", "a car")[self.slowing_for])

  def update(self, frame, *, may_return, foot, pedal, cruise_state, v, v_ms, a_ego, set_speed, max_speed, min_speed,
             units, stop_ahead, targets, cancel_allowed):
    """may_return: cruise is off by us or for a stop, and comes back by itself.

    foot: the accelerator is pressed. pedal: how far, percent.
    """
    self.arm = self.disarm = self.ready = False
    self._look(v_ms, a_ego, stop_ahead, targets)
    cruise_on = cruise_state in ("ENABLED", "OVERRIDE")
    if foot:
      self.foot_frames += 1
      if self.foot_frames >= FOOT_FRAMES:
        self.reported = False
      self.lift_frame, self.lift_speed, self.lift_tries = frame, v, 0
    elif frame - self.lift_frame > LIFT_WINDOW:
      self.foot_frames = self.message_frames = 0
    self._result(frame, cruise_on, foot, v)
    releasing = self._releasing(pedal if foot else 0.0)
    steady = self._steady(frame, v, STEADY_BAND.get(units, STEADY_BAND["MPH"]))
    lifted = not foot and frame - self.lift_frame <= LIFT_WINDOW and self.foot_frames >= FOOT_FRAMES
    if max_speed is None or self.foot_frames < FOOT_FRAMES or not (foot or lifted):
      self.blocked_frames = 0
      return
    blocked = self.slowing_for != NOTHING
    self.blocked_frames = self.blocked_frames + 1 if blocked else 0

    if cruise_state == "OVERRIDE" and foot:
      left_behind = (set_speed is not None and v - set_speed > STALE.get(units, STALE["MPH"]) and
                     v <= max_speed + OVER_MAX.get(units, OVER_MAX["MPH"]) and not releasing)
      if ((left_behind or self.blocked_frames >= BLOCKED_FRAMES) and cancel_allowed and
          frame - max(self.arm_frame, self.disarm_frame) > LAND_FRAMES):
        self.disarm = True
        self.disarm_frame = frame
      return
    if cruise_on or not may_return or v <= min_speed:
      return

    landed = frame - self.disarm_frame > LAND_FRAMES // 2  # our cancel is through
    if not blocked:
      if lifted:
        want = self.lift_tries < LIFT_TRIES and frame - self.arm_frame >= LIFT_REPEAT_FRAMES
        self.lift_tries += want
      elif self.refused >= REFUSED_LIMIT:
        want = False
      elif releasing:
        want = a_ego > SLOWING and frame - self.arm_frame >= LIFT_REPEAT_FRAMES
      else:
        want = steady and self.foot_frames >= STEADY_FRAMES and a_ego > SLOWING and frame - self.arm_frame >= REARM_FRAMES
      if want and landed:
        self.arm = True
        self.arm_frame = frame
        self.arm_pending = True
    if foot and not blocked and self.message_frames < MESSAGE_FRAMES:
      self.message_frames += 1
      self.ready = True
