"""Will regen alone slow the car in time?

Following has no brakes: tapping cruise down gives a little slowing, cancelling
it gives full regen, and the driver has to do the rest. The planner's request
says how it would like to slow, with room to spare, so "less than requested" is
not the same as "will not stop in time". This looks ahead instead: where are the
cars ahead and the stop the model plans, and where will this car be if it slows
as cruise does, or as lifting off does?

Regen is measured while cruise is off and scaled along a curve that fades
towards zero, because steady slowing at 15 mph does not prove the rest. Until it
has been measured it counts for less. None of this is braking: the last few mph
are always the driver's.
"""
import math

DT = 0.01               # 100 Hz
EVERY_FRAMES = 5        # the planner runs at 20 Hz
STEP = 0.2              # s, look-ahead step
HORIZON = 14.0          # s

# Slowing with the foot off, m/s^2: about 50 kW in 2200 kg (not measured), a
# torque limit, and a fade at low speed (assumed, see docs-nap/engagement.md).
REGEN_W_PER_KG = 50e3 / 2200
REGEN_BP = (0.0, 2.0, 5.0, 9.0)
REGEN_MAX = (0.0, 0.2, 0.7, 1.5)
# Measured slowing divided by that curve. A cold or full battery, or regen set to
# Low, gives much less, and so does a downhill.
SCALE_UNKNOWN = 0.7
SCALE_RANGE = (0.1, 1.15)
SCALE_FILTER_S = 0.4
SCALE_MIN_SPEED = 3.0   # m/s, below this the curve says too little
LEARN_AFTER = 80        # frames without cruise: regen needs a moment to build up
# Below about 20 mph cruise has just gone off and regen builds up: with this much more
# time in hand the alarm waits for the measurement.
TRY_FRAMES = 250
TRY_SPEED = 9.0         # m/s
TRY_MARGIN_S = 2.0
CRUISE_ACCEL = 0.5      # what tapping cruise down gives, at most about 0.65
CRUISE_MIN = 8.0        # m/s, stock cruise ends below about 18 mph
LAG_S = 0.6             # until more regen is there after a cancel

# Cruise goes off while this share of the regen would still do: enough in hand, but
# not so early that the car creeps along far behind.
USE_SHARE = 0.75

# In time: this gap is left, more when faster, until walking pace.
GAP_LEFT = 2.0          # m
GAP_LEFT_S = 0.3        # s
WALKING = 2.0           # m/s
# If regen ended now, could the driver still do it?
REACTION_S = 1.5
DRIVER_BRAKE = 3.5      # m/s^2, firm, not all there is
LATE_MIN_SPEED = 1.0    # m/s
LATE_GAP = 2.0          # m
LATE_HOLD_FRAMES = 50   # the distance wanders, the alarm must not
# Closer than this to a moving car nothing can be promised: it may brake any moment.
MIN_HEADWAY_S = 1.0
MOVING = 3.0            # m/s
# A car that brakes this hard is expected to go on until it stands.
KEEPS_BRAKING = -1.5    # m/s^2
KEEPS_BRAKING_FRAMES = 50
# A car just seen: its estimated acceleration starts out rough, -3 m/s^2 for a second
# with its speed steady. Until this old it counts as far as its speed really falls.
FRESH_FRAMES = 200
FRESH_WINDOW = 50       # frames its speed is compared over
FRESH_MARGIN = 0.7      # m/s^2
SAME_CAR = (8.0, 2.5)   # m, m/s: a bigger jump is another car
DISTANCE_TRUST = 0.95   # the camera's distance wanders by several percent
MEMORY_FRAMES = 150     # a lead the camera loses is kept this long, moving on as it was

# What it takes. UNKNOWN: nothing seen to stop for. REGEN_LATER: cruise alone will not
# do, but full regen has time.
UNKNOWN, CRUISE, REGEN_LATER, REGEN, BRAKE = range(5)
WORSE_FRAMES = 10       # 0.1 s before believing it takes more
BETTER_FRAMES = 40      # 0.4 s before believing it takes less


