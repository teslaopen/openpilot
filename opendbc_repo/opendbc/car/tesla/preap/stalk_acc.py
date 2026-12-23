"""Stalk-emulated adaptive cruise for pre-AP without a comma Pedal.

The car has no friction-brake actuator openpilot can command and no stock
adaptive cruise. What it does have is dumb stock cruise whose set speed the
driver changes with stalk up/down, and NAP already spoofs that stalk
(0x45 STW_ACTN_RQ) to engage/cancel stock cruise. This controller closes
the loop the way a driver would: the longitudinal planner (vision/radar
lead, capped at the driver-set maximum) asks for an acceleration, and we
tap cruise down/up one unit at a time until the stock set speed matches
where the planner wants the car.

Safety shape:
- One-unit steps only (never the 5-unit second detent), rate limited.
- Never steps the set speed above the driver-set maximum.
- Never steps below the stock-cruise minimum; below that the driver must
  brake. Regen/dumb-cruise decel only -- no friction brake claim.
- Readback-verified: if DI_cruiseSet does not move after steps, stepping
  pauses instead of running away against a cruise that is not listening.
- Driver stalk input, gas, brake, cancel, or cruise not ENABLED all stop
  stepping immediately. Panda independently bounds the same messages.
- Hard slowdown: set-speed steps are slow and stop at the cruise minimum, so
  when the planner keeps asking for more than the car delivers, stock cruise
  is cancelled once. That gives the same regen as lifting off the accelerator,
  which is limited, fades at low speed and is weak on a cold or full battery.
  Once the planner no longer asks for slowing, cruise is switched back on (see
  RESUME_*), unless the driver braked or used the stalk in the meantime.
"""
import math

# STW_ACTN_RQ SpdCtrlLvr_Stat values (values.py CruiseButtons); duplicated
# here so this pure module stays importable without the full car stack.
DT = 0.01        # 100 Hz
DECEL_SET = 32   # DN_1ST, one unit down
RES_ACCEL = 16   # UP_1ST, one unit up

