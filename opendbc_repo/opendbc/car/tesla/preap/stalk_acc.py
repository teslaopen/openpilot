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
from dataclasses import replace

from opendbc.car.tesla.preap import handover, regen_stop
from opendbc.car.tesla.preap.cruise_tune import CruiseTune, ease
from opendbc.car.tesla.preap.handover import Handover
from opendbc.car.tesla.preap.push_follow import PushFollow
from opendbc.car.tesla.preap.regen_stop import RegenStop
from opendbc.car.tesla.preap.regen_strength import RegenStrength

# STW_ACTN_RQ SpdCtrlLvr_Stat values (values.py CruiseButtons); duplicated
# here so this pure module stays importable without the full car stack.
DT = 0.01        # 100 Hz
DECEL_SET = 32   # DN_1ST, one unit down
DECEL_5 = 8      # DN_2ND, five units down (panda: 500 ms before and after one)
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
# These seconds are for a cruise that slows by 0.30 m/s^2 per mph. One that slows by less
# needs a set speed further down for the same slowdown.
REF_GAIN_DOWN = 0.30
REF_JERK_DOWN = 0.40
STRENGTH_LIMITS = (0.75, 2.0)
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
FIVE_INTERVAL_FRAMES = 60      # panda: 500 ms before and after a 5 unit step
# Hard planner decel. TX goes out in 100 ms slots, so 25 frames came out as
# 200 or 300 ms and the panda refused the ones under its 200 ms limit.
DOWN_FAST_INTERVAL_FRAMES = 30  # 0.3 s
# Up steps gain about 1 mph per second: speeding up can wait, and a lead the
# camera loses for a moment must not make the car surge.
UP_INTERVAL_FRAMES = 50
# The tune (cruise_tune.py) may make an ordinary slowdown softer, or start it gentler or
# quicker. The more the planner asks for the less that counts, and from the second number
# on (m/s^2) not at all: a real slowdown is never softer than standard, and nothing
# here goes into when the brake alarm comes.
REAL_DECEL = (-0.25, -0.45)
START_LIMITS = (0.65, 1.6)  # 77 to 31 frames between steps
UP_UNANSWERED_FRAMES = 100  # the panda waits this long too when the set speed has not moved
# Ordinary speed changes: hold, or change the speed smoothly, nothing in between.
# One tap pulls about 0.3 m/s^2 and that fades in 1.5 s, so taps 2 to 5 s apart
# are separate pushes. Here the next tap goes out while the last one still pulls:
# timed by the car's measured speed and acceleration, with the start and the end
# of the change shaped (CruiseTune.jerk_up, jerk_down). The numbers that describe
# the car are in cruise_tune.py.
MPH_TO_MS = 0.44704
KPH_TO_MPH = 0.621371
CALM_FILTER_S = 1.0     # the request without its short spikes
# The camera sees the lead's speed about this late, and the planner asks for
# about this much less per m/s that the car still has to change (1/s).
LEAD_SEEN_S = 1.0
LEAD_SPEED_GAIN = 0.45
# Holding: what a small request must add up to (m/s) before the speed changes.
# Noise averages out. 0.2 m/s^2 takes 7 s, 0.4 takes 2 s, a real slowdown (FIRM_*) none.
START_IGNORE = 0.14
START_DEBT = 0.45
START_FORGET_S = 4.0
MOVE_END = 0.04         # m/s^2 left of the request: done changing
MOVE_KEEP = 0.25        # a request this strong that lasts is not done, whatever the taps so far should do
LASTING_FILTER_S = 3.0
MOVE_ACCEL = 0.25       # slower than this the pull of one tap ends before the next
# m/s^2 at 35 and 55 mph. A lead the camera loses for a moment must not make the
# car surge on the highway; after a stoplight it may go up quicker. In simulation
# the car gives about 0.1 more than this.
MOVE_UP_MAX = (0.55, 0.38)
MOVE_UP_MAX_MPH = (35.0, 55.0)
# But a car ahead that is seen to pull away is no lost lead. With the highway number a car
# that sped up from 45 to 65 was 5.7 s ahead before the gap closed again (2.0 s chosen,
# simulated, 2026-12-27). So behind it the car may speed up as well as its cruise can,
# and starts sooner. m/s faster than this car: none of that, all of it.
PULLS_AWAY = (1.2, 2.6)
PULLS_AWAY_FILTER_S = 0.7      # its speed is rough too
PULLS_AWAY_SOON = 4.0          # times as soon
PULLS_AWAY_JERK = 2.5          # times as fast
# Holding the chosen gap (gap_lock.py): cruise gets the speed for it. A step goes out once that speed is this much
# (display units) from the set speed, and one back the other way only after a while.
LOCK_MARGIN = 0.8
LOCK_TURN_FRAMES = 80
CORRECT = 0.25          # share of the measured acceleration error to correct
AHEAD_LAG = 0.5         # share of lag_s to act ahead of
STEP_MARGIN = 0.6
# m/s^2 per mph. With more than this the pull of an ordinary change is less than one
# step away, and the car would never get back up to speed.
GAIN_UP_MOST = 0.36
FIRM_TAKES_OVER = 0.1
CATCH_UP_ACCEL = 0.05
# The car can keep a speed a little under its set speed: cruise goes by its own
# speedometer and openpilot by the wheels (ESP), and on a climb cruise may let some speed
# go. Steps are aimed from the car's speed, so without knowing this the gap looked like a
# pull that is still to come: asked for 55, a car that kept 2 mph less stayed at 53 from
# above, and from 45 its set speed went down. Seen while the car keeps its speed.
KEEPS_FRAMES = 250             # so long after the set speed last moved
KEEPS_ACCEL = 0.08             # m/s^2
KEEPS_FILTER_S = 1.5
KEEPS_MOST = {"MPH": 4.0, "KPH": 6.5}
KEEPS_LEAD = {"MPH": 2.0, "KPH": 3.2}    # the set speed goes no further than this past where the car would only keep its speed
KEEPS_IGNORE = {"MPH": 0.6, "KPH": 1.0}  # less than this is rounding, and nothing changes
# If this many steps produce no DI_cruiseSet movement, pause this long.
UNANSWERED_STEP_LIMIT = 4
UNANSWERED_PAUSE_FRAMES = 500  # 5 s
# Say so from then on until the set speed moves. Not for the last unit up to the maximum:
# there the panda may only see the maximum one lower.
UNANSWERED_SAY_UP = 2.0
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
# Or regen can still stop the car in time and cruise's own slowing can not
# (regen_stop.py). Then cruise goes off before the driver is asked to brake.
REGEN_FIRST_ACCEL = -0.5
REGEN_FIRST_SHORTFALL = 0.15   # cruise slows by this much less than asked
REGEN_FIRST_FRAMES = 20        # 0.2 s
REGEN_FIRST_MOVING_FRAMES = 60 # 0.6 s behind something that moves faster than about 18 mph
CANCEL_LAND_FRAMES = 80        # cruise still on this long after a cancel: do not count on regen
# The car switched cruise off by itself, as it does below its minimum or in a fault: the same
# watch goes on. A brake that shows up this much later was the driver after all.
CRUISE_LOST_FRAMES = 20
CRUISE_LOST_SPEED = {"MPH": 22.0, "KPH": 35.0}
BRAKE_SOON_FRAMES = 100        # regen measured for a moment before the calm cue
BRAKE_SOON_HOLD_FRAMES = 200   # one cue, not one for every wobble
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
# Lifting off slows about twice as hard as cruise, so waiting until no slowing at
# all was wanted left the car 4 mph too slow behind a car that had only slowed down.
RESUME_ACCEL = -0.15         # the planner wants no more slowing than this
RESUME_FRAMES = 60           # for 0.6 s
RESUME_RETRY_FRAMES = 300
RESUME_MAX_TRIES = 3
RESUMED_WITHIN_FRAMES = 200    # on again this soon after a request: that was us
RESUME_GIVE_UP_FRAMES = 6000 # 60 s after the cancel it is the driver's again
# Stoplights. The model plans a stop, at a light, a sign or behind stopped cars (it
# cannot tell which): cruise goes off early and steering stays on. The driver has
# to finish the stop, and that brake does not end this one: once the car drives
# faster than RESUME_STOP_SPEED again and the accelerator is released, cruise is set
# at the car's speed and goes back up to the driver's maximum.
STOP_FRAMES = 200              # 2 s of planned stop before cruise goes off for it
# A stop that only the model sees may be a mistake. Regen can wait this long for it, tapping
# down meanwhile: cruise used to go off after 0.2 s, and two mistakes of 1.2 s each took the
# car from 54 to 24 mph (simulated, 2026-12-25). A car ahead does not wait. Once it was sure
# it stays so for a while, because a real light flickers in the plan too.
# Counted while the plan shows the stop, not while it is only remembered.
STOP_SURE_FRAMES = 110         # 1.1 s, and the plan has lasted 0.45 s before its place is told
STOP_STAYS_SURE_FRAMES = 500   # 5 s
# The model plans as a driver with brakes would: roll on, then brake. Regen has to start much
# earlier, so what the way to the stop needs counts too, from the first moment on. It only taps
# cruise down, by at least what cruise gives. When that will not do, cruise goes off (REGEN_FIRST_*).
STOP_NEEDS = (-0.55, -0.9)     # m/s^2
STOP_NEEDS_MARGIN = 5.0        # m
# The same for a car that stands or creeps, once only full regen will do and the planner,
# which counts on brakes, does not ask yet.
SLOW_NEEDS_FRAMES = 60         # 0.6 s
STOP_CANCEL_ACCEL = -0.9       # more than cruise gives, less than lifting off gives
STOP_CANCEL_SLOW = -0.2        # below STOP_SLOW_SPEED cruise would soon end anyway
STOP_SLOW_SPEED = {"MPH": 25.0, "KPH": 40.0}
STOP_RECENT_FRAMES = 300       # the plan comes and goes: this long ago still counts
STOP_BRAKED_FRAMES = 1500      # the driver may brake up to 15 s before the model sees the stop
# Or it never does. The driver braked, and within 30 s the car is slower than cruise can go: a stop.
STOP_SLOWED_FRAMES = 3000
STOP_WAIT_FRAMES = 60000       # give up after 10 minutes
RESUME_STOP_SPEED = {"MPH": 18.0, "KPH": 29.0}
RESUME_STOP_ACCEL = -0.3       # a car ahead that is still close: hold the speed, then step down
SLOWING_SAID_FRAMES = 150     # keep saying why cruise is off this long, not on and off
RESUME_STOP_FRAMES = 30        # 0.3 s after the accelerator is released
# Set speed this far below the car's own speed: go back up quickly. That only
# ends slowing nobody wants any more, it does not speed the car up.
CATCH_UP_BELOW = {"MPH": 1.5, "KPH": 2.5}
UP_CATCH_UP_FRAMES = 30        # 0.3 s
TUNE_EASE_FRAMES = 10
CRUISE_FAULT = ("FAULT", "PRE_FAULT")  # DI_cruiseState
# Driver stalk input wins: no stepping for this long after a real press.
DRIVER_STALK_PAUSE_FRAMES = 300  # 3 s


