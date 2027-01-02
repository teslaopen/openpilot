"""Stop and go for a car with a comma pedal box (NAPStopAndGo, off by default, asks for its warning).

What the hardware can do decides what this is. A pre-AP Model S has a vacuum brake booster: nothing
on its CAN buses applies the brakes. The pedal box reaches the motor only. So:
  - slowing down: regen, which fades away below about 5 mph
  - the last few mph, and standing: the driver's brake. A call for it comes in time
  - pulling away from 0: the pedal box

Without this the driver's brake ends speed control and every stop needs a new pull of the stalk, which takes
0 mph for the new maximum. With it the maximum is kept through the stop. The car pulls away once the driver's
foot is off the brake AND one of these says go:
  - the car ahead that was waited behind drives off
  - a tap on the accelerator
  - a pull of the stalk
Letting go of the brake alone never does. Nothing seen ahead is not a reason to go either: first at a light,
the driver says when.
"""
import math

from opendbc.car.tesla.preap import regen_stop
from opendbc.car.tesla.preap.regen_stop import RegenStop

STANDING = 0.3            # m/s
STANDING_FRAMES = 30      # 0.3 s, ESP_B can read 0 for a moment
ROLLED_OFF = 4.0          # m/s: faster than this with the brake off it is no longer that stop
STOP_MAX_FRAMES = 3000    # 30 s from the brake to standing, or it wasn't for a stop
KEEP_FRAMES = 60000       # 10 min, as following without a pedal box does
MIN_TARGET_KPH = 8.0      # a maximum from standing still says nothing

BRAKE_OFF_FRAMES = 30     # 0.3 s with the foot off the brake
ASKED_FRAMES = 500        # 5 s: a pull with the foot still on the brake counts this long after it

LEAD_GOES = 1.0           # m/s, the car ahead drives off
LEAD_GOES_FRAMES = 40     # 0.4 s, the camera's speed of a standing car wanders
LEAD_MIN_GAP = 4.0        # m, and there is room
LEAD_GONE_M = 1.5         # m more than while it stood
LEAD_WAITED_M = 20.0      # m: farther ahead it isn't the car that was waited behind
LEAD_WAITED_FRAMES = 50   # 0.5 s behind it
LEAD_STANDS = 0.7         # m/s
LEAD_MEMORY_FRAMES = 200  # seen lately, or it may have been another one

CALL_ROLLING = 0.3        # m/s
ROLLS_FREE = 1.0          # m/s, nobody has the car: it creeps or rolls down a hill
CALL_NEAR_M = 4.0         # m, the planner wants to stand 6 m behind