# Stock cruise will not hold below roughly this speed; stepping the set
# speed under it just drops cruise. Units are the car's display units.
MIN_SET_SPEED = {"MPH": 18.0, "KPH": 29.0}
# Seconds of planner accel projected into a desired set-speed offset.
# Measured from the cluster in a highway video: with the set speed 2 to 3 mph
# away stock cruise already changes speed at 0.65 m/s^2, about 0.3 m/s^2 per
# mph. The offset must ask for what the planner wants and no more: at 3 to 4 s
# the car did more than twice that, and with the camera seeing the lead's speed
# about a second late it surged 57-65 mph every 14 s behind a steady truck.
ACCEL_PROJECTION_S = 1.5
# Then correct for what the car really does, so a cruise that pulls harder or
# softer than measured still ends up near the request.
ACCEL_ERROR_S = 1.5
A_EGO_FILTER_S = 0.5
# Slowing down is never softened: from 0 to FIRM_DECEL this blends into aiming
# further ahead, which slows early. Only one direction pulls hard, so the car
# still settles.
ACCEL_PROJECTION_FIRM_S = 3.5
FIRM_DECEL = -0.35
FIRM_START = -0.15
# A smaller request that lasts is a real slowdown too, not a shaky camera.
FIRM_LAST_S = 1.5
FIRM_LAST = (-0.17, -0.3)
# Only while the car slows by less than asked for: once it does, aiming ahead
# overshoots (72 to 61 mph behind a 67 mph truck in the video). m/s^2 more than asked
FIRM_DELIVERED = (0.25, 0.05)
# The set speed never runs further than this ahead of the car.
MAX_LEAD_UP = {"MPH": 4.0, "KPH": 6.5}
# Deadband in display units before a step is worth sending. Wider while little
# is asked, so camera noise does not move the set speed back and forth, but not
# for the last step up: the driver's own speed must be reached.
STEP_DEADBAND = 0.8
STEP_DEADBAND_CALM = 1.2
CALM_ACCEL = 0.1
# Minimum frames (100 Hz) between steps.
DOWN_INTERVAL_FRAMES = 50      # 0.5 s per 1-unit down step
# Hard planner decel. TX goes out in 100 ms slots, so 25 frames came out as
# 200 or 300 ms and the panda refused the ones under its 200 ms limit.
DOWN_FAST_INTERVAL_FRAMES = 30  # 0.3 s
# Up steps gain about 1 mph per second: speeding up can wait, and a lead the
# camera loses for a moment must not make the car surge.
UP_INTERVAL_FRAMES = {"MPH": 100, "KPH": 60}
# Steady following: change the set speed by one, watch what it does, then decide
# again. The wait is 5 s while little is asked and shrinks to the intervals above
# as more is asked for a while (CALM_FILTER_S), so a shaky camera does not become
# a run of taps but a real slowdown still gets one.
CALM_FILTER_S = 1.0
CALM_WAIT_S = 5.0
CALM_DOWN = (0.12, 0.45)       # m/s^2: full wait, no wait
CALM_UP = (0.15, 0.5)
UNDO_MARGIN = 0.5  # mph or km/h: a step back towards the car's own speed need not wait
# If this many steps produce no DI_cruiseSet movement, pause this long.
UNANSWERED_STEP_LIMIT = 4
UNANSWERED_PAUSE_FRAMES = 500  # 5 s
# Brake-now alert: planner wants harder decel than this and stalk
# following cannot deliver it (set speed already at the stock-cruise
# floor, or readback dead/unanswered). Regen only -- driver must brake.
BRAKE_NOW_ACCEL = -1.0
BRAKE_NOW_CLEAR_ACCEL = -0.5
# Wider brake-now (audit 1f): planner wants much harder decel than the
# car is achieving, sustained. Tuneable constants, not car signals.
BRAKE_NOW_GAP_ACCEL = -0.7
BRAKE_NOW_GAP_FRAMES = 50  # 0.5 s at 100 Hz
# The wanted slowdown is being delivered again: this close, for this long.
BRAKE_NOW_DELIVERED_ACCEL = -0.3
BRAKE_NOW_DELIVERED_FRAMES = 30  # 0.3 s
# Hard slowdown: cancel stock cruise for full regen. The car must be missing
# the request by this much, so nothing happens while steps are doing the job.
REGEN_DROP_SHORTFALL = 0.3
# Either a hard request, for 6 planner frames so that a one-frame spike never
# does it. In
# simulation a car cutting in 30 m ahead at the same speed asks for up to -1.4.
REGEN_DROP_ACCEL = -1.5
REGEN_DROP_FRAMES = 30         # 0.3 s
# Or steps cannot slow the car any more (set speed at the cruise minimum,
# as when rolling up to a light, or steps unanswered).
REGEN_DROP_STUCK_ACCEL = -0.5
REGEN_DROP_STUCK_FRAMES = 50   # 0.5 s
# Or cruise holds regen back: told to slow a lot (set speed well below the car's
# speed) it gives less than is wanted and less than lifting off would, and the
# request is not easing. After a car cuts in at the same speed the request eases
# within about 2 s, so that does not switch cruise off.
REGEN_DROP_LIMIT_ACCEL = -0.8
REGEN_DROP_LIMIT_FRAMES = 150  # 1.5 s
REGEN_DROP_LIMIT_BELOW = {"MPH": 4.0, "KPH": 6.5}
REGEN_DROP_EASING_S = 0.5
REGEN_DROP_EASING_ACCEL = 0.02
# Lifting off gives about 50 kW (a figure from the project's lead engineer, not measured
# here) in a 2200 kg car, plus drag.
FULL_REGEN_W_PER_KG = 50e3 / 2200
FULL_REGEN_MAX = 1.5
FULL_REGEN_MARGIN = 0.85
# Cancel again if cruise ignores it. Longer than 1 s: the panda opens its
# own-cancel echo window at most once per second, and an echo outside that
# window would count as the driver's cancel and drop steering.
CANCEL_RETRY_FRAMES = 120
CANCEL_MAX_TRIES = 5
# Regen fades below about this speed: once cruise is cancelled, warn right
# away instead of waiting for the slowdown to go missing.
REGEN_FADE_SPEED = {"MPH": 20.0, "KPH": 32.0}
# Afterwards cruise is switched back on by itself, at the car's speed, and then
# steps up to the driver's maximum. It used to stay off until a double pull, so
# after a lane change away from a slow car the car just kept slowing.
RESUME_ACCEL = 0.05          # the planner wants no more slowing than this
RESUME_FRAMES = 100          # for 1 s
RESUME_RETRY_FRAMES = 300
RESUME_MAX_TRIES = 3
RESUME_GIVE_UP_FRAMES = 6000 # 60 s after the cancel it is the driver's again
# Set speed this far below the car's own speed: go back up quickly. That only
# ends slowing nobody wants any more, it does not speed the car up.
CATCH_UP_BELOW = {"MPH": 1.5, "KPH": 2.5}
UP_CATCH_UP_FRAMES = 30        # 0.3 s
# Driver stalk input wins: no stepping for this long after a real press.
DRIVER_STALK_PAUSE_FRAMES = 300  # 3 s