class StalkACC:
  """Pure step-decision state machine. One update per carcontroller frame."""

  def __init__(self, tune=None):
    self.tune = tune or CruiseTune()
    self.tune_wanted = self.tune  # see follow_tune
    self.last_step_frame = -10**9
    self.last_direction = 0
    self.last_five = False
    self.unanswered_steps = 0
    self.pause_until_frame = -1
    self.not_answering = False   # the car does not take our steps: for the screen
    self.driver_pause_until_frame = -1
    self.expected_set = None  # display units, after our steps
    self.last_seen_set = None
    self.brake_now = False       # the alarm
    self.brake_soon = False      # a calm cue: regen will not do the last part
    self.slowing_missing = False # the car slows by much less than the planner wants
    self.strength = RegenStrength()  # of regen, measured all through the drive
    self.regen_stop = RegenStop(strength=self.strength)
    self.slow_needs_frames = 0
    self.regen_first_frames = 0
    self.needed_frames = 0
    self.brake_soon_until = -1
    self.braked_since_cruise = False
    self.brake_gap_frames = 0
    self.brake_ok_frames = 0
    self.a_ego_filtered = None  # what the car is really doing, m/s^2
    self.accel_calm = 0.0       # the request without its short spikes
    self.accel_last = 0.0       # the request as it has lasted
    self.accel_lasting = 0.0    # and for longer
    self.v_seen = None          # the car's speed as late as the camera sees the lead's
    self.accel_left = 0.0       # what will be left of the request after the taps sent so far
    self.debt = 0.0
    self.moving = 0             # -1, 0, 1: a speed change is under way
    self.pull_away = 0.0        # m/s that the car ahead is faster
    self.keeps_under = 0.0      # display units under its set speed that the car keeps, see KEEPS_*
    self.keeps_off = 0.0        # the same, also where the car is faster: for holding the gap
    self.set_moved = (None, 0)  # set speed, and since which frame
    self.a_ref = 0.0            # the acceleration being aimed for
    self.a_ref_late = 0.0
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
    # Stop (see STOP_*)
    self.stop_wait = False       # cruise went off for a stop and comes back after it
    self.handover = Handover(self.strength)  # from the accelerator to cruise
    self.slowing_for = handover.NOTHING  # say why cruise stays off
    self.slowing_frame = -10**9
    self.drop_frame = -10**9     # since then regen_drop has been waiting without the driver's foot
    self.resumed = False         # one frame: cruise is back on by itself
    self.cruise_failed = False   # the car's cruise has had a fault: only the driver switches it on again
    self.stop_frames = 0
    self.planned_frames = 0      # as long as the model has shown where, without a break in stop_ahead
    self.stop_frame = -10**9     # when the model last planned a stop
    self.sure_frame = -10**9     # and when it had done so for long enough
    self.wait_frame = -10**9
    self.stop_resume_frames = 0
    self.stop_resume_tries = 0
    self.cruise_on_frame = -10**9
    self.braked_frame = -10**9   # when the driver's brake ended cruise
    self.push_follow = PushFollow(self)  # what a push of the stalk means (NAPStalkPush)

  def follow_tune(self, tune):
    """The driver changed the tune, maybe while driving. update() eases over to it."""
    self.tune_wanted = tune

  def _ease_tune(self, frame):
    if frame % TUNE_EASE_FRAMES:
      return
    self.tune = ease(self.tune, self.tune_wanted, TUNE_EASE_FRAMES * DT)
    if self.tune.five_down != self.tune_wanted.five_down and self.moving == 0 and self.accel_calm > -CALM_ACCEL:
      self.tune = replace(self.tune, five_down=self.tune_wanted.five_down)  # a size of step: not in the middle of a slowdown

  def note_driver_stalk(self, frame, pause=DRIVER_STALK_PAUSE_FRAMES):
    self.driver_pause_until_frame = frame + pause
    self.expected_set = None
    self.unanswered_steps = 0
    self._clear_drop()
    self._clear_stop()

  def _clear_stop(self):
    self.stop_wait = False
    self.stop_frame = -10**9
    self.braked_frame = -10**9
    self.stop_frames = 0

  def _update_stop(self, frame, stop_ahead, planned_now, cruise_on, v_ego_units, speed_units, brake_pressed):
    """Did cruise go off for a stop, and may it come back by itself after it?"""
    self.stop_frames = self.stop_frames + 1 if stop_ahead else 0
    self.planned_frames = self.planned_frames + planned_now if stop_ahead else 0
    if stop_ahead:
      self.stop_frame = frame
      if self.planned_frames >= STOP_SURE_FRAMES:
        self.sure_frame = frame
    if cruise_on:
      self.cruise_on_frame = frame
      self.braked_frame = -10**9
      self.stop_wait = False
      return
    fast = v_ego_units > RESUME_STOP_SPEED.get(speed_units, RESUME_STOP_SPEED["MPH"])
    recent = frame - self.stop_frame <= STOP_RECENT_FRAMES
    if brake_pressed:
      if frame - self.cruise_on_frame <= STOP_RECENT_FRAMES and self.braked_frame < self.cruise_on_frame:
        self.braked_frame = frame
      if self.stop_wait and fast and not recent:
        self._clear_stop()  # after the stop the driver's brake counts as always
    for_stop = self.regen_drop or frame - self.braked_frame <= STOP_BRAKED_FRAMES
    slowed = not fast and frame - self.braked_frame <= STOP_SLOWED_FRAMES
    if not self.stop_wait and (recent and for_stop or slowed):
      self.stop_wait = True
      self.wait_frame = frame
      self.stop_resume_frames = 0
      self.stop_resume_tries = 0
    if self.stop_wait and frame - self.wait_frame > STOP_WAIT_FRAMES:
      self._clear_stop()

  def _has_time(self):
    """The stop ahead does not need full regen yet. Going by that would leave the car creeping up to a far away line."""
    stop = self.regen_stop
    return stop.slow_ahead and stop.level in (regen_stop.CRUISE, regen_stop.REGEN_LATER) and self.strength.measured

  def _stop_needs(self, accel, v_ego, planned_now):
    """The request, or what the way to the stop needs if that is more. For cruise's set speed, not for the alarm."""
    stop = self.regen_stop
    needs = accel
    if planned_now:
      ahead = [gap for gap, vl, _, _ in stop.targets if vl < 1.0]
      if ahead:
        needs = -v_ego ** 2 / (2 * max(min(ahead) - STOP_NEEDS_MARGIN, 1.0))
        needs = min(STOP_NEEDS[0], max(STOP_NEEDS[1], needs))
    waits = stop.slow_ahead and not stop.only_planned and stop.level >= regen_stop.REGEN
    self.slow_needs_frames = self.slow_needs_frames + 1 if waits else 0
    if self.slow_needs_frames >= SLOW_NEEDS_FRAMES:
      needs = min(needs, STOP_NEEDS[0])
    return min(accel, needs)

  def _cancel_for_stop(self, accel, v_ego_units, speed_units):
    if self.stop_frames < STOP_FRAMES or self._has_time():
      return False
    slow = v_ego_units < STOP_SLOW_SPEED.get(speed_units, STOP_SLOW_SPEED["MPH"])
    return accel <= STOP_CANCEL_ACCEL or (slow and accel <= STOP_CANCEL_SLOW)

  def _update_stop_resume(self, frame, accel, stop_ahead, v_ego_units, max_speed_units, speed_units):
    wanted = (accel >= RESUME_STOP_ACCEL and not stop_ahead and self._road_clear() and max_speed_units is not None and
              v_ego_units > RESUME_STOP_SPEED.get(speed_units, RESUME_STOP_SPEED["MPH"]))
    self.stop_resume_frames = self.stop_resume_frames + 1 if wanted else 0
    if self.stop_resume_frames >= RESUME_STOP_FRAMES and frame - self.resume_frame >= RESUME_RETRY_FRAMES:
      if self.stop_resume_tries >= RESUME_MAX_TRIES:
        self._clear_stop()
        self._clear_drop()
      else:
        self.stop_resume_tries += 1
        self._request_resume(frame, accel)

  def _update_handover(self, frame, active, foot, pedal, di_cruise_state, v, v_ms, a_ego, set_speed, max_speed, units,
                       stop_ahead, targets, cancel_allowed, accel):
    """The accelerator is down or was just released: cruise takes over at the speed the car has."""
    hand = self.handover
    if not active or a_ego is None or not all(math.isfinite(x) for x in (v, v_ms, a_ego, pedal)):
      hand.reset()
      self.slowing_for = handover.NOTHING
      return
    hand.update(frame, may_return=(self.regen_drop and self.drop_seen) or self.stop_wait, foot=foot, pedal=pedal,
                cruise_state=di_cruise_state, v=v, v_ms=v_ms, a_ego=a_ego, set_speed=set_speed, max_speed=max_speed,
                min_speed=RESUME_STOP_SPEED.get(units, RESUME_STOP_SPEED["MPH"]), units=units, stop_ahead=stop_ahead,
                targets=targets, cancel_allowed=cancel_allowed)
    off = di_cruise_state not in ("ENABLED", "OVERRIDE") and (self.regen_drop or self.stop_wait)
    if hand.slowing_for != handover.NOTHING:
      self.slowing_frame = frame
    if not off or v <= RESUME_STOP_SPEED.get(units, RESUME_STOP_SPEED["MPH"]) or frame - self.slowing_frame > SLOWING_SAID_FRAMES:
      self.slowing_for = handover.NOTHING
    elif hand.slowing_for != handover.NOTHING:
      self.slowing_for = hand.slowing_for
    if hand.disarm:
      self._clear_drop()
      self._request_cancel(frame, cancel_allowed)
    elif hand.arm:
      self._request_resume(frame, accel if math.isfinite(accel) else 0.0)
    elif di_cruise_state == "OVERRIDE" and self.regen_drop and frame - self.cancel_frame > CANCEL_LAND_FRAMES:
      self._clear_drop()  # it is set again, under the driver's foot

  def _road_clear(self):
    """Nothing to slow for. Right after the driver's foot it waits for a stop that flickers. Otherwise the car
    slows with full regen all that time, so then it goes by what is there now."""
    hand = self.handover
    return hand.slowing_for == handover.NOTHING if hand.foot_was_down else hand.clear

  def _request_resume(self, frame, accel):
    self.resume_request = not self.cruise_failed
    self.resume_frame = frame
    self.accel_calm = self.accel_last = accel
    self._hold()

  def _hold(self):
    self.moving, self.debt, self.a_ref, self.a_ref_late = 0, 0.0, 0.0, 0.0
    self.v_seen = None
    self.keeps_under = self.keeps_off = 0.0
    self.set_moved = (None, 0)

  def _clear_drop(self):
    self.regen_drop = False
    self.drop_seen = False
    self.hard_frames = 0
    self.stuck_frames = 0
    self.limit_frames = 0
    self.regen_first_frames = 0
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

  def _watch(self, frame, coasting, cruise_on, v_ego, v_ego_units, set_speed_units, speed_units, a_ego, stop_targets):
    """What does it take to stop in time? Also takes over when the car ends cruise by itself."""
    if not coasting or a_ego is None or not all(math.isfinite(x) for x in (v_ego, a_ego)):
      self.regen_stop.reset()
      self.brake_soon = False
      self.brake_soon_until = -1
      self.slowing_missing = False
      self.regen_first_frames = 0
      return
    min_set = MIN_SET_SPEED.get(speed_units, MIN_SET_SPEED["MPH"])
    answers = frame >= self.pause_until_frame and self.unanswered_steps < UNANSWERED_STEP_LIMIT
    cruise_works = cruise_on and not self.regen_drop and answers and set_speed_units is not None and set_speed_units > min_set + 1.0
    self.regen_stop.update(v_ego, a_ego, stop_targets, not cruise_on, cruise_works)
    if (not cruise_on and not self.regen_drop and not self.braked_since_cruise and
        CRUISE_LOST_FRAMES <= frame - self.cruise_on_frame <= STOP_RECENT_FRAMES and
        (self.cruise_failed or v_ego_units <= CRUISE_LOST_SPEED.get(speed_units, CRUISE_LOST_SPEED["MPH"]))):
      self.regen_drop = self.drop_seen = True
      self.cancel_frame = frame

  def _waits_until_sure(self, frame):
    return self.regen_stop.only_planned and frame - self.sure_frame > STOP_STAYS_SURE_FRAMES

  def _regen_first(self, frame, accel, a_ego):
    """Not while cruise does what the plan asks behind moving traffic: full regen would slow far too much."""
    stop = self.regen_stop
    short = a_ego is not None and a_ego - accel > REGEN_FIRST_SHORTFALL
    wanted = accel <= REGEN_FIRST_ACCEL and (stop.level == regen_stop.BRAKE or
                                             stop.level == regen_stop.REGEN and (short or stop.slow_ahead))
    if self._waits_until_sure(frame):
      wanted = False
    self.regen_first_frames = self.regen_first_frames + 1 if wanted else 0
    return self.regen_first_frames >= (REGEN_FIRST_FRAMES if stop.slow_ahead else REGEN_FIRST_MOVING_FRAMES)

  def _update_a_ego(self, a_ego):
    if a_ego is None or not math.isfinite(a_ego):
      self.a_ego_filtered = None
    elif self.a_ego_filtered is None:
      self.a_ego_filtered = a_ego
    else:
      self.a_ego_filtered += (a_ego - self.a_ego_filtered) * DT / (A_EGO_FILTER_S + DT)

  def _update_keeps(self, frame, v_ego_units, set_speed_units, units):
    """How far under its set speed does the car stay once it no longer changes speed?"""
    if self.set_moved[0] != set_speed_units:
      self.set_moved = (set_speed_units, frame)
    if self.a_ego_filtered is None:
      self.keeps_under = self.keeps_off = 0.0
    elif frame - self.set_moved[1] >= KEEPS_FRAMES and abs(self.a_ego_filtered) < KEEPS_ACCEL:
      under = min(KEEPS_MOST.get(units, KEEPS_MOST["MPH"]), max(0.0, set_speed_units - v_ego_units))
      self.keeps_under += (under - self.keeps_under) * DT / (KEEPS_FILTER_S + DT)
      off = max(-KEEPS_MOST["MPH"], min(KEEPS_MOST["MPH"], set_speed_units - v_ego_units))
      self.keeps_off += (off - self.keeps_off) * DT / (KEEPS_FILTER_S + DT)

  def _keeps(self, units, slowing):
    """What counts of it. Nothing when slowing down: that is never made softer."""
    return 0.0 if slowing or self.keeps_under < KEEPS_IGNORE.get(units, KEEPS_IGNORE["MPH"]) else self.keeps_under

  def _down_is_wrong(self, accel):
    """The car is to speed up and does so by less than is aimed for: a step down would be the wrong way."""
    return self.moving > 0 and accel > 0 and self.a_ego_filtered is not None and self.a_ego_filtered < self.a_ref_late

  def _update_pull_away(self, v_ms, targets):
    """How much of PULLS_AWAY counts, 0 to 1. Whatever isn't seen just now does not pull away."""
    faster = min((vl - v_ms for _, vl, _, _ in targets), default=0.0)
    self.pull_away += (faster - self.pull_away) * DT / (PULLS_AWAY_FILTER_S + DT)
    if faster <= 0.0:
      self.pull_away = min(self.pull_away, 0.0)
    return min(1.0, max(0.0, (self.pull_away - PULLS_AWAY[0]) / (PULLS_AWAY[1] - PULLS_AWAY[0])))

  def _update_shape(self, accel, v_ego_units, set_speed_units, to_mph, units, away=0.0):
    """The request as following may use it: no spikes, no sudden starts or ends."""
    t = self.tune
    self.accel_last += (accel - self.accel_last) * DT / (FIRM_LAST_S + DT)
    self.accel_calm += (accel - self.accel_calm) * DT / (CALM_FILTER_S + DT)
    self.accel_lasting += (accel - self.accel_lasting) * DT / (LASTING_FILTER_S + DT)
    self.v_seen = v_ego_units if self.v_seen is None else self.v_seen + (v_ego_units - self.v_seen) * DT / (LEAD_SEEN_S + DT)
    # What will be left of the request once the taps already sent have done their
    # work? Without this every tap is followed by one or two too many.
    pending = (set_speed_units - self._keeps(units, self.accel_calm < 0) - self.v_seen) * to_mph * MPH_TO_MS
    left = self.accel_calm - LEAD_SPEED_GAIN * pending
    if self.accel_calm * left <= 0:
      left = 0.0
    self.accel_left = left if abs(left) < abs(self.accel_calm) else self.accel_calm
    share = min(1.0, max(0.0, (v_ego_units * to_mph - MOVE_UP_MAX_MPH[0]) / (MOVE_UP_MAX_MPH[1] - MOVE_UP_MAX_MPH[0])))
    up_max = min(t.max_up, (MOVE_UP_MAX[0] + share * (MOVE_UP_MAX[1] - MOVE_UP_MAX[0])) * t.up_strength)
    up_max += away * max(0.0, t.max_up * min(1.0, t.up_strength) - up_max)
    if self.accel_calm >= up_max:
      self.accel_left = self.accel_calm  # a free road asks for more than there is: keep going

    # Hold the set speed until a small request has added up to something. A shaky
    # camera averages out, a real change starts sooner the stronger it is.
    if self.moving == 0:
      over = max(0.0, abs(self.accel_left) - START_IGNORE) * math.copysign(1.0, self.accel_left)
      if over * self.debt < 0:
        self.debt = 0.0
      self.debt = self.debt + over * DT if over else self.debt * (1 - DT / START_FORGET_S)
      if abs(self.debt) >= (START_DEBT / (t.up_soon * (1.0 + away * (PULLS_AWAY_SOON - 1.0))) if self.debt > 0 else START_DEBT):
        self.moving = 1 if self.debt > 0 else -1
        self.debt = 0.0
    elif self.accel_left * self.moving < MOVE_END and min(self.accel_calm * self.moving, self.accel_lasting * self.moving) < MOVE_KEEP:
      self.moving = 0
      self.debt = 0.0

    # While it changes speed, change it briskly enough that the pull of one tap
    # runs into the next: slower than MOVE_ACCEL each tap is a push of its own.
    if self.moving > 0:
      target = min(up_max, max(MOVE_ACCEL, self.accel_calm))
    elif self.moving < 0:
      target = max(-t.max_down, min(-MOVE_ACCEL, self.accel_calm))
    else:
      target = 0.0
    jerk = t.jerk_up * (1.0 + away * (PULLS_AWAY_JERK - 1.0)) if target > self.a_ref else t.jerk_down
    self.a_ref += min(jerk * DT, max(-jerk * DT, target - self.a_ref))
    # the same, as late as the car is, to compare with what it does
    self.a_ref_late += (self.a_ref - self.a_ref_late) * DT / (t.delay_s + t.lag_s + A_EGO_FILTER_S + DT)

  def _smooth_set(self, v_ego_units, to_mph, units):
    """The set speed that gives a_ref by the time a tap sent now has an effect."""
    t = self.tune
    a = self.a_ref
    a_ego = self.a_ego_filtered if self.a_ego_filtered is not None else a
    if self.a_ego_filtered is not None:
      a += CORRECT * (self.a_ref_late - self.a_ego_filtered)
    offset = a / (min(t.gain_up, GAIN_UP_MOST) if a > 0 else t.gain_down)
    ahead = a_ego * (t.delay_s + AHEAD_LAG * t.lag_s) / MPH_TO_MS
    lead = (offset + ahead) / to_mph
    under = self._keeps(units, self.moving < 0)
    if under:
      most = max(MAX_LEAD_UP.get(units, MAX_LEAD_UP["MPH"]), under + KEEPS_LEAD.get(units, KEEPS_LEAD["MPH"]))
      lead = max(lead, min(lead + under, most))
    return v_ego_units + lead

  def _lock_set(self, follow_speed, v_ego_units, units):
    """The set speed that holds the chosen gap: the speed for it, not too far from the car's own."""
    t, most = self.tune, MAX_LEAD_UP.get(units, MAX_LEAD_UP["MPH"])
    to_mph = 1.0 if units == "MPH" else KPH_TO_MPH
    # as far ahead as it takes to speed up as strongly as the tune says, with a step to spare
    up = min(most, (t.max_up * min(1.0, t.up_strength) / min(t.gain_up, GAIN_UP_MOST) + LOCK_MARGIN) / to_mph)
    return max(v_ego_units - most, min(follow_speed, v_ego_units + up)) + self.keeps_off

  def _desired_set(self, accel, v_ego_units, speed_units):
    """The set speed that makes stock cruise do what the planner asks, at once."""
    to_units = 2.23694 if speed_units == "MPH" else 3.6
    offset = accel * ACCEL_PROJECTION_S
    if self.a_ego_filtered is not None:
      offset += (accel - self.a_ego_filtered) * ACCEL_ERROR_S
    if accel < 0:
      strength = self._strength(accel)
      offset *= strength
      firm = self._firm(accel)
      if self.a_ego_filtered is not None:
        over = accel - self.a_ego_filtered
        firm *= min(1.0, max(0.0, (FIRM_DELIVERED[0] - over) / (FIRM_DELIVERED[0] - FIRM_DELIVERED[1])))
      offset = min(offset, offset * (1 - firm) + accel * ACCEL_PROJECTION_FIRM_S * strength * firm)
    return v_ego_units + min(offset * to_units, MAX_LEAD_UP.get(speed_units, MAX_LEAD_UP["MPH"]))

  @staticmethod
  def _ordinary(accel):
    """1 for a gentle request, 0 for a real slowdown: how much the tune counts."""
    return min(1.0, max(0.0, (accel - REAL_DECEL[1]) / (REAL_DECEL[0] - REAL_DECEL[1])))

  def _strength(self, accel):
    """How far down to set cruise, next to the standard. Softer than standard only for an ordinary slowdown."""
    share = min(STRENGTH_LIMITS[1], max(STRENGTH_LIMITS[0], REF_GAIN_DOWN / self.tune.gain_down))
    return share if share >= 1.0 else 1.0 + (share - 1.0) * self._ordinary(accel)

  def _down_interval(self, accel):
    """Frames between steps down: further apart is a gentler start, but a real slowdown keeps the standard."""
    share = min(START_LIMITS[1], max(START_LIMITS[0], self.tune.jerk_down / REF_JERK_DOWN))
    return round(DOWN_INTERVAL_FRAMES / (1.0 + (share - 1.0) * self._ordinary(accel)))

  def _firm(self, accel):
    now = (accel - FIRM_START) / (FIRM_DECEL - FIRM_START)
    lasting = (self.accel_last - FIRM_LAST[0]) / (FIRM_LAST[1] - FIRM_LAST[0]) if accel < 0 else 0.0
    return min(1.0, max(0.0, now, lasting))

  def _update_missing(self, accel, stuck):
    if accel < BRAKE_NOW_ACCEL and stuck:
      self.slowing_missing = True
    elif self.brake_gap_frames >= BRAKE_NOW_GAP_FRAMES:
      self.slowing_missing = True
    elif accel > BRAKE_NOW_CLEAR_ACCEL or self.brake_ok_frames >= BRAKE_NOW_DELIVERED_FRAMES:
      self.slowing_missing = False

  def _regen_will_do(self, frame, cruise_on):
    """Is the stop, or the gap, safe without the driver's brake?"""
    level = self.regen_stop.level
    if self.regen_stop.trying and not self.regen_stop.tight:
      return True
    if level in (regen_stop.UNKNOWN, regen_stop.BRAKE) or self.regen_stop.late or self.regen_stop.tight:
      return False
    if not cruise_on or level != regen_stop.REGEN:
      return True
    if self._waits_until_sure(frame):
      return True  # a moment that regen has: with less the level is BRAKE
    # Regen would do, but cruise is still holding it back
    return self.regen_first_frames < REGEN_FIRST_MOVING_FRAMES or (self.regen_drop and frame - self.cancel_frame < CANCEL_LAND_FRAMES)

  def _update_alarm(self, frame, cruise_on):
    """Shout only when regen is not going to be enough, and then as soon as slowing goes missing."""
    stop = self.regen_stop
    needed = stop.level == regen_stop.BRAKE
    self.brake_now = ((self.slowing_missing and not self._regen_will_do(frame, cruise_on)) or
                      (needed or stop.finish) and stop.late)
    self.needed_frames = self.needed_frames + 1 if needed else 0
    if self.needed_frames >= BRAKE_SOON_FRAMES or (stop.finish and not cruise_on):
      self.brake_soon_until = frame + BRAKE_SOON_HOLD_FRAMES
    self.brake_soon = not self.brake_now and frame < self.brake_soon_until

  def _after_drop(self, accel, a_ego, v_ego_units, speed_units):
    """Cruise is cancelled, or about to be: only the warning is left to do."""
    if not all(math.isfinite(x) for x in (accel, v_ego_units)):
      return
    self._update_gap(accel, a_ego)
    self._update_missing(accel, False)
    if accel < BRAKE_NOW_CLEAR_ACCEL and v_ego_units <= REGEN_FADE_SPEED.get(speed_units, REGEN_FADE_SPEED["MPH"]):
      self.slowing_missing = True

  def _update_resume(self, frame, accel, v_ego_units, max_speed_units, speed_units):
    wanted = (accel >= RESUME_ACCEL and not self.brake_now and self._road_clear() and max_speed_units is not None and
              v_ego_units > REGEN_FADE_SPEED.get(speed_units, REGEN_FADE_SPEED["MPH"]))
    self.resume_frames = self.resume_frames + 1 if wanted else 0
    if (self.resume_frames >= RESUME_FRAMES and self.resume_tries < RESUME_MAX_TRIES and
        frame - self.resume_frame >= RESUME_RETRY_FRAMES):
      self.resume_tries += 1
      self._request_resume(frame, accel)

  def reset(self):
    strength, refused, fight = self.strength, self.handover.refused, self.push_follow.fight  # still the same car
    short_gap = self.regen_stop.short_gap  # and the same setting
    self.__init__(self.tune_wanted)  # nothing is being driven with it now
    self.strength = self.regen_stop.strength = self.handover.road.strength = strength
    self.handover.refused, self.push_follow.fight = refused, fight
    self.regen_stop.short_gap = short_gap

  def update(self, *, frame, active, accel, v_ego_units, set_speed_units,
             max_speed_units, speed_units, di_cruise_state,
             gas_pressed, brake_pressed, a_ego=None, cancel_allowed=True, hold_steps=False, stop_ahead=False,
             stop_targets=(), follow_speed=0.0, foot=None, pedal_pos=0.0, push=None, in_drive=True, pitch=None):
    """Return a CruiseButtons value to spoof this frame, or None.

    Also sets cancel_request (send one stalk cancel this frame),
    resume_request (switch cruise back on), regen_drop and brake_now.

    Speeds are in display units (mph or kph per speed_units).
    active: engaged with speed control, in Drive.
    gas_pressed: the driver's foot, or anything else that pauses speed control.
    accel: planner/PID accel request, m/s^2.
    set_speed_units: DI_cruiseSet readback, or None if unknown.
    max_speed_units: driver-set maximum (vCruise), never exceeded.
    cancel_allowed: False shortly after any other spoofed cancel.
    hold_steps: cruise is being switched on, no steps yet.
    stop_ahead: the model plans a stop.
    stop_targets: (gap, speed, acceleration, time constant) of what is ahead, see regen_stop.py.
    follow_speed: the speed that holds the chosen gap, display units, 0 for none (gap_lock.py).
    foot: the accelerator itself. pedal_pos: how far down, percent.
    push: the driver's lever (stalk_push.py), None with that setting off.
    in_drive, pitch: for measuring regen, which goes on with openpilot off. Radians, up is positive, None if not known.
    """
    self.cancel_request = False
    if self.tune != self.tune_wanted:
      self._ease_tune(frame)
    cruise_on = di_cruise_state in ("ENABLED", "OVERRIDE")
    self.resumed = cruise_on and frame - self.resume_frame <= RESUMED_WITHIN_FRAMES
    if self.resumed:
      self.resume_frame = -10**9
    self.resume_request = False
    if di_cruise_state in CRUISE_FAULT:
      self.cruise_failed = True
    elif cruise_on or not active:
      self.cruise_failed = False
    planned_now = stop_ahead and any(map(regen_stop.is_planned_stop, stop_targets))
    if active:
      self._update_stop(frame, stop_ahead, planned_now, cruise_on, v_ego_units, speed_units, brake_pressed)
    else:
      self._clear_stop()
      self.cruise_on_frame = -10**9
    v_ego_ms = v_ego_units / (2.23694 if speed_units == "MPH" else 3.6)
    self.strength.update(v_ego_ms, a_ego, in_drive and not cruise_on and not brake_pressed and not (gas_pressed if foot is None else foot), pitch)
    self._watch(frame, active and not gas_pressed and not brake_pressed, cruise_on, v_ego_ms, v_ego_units, set_speed_units,
                speed_units, a_ego, stop_targets)
    if cruise_on:
      self.braked_since_cruise = False
    self.braked_since_cruise |= bool(brake_pressed or gas_pressed)
    if gas_pressed or self.cancel_frame > self.drop_frame:
      self.drop_frame = frame
    if self.regen_drop and self.drop_seen and frame - self.drop_frame > RESUME_GIVE_UP_FRAMES:
      self._clear_drop()
    if self.stop_wait and not self.regen_drop and not brake_pressed and not gas_pressed:
      # The driver braked for the stop. Nothing to do until the car drives again.
      if math.isfinite(accel) and math.isfinite(v_ego_units):
        self._update_stop_resume(frame, accel, stop_ahead, v_ego_units, max_speed_units, speed_units)
    self._update_handover(frame, active and not brake_pressed, gas_pressed if foot is None else foot, pedal_pos, di_cruise_state,
                          v_ego_units, v_ego_ms, a_ego, set_speed_units, max_speed_units, speed_units, stop_ahead, stop_targets,
                          cancel_allowed, accel)
    if push is not None:
      handled, button = self.push_follow.hold(frame, push, active=active, gas=gas_pressed, brake=brake_pressed, accel=accel, v=v_ego_units,
                                              set_speed=set_speed_units, units=speed_units, cruise_on=di_cruise_state == "ENABLED", a_ego=a_ego,
                                              cancel_allowed=cancel_allowed, stop_ahead=stop_ahead)
      if handled:
        return button
    if push is not None and self.push_follow.cruise_lost(frame, push, coasting=active and not gas_pressed and not brake_pressed, v=v_ego_units,
                                                         cruise_off=di_cruise_state == "STANDBY", units=speed_units):
      self._request_resume(frame, accel if math.isfinite(accel) else 0.0)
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
      self.not_answering = False
      self.brake_now = False
      self._clear_drop()
      self._hold()
      if gas_pressed:
        self.stop_resume_frames = self.stop_resume_tries = 0
      return None
    if self.regen_drop:
      self.not_answering = False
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
        self._update_alarm(frame, cruise_on)
        if self.drop_seen and math.isfinite(accel) and math.isfinite(v_ego_units):
          if self.stop_wait:
            self._update_stop_resume(frame, accel, stop_ahead, v_ego_units, max_speed_units, speed_units)
          else:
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
      self.not_answering = False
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
    to_mph = 1.0 if speed_units == "MPH" else KPH_TO_MPH
    self._update_keeps(frame, v_ego_units, set_speed_units, speed_units)
    asked = accel
    accel = self._stop_needs(accel, v_ego_ms, planned_now)
    self._update_shape(accel, v_ego_units, set_speed_units, to_mph, speed_units, self._update_pull_away(v_ego_ms, stop_targets))
    self._update_missing(asked, stuck)
    self._update_alarm(frame, cruise_on)

    # Hard slowdown: cancel cruise for full regen.
    short = a_ego is not None and math.isfinite(a_ego) and (a_ego - asked) > REGEN_DROP_SHORTFALL
    has_time = self._has_time()
    self.hard_frames = self.hard_frames + 1 if short and asked <= REGEN_DROP_ACCEL and not has_time else 0
    self.stuck_frames = self.stuck_frames + 1 if short and stuck and asked < REGEN_DROP_STUCK_ACCEL else 0
    held_back = short and asked <= REGEN_DROP_LIMIT_ACCEL and not has_time and self._cruise_holds_back(asked, a_ego, v_ego_units, set_speed_units, speed_units)
    self.limit_frames = self.limit_frames + 1 if held_back else 0
    self.accel_slow += (asked - self.accel_slow) * DT / (REGEN_DROP_EASING_S + DT)
    if (self.hard_frames >= REGEN_DROP_FRAMES or self.stuck_frames >= REGEN_DROP_STUCK_FRAMES or
        self.limit_frames >= REGEN_DROP_LIMIT_FRAMES or
        self._cancel_for_stop(asked, v_ego_units, speed_units) or self._regen_first(frame, accel, a_ego)):
      self._request_cancel(frame, cancel_allowed)
      if self.regen_drop:
        return None

    if push is not None and not hold_steps:
      waits, button = self.push_follow.goal(frame, push, accel=accel, v=v_ego_units, set_speed=set_speed_units, max_speed=max_speed_units,
                                            units=speed_units)
      if waits:
        return button
    if hold_steps or frame < self.pause_until_frame or frame < self.driver_pause_until_frame:
      return None
    # Where cruise has to be set, capped at driver max and floored at the
    # stock-cruise minimum. An ordinary change is shaped to be smooth; a real
    # slowdown is not, it takes whichever of the two is lower.
    step, firm = STEP_MARGIN, 0.0
    locked = math.isfinite(follow_speed) and follow_speed > 0.0
    desired = self._smooth_set(v_ego_units, to_mph, speed_units) if self.moving else set_speed_units
    if locked:
      lock = self._lock_set(follow_speed, v_ego_units, speed_units)
      if not (self.moving < 0 and desired < lock):  # what the planner wants to slow always counts
        desired, step = lock, LOCK_MARGIN
    if accel < 0:
      firm = self._firm(accel)
      quick = self._desired_set(accel, v_ego_units, speed_units)
      if firm >= FIRM_TAKES_OVER and quick <= set_speed_units - STEP_DEADBAND and quick < desired:
        desired = quick
        step = STEP_DEADBAND
    catch_up = v_ego_units - set_speed_units > CATCH_UP_BELOW.get(speed_units, CATCH_UP_BELOW["MPH"]) and accel > -CATCH_UP_ACCEL and not locked
    if catch_up:
      desired = max(desired, v_ego_units)
    if set_speed_units > max_speed_units:  # the driver just lowered it
      desired = min(desired, max_speed_units)
    desired = max(min_set, min(desired, max_speed_units))
    if self.moving > 0 and max_speed_units - 1.01 <= set_speed_units < max_speed_units and desired >= max_speed_units - step:
      desired = max_speed_units + 1.0  # the driver's own speed must be reached

    since = frame - self.last_step_frame
    if desired <= set_speed_units - step and set_speed_units > min_set:
      if set_speed_units <= max_speed_units and self._down_is_wrong(accel):
        return None
      direction = -1
      # step fast as well while the car is not slowing as much as wanted
      interval = DOWN_FAST_INTERVAL_FRAMES if accel < -1.0 or self.brake_gap_frames > 0 else self._down_interval(accel)
    elif desired >= set_speed_units + step and set_speed_units < max_speed_units:
      direction = 1
      interval = UP_CATCH_UP_FRAMES if catch_up else UP_INTERVAL_FRAMES
      if self.unanswered_steps:
        interval = max(interval, UP_UNANSWERED_FRAMES)
    else:
      return None
    if locked and direction != self.last_direction and step == LOCK_MARGIN:
      interval = max(interval, LOCK_TURN_FRAMES)
    if since < (max(interval, FIVE_INTERVAL_FRAMES) if self.last_five else interval):
      return None
    # The 5 unit detent gives the same slowdown with a sharper start: off by default
    five = (direction < 0 and self.tune.five_down and desired <= set_speed_units - 5.0 and
            set_speed_units - 5.0 >= min_set and since >= FIVE_INTERVAL_FRAMES)

    # A step up must never take the set speed past the driver maximum.
    if direction > 0 and set_speed_units + 1.0 > max_speed_units + 0.01:
      return None

    if self.unanswered_steps >= UNANSWERED_STEP_LIMIT:
      self.pause_until_frame = frame + UNANSWERED_PAUSE_FRAMES
      self.unanswered_steps = 0
      self.not_answering = direction < 0 or max_speed_units - set_speed_units >= UNANSWERED_SAY_UP
      self.expected_set = None
      return None

    self.last_step_frame = frame
    self.last_direction = direction
    self.unanswered_steps += 1
    self.last_five = five
    self.expected_set = set_speed_units + (-5.0 if five else direction)
    if five:
      return DECEL_5
    return DECEL_SET if direction < 0 else RES_ACCEL