def regen_accel(v):
  """Slowing with the foot off at this speed, positive."""
  peak = REGEN_MAX[-1]
  for x0, x1, y0, y1 in zip(REGEN_BP, REGEN_BP[1:], REGEN_MAX, REGEN_MAX[1:], strict=False):
    if v < x1:
      peak = y0 + (y1 - y0) * (v - x0) / (x1 - x0)
      break
  return min(peak, REGEN_W_PER_KG / max(v, 1.0)) + 0.06 + 0.00025 * v * v


def is_planned_stop(target):
  """A stop that only the model plans, as stop_targets.py writes it. A car ahead always has a time constant."""
  _, speed, accel, tau = target
  return speed == 0.0 and accel == 0.0 and tau == 0.0


class RegenStop:
  def __init__(self, remember_plan=True):
    self.remember_plan = remember_plan  # False: a stop that the model no longer plans is gone at once
    self.scale = SCALE_UNKNOWN
    self.short_gap = False  # the driver chose to follow closer than 2 s
    self.reset()

  def reset(self):
    self.level = UNKNOWN
    self.only_planned = False  # nothing but a stop that the model plans asks for more than cruise gives
    self.late_frame = -10**9
    self.late = False        # even the driver's brake is only just enough
    self.trying = False      # regen is being measured, and there is time for that
    self.tight = False       # very close behind a moving car
    self.slow_ahead = False  # what is ahead stands, or is slower than cruise can go
    self.finish = False      # regen is about to run out before the car stands
    self.targets = []
    self.seen_frame = -10**9
    self.frame = 0
    self.off_frames = 0
    self.braking_frames = 0
    self.speeds = []         # of the nearest car since it was first seen
    self.nearest = 0.0
    self.new_level = UNKNOWN
    self.new_frames = 0

  def learn(self, v, a_ego, coasting):
    """a_ego while nothing but regen slows the car."""
    self.off_frames = self.off_frames + 1 if coasting else 0
    if self.off_frames > LEARN_AFTER and v > SCALE_MIN_SPEED:
      scale = min(SCALE_RANGE[1], max(SCALE_RANGE[0], -a_ego / regen_accel(v)))
      self.scale += (scale - self.scale) * DT / (SCALE_FILTER_S + DT)

  def _settle(self, targets):
    gap, vl = min((t[0], t[1]) for t in targets)
    if not self.speeds or abs(gap - self.nearest) > SAME_CAR[0] or abs(vl - self.speeds[-1]) > SAME_CAR[1]:
      self.speeds = []
    self.nearest = gap
    if len(self.speeds) >= FRESH_FRAMES:
      self.speeds[-1] = vl
      return targets
    self.speeds.append(vl)
    ago = min(FRESH_WINDOW, len(self.speeds) - 1)
    falls = (vl - self.speeds[-1 - ago]) / (FRESH_WINDOW * DT)
    least = min(falls, 0.0) - FRESH_MARGIN
    return [(g, v, max(al, least) if g - gap < SAME_CAR[0] else al, tau) for g, v, al, tau in targets]

  def _in_time(self, v, a_ego, target, slowing, lag):
    """Does slowing(v) keep enough gap to this target?"""
    gap, vl, al, tau = target
    x = t = 0.0
    while t < HORIZON:
      if gap - x < GAP_LEFT + GAP_LEFT_S * v:
        return False
      if v <= WALKING or (v <= vl and al >= 0):
        return True
      a = min(max(-a_ego, 0.0), slowing(v)) if t < lag else slowing(v)
      v_next = max(0.0, v - a * STEP)
      vl_next = max(0.0, vl + al * math.exp(-tau * t * t / 2) * STEP)
      x += (v + v_next) / 2 * STEP
      gap += (vl + vl_next) / 2 * STEP
      v, vl = v_next, vl_next
      t += STEP
    return True

  @staticmethod
  def _late(v, target, reaction=REACTION_S):
    """Would the driver's brake, after a reaction, only just do it?"""
    gap, vl, al, tau = target
    # the car ahead goes on slowing as it does now
    stop_l = vl * vl / (2 * -al) if al < -0.3 else None
    if stop_l is not None:
      return v * reaction + v * v / (2 * DRIVER_BRAKE) > gap + stop_l - LATE_GAP
    dv = max(0.0, v - vl)
    return dv * reaction + dv * dv / (2 * DRIVER_BRAKE) > gap - LATE_GAP - 0.2 * vl

  def _assess(self, v, a_ego, cruise_works, targets):
    def all_in_time(slowing, lag=LAG_S):
      return all(self._in_time(v, a_ego, t, slowing, lag) for t in targets)

    if not targets:
      return UNKNOWN
    if not all_in_time(lambda speed: self.scale * regen_accel(speed)):
      return BRAKE
    if cruise_works and all_in_time(lambda speed: CRUISE_ACCEL, 2 * LAG_S):
      return CRUISE
    return REGEN_LATER if all_in_time(lambda speed: USE_SHARE * self.scale * regen_accel(speed)) else REGEN

  def _flags(self, v):
    if v > LATE_MIN_SPEED and any(self._late(v, t) for t in self.targets):
      self.late_frame = self.frame
    self.late = self.frame - self.late_frame < LATE_HOLD_FRAMES
    self.trying = (0 < self.off_frames < TRY_FRAMES and v < TRY_SPEED and len(self.targets) > 0 and
                   not any(self._late(v, t, REACTION_S + TRY_MARGIN_S) for t in self.targets))
    self.tight = any(vl > MOVING and gap < MIN_HEADWAY_S * v for gap, vl, _, _ in self.targets)
    self.slow_ahead = any(vl < CRUISE_MIN for _, vl, _, _ in self.targets)
    # Something that stands, and regen that fades within about 2 s
    stands = any(vl < 1.0 and gap < v * v / (2 * 0.3) + 10.0 for gap, vl, _, _ in self.targets)
    self.finish = stands and 0.5 < v < 5.0

  def update(self, v, a_ego, targets, coasting, cruise_works):
    """targets: (gap m, speed m/s, acceleration m/s^2, its time constant) of what is ahead."""
    self.frame += 1
    self.learn(v, a_ego, coasting)
    if targets:
      targets = self._settle(targets)
      self.braking_frames = self.braking_frames + 1 if any(al < KEEPS_BRAKING for _, _, al, _ in targets) else 0
      goes_on = self.braking_frames >= KEEPS_BRAKING_FRAMES
      self.targets = [(gap * DISTANCE_TRUST, max(vl, 0.0), al, 0.0 if goes_on and al < KEEPS_BRAKING else tau)
                      for gap, vl, al, tau in targets]
      self.seen_frame = self.frame
    elif self.frame - self.seen_frame > MEMORY_FRAMES or not self.remember_plan and all(map(is_planned_stop, self.targets)):
      self.targets = []
      self.speeds = []
    else:  # not seen just now: it goes on as it was
      self.targets = [(gap + (vl - v) * DT, vl, al, tau) for gap, vl, al, tau in self.targets]
    self._flags(v)
    first = self.level == UNKNOWN and self.targets  # an answer at once, or the alarm sounds for a moment
    if self.frame % EVERY_FRAMES and not first:
      return self.level

    level = self._assess(v, a_ego, cruise_works, self.targets)
    cars = [t for t in self.targets if not is_planned_stop(t)]
    self.only_planned = level >= REGEN and len(cars) < len(self.targets) and self._assess(v, a_ego, cruise_works, cars) < REGEN
    if level != self.new_level:
      self.new_level, self.new_frames = level, 0
    self.new_frames += EVERY_FRAMES
    worse = level > self.level or level == UNKNOWN
    if level == self.level or self.level == UNKNOWN or self.new_frames >= (WORSE_FRAMES if worse else BETTER_FRAMES):
      self.level = level
    # With a chosen gap under 2 s, less than MIN_HEADWAY_S behind and regen not enough: waiting until even the driver's
    # brake is only just enough left 1 s when traffic slowed from 65 to 40 (simulated, 2026-12-27). So it is late at once.
    if self.short_gap and self.tight and self.level == BRAKE:
      self.late_frame = self.frame
      self.late = True
    return self.level