class StalkACC:
  """Pure step-decision state machine. One update per carcontroller frame."""

  def __init__(self):
    self.last_step_frame = -10**9
    self.last_direction = 0
    self.unanswered_steps = 0
    self.pause_until_frame = -1
    self.driver_pause_until_frame = -1
    self.expected_set = None  # display units, after our steps
    self.last_seen_set = None
    self.brake_now = False
    self.brake_gap_frames = 0
    self.brake_ok_frames = 0
    self.a_ego_filtered = None  # what the car is really doing, m/s^2
    self.accel_calm = 0.0       # the request without its short spikes
    self.accel_last = 0.0       # the request as it has lasted
    # Hard slowdown (see REGEN_DROP_*)
    self.regen_drop = False      # we cancelled cruise and the driver has not taken over yet
    self.cancel_request = False  # one frame: send a stalk cancel
    self.drop_seen = False       # cruise has left ENABLED since our cancel
    self.hard_frames = 0
    self.stuck_frames = 0
    self.limit_frames = 0
    self.accel_slow = 0.0        # the request, 0.5 s late
    self.cancel_frame = -10**9
    self.cancel_tries = 0
    self.resume_request = False  # one frame: switch cruise back on
    self.resume_frames = 0
    self.resume_tries = 0
    self.resume_frame = -10**9

  def note_driver_stalk(self, frame):
    self.driver_pause_until_frame = frame + DRIVER_STALK_PAUSE_FRAMES
    self.expected_set = None
    self.unanswered_steps = 0
    self._clear_drop()

  def _clear_drop(self):
    self.regen_drop = False
    self.drop_seen = False
    self.hard_frames = 0
    self.stuck_frames = 0
    self.limit_frames = 0
    self.brake_gap_frames = 0
    self.cancel_tries = 0
    self.resume_frames = 0
    self.resume_tries = 0

  def _request_cancel(self, frame, cancel_allowed):
    if cancel_allowed and self.cancel_tries < CANCEL_MAX_TRIES and frame - self.cancel_frame >= CANCEL_RETRY_FRAMES:
      self.cancel_request = True
      self.cancel_frame = frame
      self.cancel_tries += 1
      self.regen_drop = True

  def _update_gap(self, accel, a_ego):
    # Only while slowing down is wanted: a car that merely accelerates faster
    # than planned (cruise just switched on) also has a large gap.
    known = a_ego is not None and math.isfinite(a_ego)
    missing = known and accel < BRAKE_NOW_CLEAR_ACCEL and (accel - a_ego) < BRAKE_NOW_GAP_ACCEL
    self.brake_gap_frames = self.brake_gap_frames + 1 if missing else 0
    delivered = known and (accel - a_ego) > BRAKE_NOW_DELIVERED_ACCEL
    self.brake_ok_frames = self.brake_ok_frames + 1 if delivered else 0

  def _cruise_holds_back(self, accel, a_ego, v_ego_units, set_speed_units, speed_units):
    told = v_ego_units - set_speed_units >= REGEN_DROP_LIMIT_BELOW.get(speed_units, REGEN_DROP_LIMIT_BELOW["MPH"])
    easing = accel > self.accel_slow + REGEN_DROP_EASING_ACCEL
    v = max(v_ego_units / (2.23694 if speed_units == "MPH" else 3.6), 1.0)
    full_regen = min(FULL_REGEN_W_PER_KG / v, FULL_REGEN_MAX) + 0.06 + 0.00025 * v * v
    return told and not easing and a_ego > -FULL_REGEN_MARGIN * full_regen

  def _update_a_ego(self, a_ego):
    if a_ego is None or not math.isfinite(a_ego):
      self.a_ego_filtered = None
    elif self.a_ego_filtered is None:
      self.a_ego_filtered = a_ego
    else:
      self.a_ego_filtered += (a_ego - self.a_ego_filtered) * DT / (A_EGO_FILTER_S + DT)

  def _desired_set(self, accel, v_ego_units, speed_units):
    """The set speed that makes stock cruise do what the planner asks."""
    to_units = 2.23694 if speed_units == "MPH" else 3.6
    offset = accel * ACCEL_PROJECTION_S
    if self.a_ego_filtered is not None:
      offset += (accel - self.a_ego_filtered) * ACCEL_ERROR_S
    if accel < 0:
      firm = self._firm(accel)
      if self.a_ego_filtered is not None:
        over = accel - self.a_ego_filtered
        firm *= min(1.0, max(0.0, (FIRM_DELIVERED[0] - over) / (FIRM_DELIVERED[0] - FIRM_DELIVERED[1])))
      offset = min(offset, offset * (1 - firm) + accel * ACCEL_PROJECTION_FIRM_S * firm)
    return v_ego_units + min(offset * to_units, MAX_LEAD_UP.get(speed_units, MAX_LEAD_UP["MPH"]))

  def _firm(self, accel):
    now = (accel - FIRM_START) / (FIRM_DECEL - FIRM_START)
    lasting = (self.accel_last - FIRM_LAST[0]) / (FIRM_LAST[1] - FIRM_LAST[0]) if accel < 0 else 0.0
    return min(1.0, max(0.0, now, lasting))

  def _wait_frames(self, accel, direction, shortest, ahead):
    """Frames to watch the last step before the next one. ahead: set speed minus car speed."""
    if ahead * direction < -UNDO_MARGIN:
      return shortest
    strength = -min(self.accel_calm, 0.0) if direction < 0 else max(self.accel_calm, 0.0)
    lo, hi = CALM_DOWN if direction < 0 else CALM_UP
    calm = min(1.0, max(0.0, (hi - strength) / (hi - lo)))
    if direction < 0:
      calm = min(calm, 1.0 - self._firm(accel))
    return shortest + calm * (CALM_WAIT_S / DT - shortest)

  def _update_brake_now(self, accel, stuck):
    if accel < BRAKE_NOW_ACCEL and stuck:
      self.brake_now = True
    elif self.brake_gap_frames >= BRAKE_NOW_GAP_FRAMES:
      self.brake_now = True
    elif accel > BRAKE_NOW_CLEAR_ACCEL or self.brake_ok_frames >= BRAKE_NOW_DELIVERED_FRAMES:
      self.brake_now = False

  def _after_drop(self, accel, a_ego, v_ego_units, speed_units):
    """Cruise is cancelled, or about to be: only the warning is left to do."""
    if not all(math.isfinite(x) for x in (accel, v_ego_units)):
      return
    self._update_gap(accel, a_ego)
    self._update_brake_now(accel, False)
    if accel < BRAKE_NOW_CLEAR_ACCEL and v_ego_units <= REGEN_FADE_SPEED.get(speed_units, REGEN_FADE_SPEED["MPH"]):
      self.brake_now = True

  def _update_resume(self, frame, accel, v_ego_units, max_speed_units, speed_units):
    wanted = (accel >= RESUME_ACCEL and not self.brake_now and max_speed_units is not None and
              v_ego_units > REGEN_FADE_SPEED.get(speed_units, REGEN_FADE_SPEED["MPH"]))
    self.resume_frames = self.resume_frames + 1 if wanted else 0
    if (self.resume_frames >= RESUME_FRAMES and self.resume_tries < RESUME_MAX_TRIES and
        frame - self.resume_frame >= RESUME_RETRY_FRAMES):
      self.resume_request = True
      self.resume_frame = frame
      self.resume_tries += 1
      self.accel_calm = self.accel_last = accel

  def reset(self):
    self.__init__()

  def update(self, *, frame, active, accel, v_ego_units, set_speed_units,
             max_speed_units, speed_units, di_cruise_state,
             gas_pressed, brake_pressed, a_ego=None, cancel_allowed=True, hold_steps=False):
    """Return a CruiseButtons value to spoof this frame, or None.

    Also sets cancel_request (send one stalk cancel this frame),
    resume_request (switch cruise back on), regen_drop and brake_now.

    Speeds are in display units (mph or kph per speed_units).
    active: planner longitudinal is live (longActive + engaged).
    accel: planner/PID accel request, m/s^2.
    set_speed_units: DI_cruiseSet readback, or None if unknown.
    max_speed_units: driver-set maximum (vCruise), never exceeded.
    cancel_allowed: False shortly after any other spoofed cancel.
    hold_steps: cruise is being switched on, no steps yet.
    """
    self.cancel_request = False
    self.resume_request = False
    if self.regen_drop and self.drop_seen and frame - self.cancel_frame > RESUME_GIVE_UP_FRAMES:
      self._clear_drop()
    # The accelerator only pauses this: letting go of it brings cruise back.
    if active and gas_pressed and not brake_pressed and self.regen_drop and di_cruise_state != "ENABLED":
      self.drop_seen = True
      self.brake_now = False
      self.brake_gap_frames = 0
      self.resume_frames = 0
      return None
    if not active or gas_pressed or brake_pressed or (di_cruise_state != "ENABLED" and not self.regen_drop):
      self.expected_set = None
      self.unanswered_steps = 0
      self.brake_now = False
      self._clear_drop()
      return None
    if self.regen_drop:
      if di_cruise_state != "ENABLED":
        self.drop_seen = True
      elif self.drop_seen:
        # Cruise is back on: we resumed it, or the driver did.
        self._clear_drop()
      if self.regen_drop:
        # No steps from here on: a step that lands on a cancelled cruise can
        # switch it back on.
        if not self.drop_seen:
          self._request_cancel(frame, cancel_allowed)
        self._after_drop(accel, a_ego, v_ego_units, speed_units)
        if self.drop_seen and math.isfinite(accel) and math.isfinite(v_ego_units):
          self._update_resume(frame, accel, v_ego_units, max_speed_units, speed_units)
        return None
    if set_speed_units is None or max_speed_units is None:
      # Following blind with hard decel demand: tell the driver to brake.
      self.brake_now = accel < BRAKE_NOW_ACCEL
      return None
    if not all(math.isfinite(x) for x in (accel, v_ego_units, set_speed_units, max_speed_units)):
      return None
    # Readback tracking: did the set speed move the way we stepped it?
    if self.last_seen_set is not None and set_speed_units != self.last_seen_set:
      self.unanswered_steps = 0
      self.expected_set = set_speed_units
    self.last_seen_set = set_speed_units

    min_set = MIN_SET_SPEED.get(speed_units, MIN_SET_SPEED["MPH"])
    # Brake-now: hard decel demanded but we cannot slow the car further --
    # set speed at the floor, or steps unanswered (readback dead, paused).
    # Computed before the pause return so it fires during the pause.
    readback_dead = frame < self.pause_until_frame or self.unanswered_steps >= UNANSWERED_STEP_LIMIT
    stuck = set_speed_units <= min_set + 0.01 or readback_dead
    self._update_gap(accel, a_ego)
    self._update_a_ego(a_ego)
    self.accel_last += (accel - self.accel_last) * DT / (FIRM_LAST_S + DT)
    self.accel_calm += (accel - self.accel_calm) * DT / (CALM_FILTER_S + DT)
    self._update_brake_now(accel, stuck)

    # Hard slowdown: cancel cruise for full regen.
    short = a_ego is not None and math.isfinite(a_ego) and (a_ego - accel) > REGEN_DROP_SHORTFALL
    self.hard_frames = self.hard_frames + 1 if short and accel <= REGEN_DROP_ACCEL else 0
    self.stuck_frames = self.stuck_frames + 1 if short and stuck and accel < REGEN_DROP_STUCK_ACCEL else 0
    held_back = short and accel <= REGEN_DROP_LIMIT_ACCEL and self._cruise_holds_back(accel, a_ego, v_ego_units, set_speed_units, speed_units)
    self.limit_frames = self.limit_frames + 1 if held_back else 0
    self.accel_slow += (accel - self.accel_slow) * DT / (REGEN_DROP_EASING_S + DT)
    if (self.hard_frames >= REGEN_DROP_FRAMES or self.stuck_frames >= REGEN_DROP_STUCK_FRAMES or
        self.limit_frames >= REGEN_DROP_LIMIT_FRAMES):
      self._request_cancel(frame, cancel_allowed)
      if self.regen_drop:
        return None

    if hold_steps or frame < self.pause_until_frame or frame < self.driver_pause_until_frame:
      return None
    # Where the planner wants the car, projected, capped at driver max and
    # floored at the stock-cruise minimum.
    desired = self._desired_set(accel, v_ego_units, speed_units)
    desired = max(min_set, min(desired, max_speed_units))
    last_step_up = accel > 0 and set_speed_units + 1.0 >= max_speed_units - 0.01
    deadband = STEP_DEADBAND_CALM if abs(accel) < CALM_ACCEL and not last_step_up else STEP_DEADBAND

    if desired <= set_speed_units - deadband and set_speed_units > min_set:
      direction = -1
      # step fast as well while the car is not slowing as much as wanted
      interval = DOWN_FAST_INTERVAL_FRAMES if accel < -1.0 or self.brake_gap_frames > 0 else DOWN_INTERVAL_FRAMES
    elif desired >= set_speed_units + deadband and set_speed_units < max_speed_units:
      direction = 1
      interval = UP_INTERVAL_FRAMES.get(speed_units, UP_INTERVAL_FRAMES["MPH"])
      if v_ego_units - set_speed_units > CATCH_UP_BELOW.get(speed_units, CATCH_UP_BELOW["MPH"]):
        interval = UP_CATCH_UP_FRAMES
    else:
      return None

    over_max = direction < 0 and set_speed_units > max_speed_units  # the driver just lowered it
    wait = interval if over_max else self._wait_frames(accel, direction, interval, set_speed_units - v_ego_units)
    if frame - self.last_step_frame < wait:
      return None

    # A step up must never take the set speed past the driver maximum.
    if direction > 0 and set_speed_units + 1.0 > max_speed_units + 0.01:
      return None

    if self.unanswered_steps >= UNANSWERED_STEP_LIMIT:
      self.pause_until_frame = frame + UNANSWERED_PAUSE_FRAMES
      self.unanswered_steps = 0
      self.expected_set = None
      return None

    self.last_step_frame = frame
    self.last_direction = direction
    self.unanswered_steps += 1
    self.expected_set = set_speed_units + direction
    return DECEL_SET if direction < 0 else RES_ACCEL