class StopGo:
  def __init__(self):
    self.watch = RegenStop()
    self.reset()

  def reset(self):
    self.target_kph = 0.0       # the maximum from before the brake, 0: nothing to come back to
    self._clear()
    self.prev_long = False
    self.prev_target = 0.0
    self.go = False             # this frame: speed control back on, with target_kph
    self.hold_off = False       # this frame: speed control off again, the brake is still on
    self.brake_now = False
    self.brake_soon = False
    self.watch.reset()

  def _clear(self):
    self.stood = False
    self.standing_frames = 0
    self.kept_frames = 0
    self.brake_off_frames = 0
    self.foot_tapped = False
    self.asked_frames = 0       # a pull of the stalk, still counting
    self.lead_stood_gap = None  # nearest the car ahead was while both stood
    self.lead_waited_frames = 0
    self.lead_goes_frames = 0
    self.lead_age = LEAD_MEMORY_FRAMES

  def _forget(self):
    self.target_kph = 0.0
    self._clear()

  @property
  def waiting(self):
    return self.target_kph > 0 and self.stood

  def _update_lead(self, v, targets):
    """Did the car that we stand behind drive off?"""
    if not targets:
      self.lead_age += 1
      self.lead_goes_frames = 0
      if self.lead_age >= LEAD_MEMORY_FRAMES:
        self.lead_stood_gap, self.lead_waited_frames = None, 0
      return False
    self.lead_age = 0
    gap, speed = min((t[0], t[1]) for t in targets)
    if v < STANDING and speed < LEAD_STANDS and gap < LEAD_WAITED_M:
      self.lead_waited_frames += 1
      self.lead_stood_gap = gap if self.lead_stood_gap is None else min(gap, self.lead_stood_gap)
    moved = (self.lead_waited_frames >= LEAD_WAITED_FRAMES and self.lead_stood_gap is not None and
             speed > LEAD_GOES and gap > max(LEAD_MIN_GAP, self.lead_stood_gap + LEAD_GONE_M))
    self.lead_goes_frames = self.lead_goes_frames + 1 if moved else 0
    return self.lead_goes_frames >= LEAD_GOES_FRAMES

  def _update_call(self, v, a_ego, active, brake, foot, targets):
    """Ask for the driver's brake: regen won't finish this, or the car rolls with nothing holding it."""
    self.brake_now = self.brake_soon = False
    if brake or foot or not active:
      self.watch.reset()
      return
    self.watch.update(v, a_ego, targets, False, False)
    near = any(gap < CALL_NEAR_M and speed < v for gap, speed, *_ in targets)
    free = self.waiting and not self.go and v > ROLLS_FREE
    if free or (v > CALL_ROLLING and near) or (self.watch.level == regen_stop.BRAKE and self.watch.late):
      self.brake_now = True
    elif self.watch.finish or self.watch.level == regen_stop.BRAKE or (self.waiting and v > CALL_ROLLING):
      self.brake_soon = True

  def update(self, *, on, engaged, long_on, target_kph, in_drive, brake, foot, v_ego, a_ego, targets):
    """engaged: openpilot steers. long_on: the pedal box has the speed. targets: see stop_targets.py."""
    self.go = self.hold_off = False
    if not on or not engaged or not in_drive or not math.isfinite(v_ego):
      self.reset()
      return
    targets = [t for t in targets if all(math.isfinite(x) for x in t)]

    if long_on:
      # A pull at the stop gives speed control with the present speed for a maximum: the kept one counts
      if not self.prev_long and self.waiting and brake:
        self.hold_off = True  # no power against the brake: it goes once the foot is off
        self.asked_frames = ASKED_FRAMES
        long_on = False
      elif not self.prev_long and self.waiting and target_kph < self.target_kph:
        self.go = True
      else:
        self._forget()
    elif self.prev_long and brake and self.prev_target >= MIN_TARGET_KPH:
      self._clear()
      self.target_kph = self.prev_target
    self.prev_long, self.prev_target = long_on, target_kph

    if self.target_kph > 0 and not self.go:
      self._wait(brake, foot, v_ego, targets)
    self._update_call(v_ego, a_ego, long_on or self.waiting, brake, foot, targets)

  def _wait(self, brake, foot, v, targets):
    self.kept_frames += 1
    self.asked_frames = max(0, self.asked_frames - 1)
    self.standing_frames = self.standing_frames + 1 if v < STANDING else 0
    self.brake_off_frames = 0 if brake else self.brake_off_frames + 1
    if self.standing_frames >= STANDING_FRAMES:
      self.stood = True
    if not self.stood:
      # Slowed down for something else. As without this setting, the driver pulls the stalk again
      if self.kept_frames > STOP_MAX_FRAMES or self.brake_off_frames > BRAKE_OFF_FRAMES:
        self._forget()
      return
    if self.kept_frames > KEEP_FRAMES:
      self._forget()
      return

    lead_left = self._update_lead(v, targets)
    if brake:
      self.foot_tapped = False  # a tap from before the brake says nothing any more
      return
    if foot:
      self.foot_tapped = True
      return
    if self.brake_off_frames < BRAKE_OFF_FRAMES:
      return
    if self.foot_tapped or self.asked_frames or lead_left:
      self.go = True
    elif v > ROLLED_OFF:
      self._forget()
