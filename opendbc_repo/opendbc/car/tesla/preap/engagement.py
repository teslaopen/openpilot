from opendbc.car import structs
from opendbc.car.carlog import carlog
from opendbc.car.common.conversions import Conversions as CV
from opendbc.car.tesla.preap.gears import gear_is_known
from opendbc.car.tesla.values import CruiseButtons
from opendbc.car.tesla.preap.stalk_push import StalkPush
from opendbc.car.tesla.preap.nap_params import BRAKE_KEEP_STEERING, BRAKE_PAUSE_BELOW_SPEED, BRAKE_STEERING_OFF, clamp_brake_behavior

ButtonType = structs.CarState.ButtonEvent.Type
GearShifter = structs.CarState.GearShifter

# Echo filter window: suppress only the echo of our own spoofed stalk
# message, timed from its actual TX. A driver cancel is otherwise honored
# immediately, including within 600 ms of the engage pull (audit blocker:
# the old window keyed off the last non-cancel stalk action, so a cancel
# right after engaging was ignored and steering stayed on).
SPOOF_ECHO_WINDOW_MS = 300

# After a driver up or down move, the maximum follows what the cluster's set speed
# really does for this long. Counting presses alone went wrong: a push to the
# second detent passes the first and counted as 6. Our own steps pause as long.
DRIVER_MOVE_SYNC_MS = 3000
# Down it used to follow however far that was: a set speed that something else moved
# from 54 to 30 within these seconds took MAX along, 55 to 30 for one tap. More than
# was pressed counts only while the lever is held down, where the car repeats by
# itself, and until its answer is in. Must match the panda (PREAP_MOVE_HELD_US,
# PREAP_MOVE_ANSWER_US).
MOVE_HELD_MS = 450
MOVE_ANSWER_MS = 700
# When openpilot or the driver's brake switches cruise off, or firm steering ends
# control, the next pull keeps the driver's earlier maximum: 55 set, a stop, and a
# pull at 20 is 55 again, not 20. It is forgotten after this long at speeds that
# cruise could hold: a red light doesn't count, a drive through town after the
# highway does. Must match the panda (PREAP_KEEP_MAX_US, preap_keep_max_waits).
KEEP_MAX_MS = 90000
KEEP_MAX_BELOW = {"MPH": 18.0, "KPH": 29.0}


class PreAPEngagement:
  """Pre-AP engagement FSM: double-pull detection, target speed, brake override, CC spoof flags."""

  def __init__(self, double_pull_enabled, double_pull_window_ms):
    self.enableDoublePull = double_pull_enabled
    self.double_pull_window_ms = double_pull_window_ms

    self.cruiseEnabled = False
    self.enableLongControl = False
    self.enableJustCC = False
    self.pending_enable = False

    self.stalk_pull_time_ms = 0
    self.prev_stalk_pull_time_ms = -1000

    self.pedal_speed_kph = 0.0
    # Driver-set maximum for stalk following, in display units. Captured
    # once at engage and moved only by real driver stalk up/down -- never
    # by our spoofed steps or by DI_cruiseSet readback. (Audit blocker:
    # vCruise was derived from DI_cruiseSet, so every down-step ratcheted
    # the maximum down and following could never speed back up.)
    self.driver_max_units = None
    self.longCtrlEvent = None

    self.preap_cc_cancel_needed = False
    self.preap_cc_engage_needed = False
    self.preap_last_cc_spoof_ms = 0
    self.pending_cancel_at_ms = 0

    self.preap_brake_pressed_prev = False
    # "Steering stays on" pause behaviour: brake kept steering above the
    # pause speed; if the brake is still held at/below it, steering ends too.
    self.brake_pause_armed = False
    self.last_stalk_non_cancel_ms = -10000
    self.last_driver_stalk_ms = -10000
    self.prev_steering_disengage = False
    self.pending_driver_cancel = False
    self.driver_move_until_ms = -1
    self.move_base = 0.0        # maximum before the driver's move
    self.move_from = None       # cluster set speed before it
    self.move_count = 0.0       # units pressed since, up positive
    self.move_down_since_ms = None  # the lever has been down since
    self.move_held_until_ms = -1    # until then the car may have gone further down than was pressed
    self.move_frame_id = None
    self.move_counted = 0.0     # units of this move that driver_moved_ms has already
    self.driver_moved_ms = 0.0  # m/s, all driver moves added up. Only the held speed limit reads it.
    self.pending_driver_step = None
    self.prev_set_units = None  # cluster set speed one frame ago, None while cruise is off
    self.kept_max_units = None
    self.kept_max_until_ms = -1
    self.push = StalkPush()  # off until carstate.py knows the setting

  def keep_driver_max(self, curr_time_ms):
    """The next pull resumes the driver's maximum instead of today's lower speed.

    Without this, changing lanes with a firm hand on the wheel, or our own
    cancel in a hard slowdown, left the car at whatever speed it had slowed to.
    """
    if self.driver_max_units is not None:
      self.kept_max_units = self.driver_max_units
      self.kept_max_until_ms = curr_time_ms + KEEP_MAX_MS

  def _keep_max_waits(self, curr_time_ms, v_ego, speed_units, brake):
    """The time runs only while the car drives fast enough for cruise."""
    if brake and self.cruiseEnabled and self.enableLongControl:
      self.keep_driver_max(curr_time_ms)
    slow = v_ego * (CV.MS_TO_MPH if speed_units == "MPH" else CV.MS_TO_KPH) < KEEP_MAX_BELOW.get(speed_units, KEEP_MAX_BELOW["MPH"])
    if self.kept_max_units is not None and curr_time_ms <= self.kept_max_until_ms and (slow or brake):
      self.kept_max_until_ms = curr_time_ms + KEEP_MAX_MS

  def handle_steering_disengage(self, steering_disengage, curr_time_ms=0):
    """Reset engagement on steering disengage rising edge."""
    if steering_disengage and not self.prev_steering_disengage:
      self.keep_driver_max(curr_time_ms)
      was_long_active = self.enableLongControl
      self._reset_control()
      if was_long_active:
        self.longCtrlEvent = "pccDisabled"
    self.prev_steering_disengage = steering_disengage

  def process_buttons(self, cruise_buttons, prev_cruise_buttons, curr_time_ms,
                      v_ego, speed_units, use_pedal, pedal_long_allowed,
                      long_control_allowed, real_brake_pressed, di_cruise_state="OFF",
                      acc_spoof_ms=0, cancel_spoof_ms=0, di_cruise_set_units=None,
                      gear_shifter=GearShifter.drive, max_cap_units=None,
                      steering_stays_on=True, brake_behavior=BRAKE_KEEP_STEERING,
                      steering_pause_speed_ms=15 * CV.MPH_TO_MS,
                      stalk_frame_id=None, acc_spoof_button=None, foot=False):
    button_events = []
    # Speed control works in Drive only. In the other gears a pull gives steering.
    long_control_allowed = long_control_allowed and gear_shifter == GearShifter.drive
    pedal_long_allowed = pedal_long_allowed and long_control_allowed

    # Stalk-spoof intent flags are single-frame events. Clear at the top so
    # downstream consumers (StockCCSpoofer) see them only on the frame they
    # are produced.
    self.preap_cc_cancel_needed = False
    self.preap_cc_engage_needed = False

    self._keep_max_waits(curr_time_ms, v_ego, speed_units, real_brake_pressed)

    # Held driver cancel that landed inside our spoof echo window: honor
    # it as soon as the window passes while still held (audit 1b).
    if self.pending_driver_cancel:
      if cruise_buttons != CruiseButtons.CANCEL:
        self.pending_driver_cancel = False
      elif not cancel_spoof_ms or curr_time_ms - cancel_spoof_ms >= SPOOF_ECHO_WINDOW_MS:
        self.pending_driver_cancel = False
        be = self._make_button_event(CruiseButtons.CANCEL, CruiseButtons.IDLE, curr_time_ms,
                                     v_ego, speed_units, use_pedal, 0, 0, di_cruise_set_units, max_cap_units, di_cruise_state)
        return [be]

    # A press that began right after our own step looks like its echo. Still
    # held after the echo window, it is the driver.
    if self.pending_driver_step is not None:
      if cruise_buttons != self.pending_driver_step:
        self.pending_driver_step = None
      elif curr_time_ms - acc_spoof_ms >= SPOOF_ECHO_WINDOW_MS:
        self.pending_driver_step = None
        prev_cruise_buttons = CruiseButtons.IDLE

    # The maximum moves by as much as the set speed did, not to the set speed:
    # behind a slower car that is far below the maximum, and one tap down made
    # 75 into 67.
    if di_cruise_state != "ENABLED":
      self.move_from = None  # a set speed from after cruise was off is not what this press did
    self._watch_held_down(cruise_buttons, curr_time_ms, stalk_frame_id)
    if self.driver_max_units is not None and curr_time_ms < self.driver_move_until_ms:
      self._follow_driver_move(di_cruise_set_units if di_cruise_state == "ENABLED" else None, speed_units, curr_time_ms)

    if self.push.on:
      self._update_push(cruise_buttons, curr_time_ms, v_ego, speed_units, use_pedal, acc_spoof_ms, acc_spoof_button, cancel_spoof_ms,
                        di_cruise_set_units if di_cruise_state in ("ENABLED", "OVERRIDE") and di_cruise_set_units else None,
                        stalk_frame_id if stalk_frame_id is not None else curr_time_ms, foot, max_cap_units)

    # MAIN button: rising edge only. The panda ignores a pull while the gear is unknown.
    if (cruise_buttons == CruiseButtons.MAIN and prev_cruise_buttons != CruiseButtons.MAIN and
        gear_is_known(gear_shifter)):
      carlog.debug("STALK MAIN | cruiseEnabled=%s enableLong=%s pending=%s pedal=%s doublePull=%s",
                   self.cruiseEnabled, self.enableLongControl, self.pending_enable,
                   use_pedal, self.enableDoublePull)
      if self.enableDoublePull:
        self._handle_double_pull(curr_time_ms, v_ego, speed_units,
                                 use_pedal, pedal_long_allowed, long_control_allowed,
                                 di_cruise_state, di_cruise_set_units)
      else:
        carlog.debug("STALK single-pull engage — full control")
        self.cruiseEnabled = True
        self.pending_enable = False
        self.enableLongControl = long_control_allowed
        self.enableJustCC = not long_control_allowed
        if pedal_long_allowed:
          self.pedal_speed_kph = self._capture_target_speed(v_ego, speed_units)
        else:
          self.pedal_speed_kph = 0.0
          if not use_pedal and long_control_allowed:
            self._capture_driver_max(v_ego, speed_units, curr_time_ms,
                                     di_cruise_set_units if di_cruise_state == "ENABLED" else None)
          if not use_pedal and long_control_allowed and di_cruise_state == "STANDBY":
            self.preap_cc_engage_needed = True
            self.preap_last_cc_spoof_ms = curr_time_ms

    if cruise_buttons != prev_cruise_buttons:
      be = self._make_button_event(cruise_buttons, prev_cruise_buttons, curr_time_ms,
                                   v_ego, speed_units, use_pedal, acc_spoof_ms, cancel_spoof_ms,
                                   di_cruise_set_units, max_cap_units, di_cruise_state, acc_spoof_button)
      button_events.append(be)

    # Double-pull window expired
    if self.pending_enable:
      if curr_time_ms - self.stalk_pull_time_ms > self.double_pull_window_ms:
        self.pending_enable = False

    # Brake behaviour ("Steering stays on", on by default):
    # - toggle OFF: brake turns steering and speed control off.
    # - toggle ON + keep: brake drops speed control only, steering stays.
    #   Without a pedal box the car's own cruise goes off with the brake, and
    #   stalk_acc.py stops at once. enableLongControl has to stay as it is there:
    #   it is what brings cruise back after a stop at a light.
    # - toggle ON + pause: like keep above the pause speed; brake held
    #   at/below the pause speed turns steering off too.
    # - toggle ON + off: brake turns steering and speed control off.
    # The panda hardcodes brake_pressed=false for this car, so this state
    # machine is where the driver's brake press is honoured.
    brake_rising_edge = real_brake_pressed and not self.preap_brake_pressed_prev
    if not real_brake_pressed:
      self.brake_pause_armed = False
    if self.cruiseEnabled and brake_rising_edge:
      behavior = clamp_brake_behavior(brake_behavior) if steering_stays_on else BRAKE_STEERING_OFF
      if behavior == BRAKE_STEERING_OFF or (behavior == BRAKE_PAUSE_BELOW_SPEED and v_ego <= steering_pause_speed_ms):
        carlog.debug("BRAKE rising edge — steering and speed control off")
        self._disengage_all(curr_time_ms, di_cruise_state)
      else:
        carlog.debug("BRAKE rising edge — dropping speed control, steering stays on")
        if use_pedal and self.enableLongControl:
          self._drop_longitudinal()
        self.brake_pause_armed = behavior == BRAKE_PAUSE_BELOW_SPEED
    elif (self.cruiseEnabled and real_brake_pressed and self.brake_pause_armed
          and v_ego <= steering_pause_speed_ms):
      carlog.debug("BRAKE held at/below pause speed — steering off")
      self._disengage_all(curr_time_ms, di_cruise_state)
    self.preap_brake_pressed_prev = real_brake_pressed
    self.prev_set_units = float(di_cruise_set_units) if di_cruise_state == "ENABLED" and di_cruise_set_units else None

    return button_events

  def _update_push(self, lever, now_ms, v_ego, speed_units, use_pedal, acc_spoof_ms, acc_spoof_button, cancel_spoof_ms,
                   set_units, frame_id, foot, cap):
    """The maximum goes by stalk_push.py instead of counting 5 for a full push."""
    following = self.cruiseEnabled and self.enableLongControl and not use_pedal
    sent_ms = cancel_spoof_ms if lever == CruiseButtons.CANCEL else acc_spoof_ms if lever == acc_spoof_button else 0
    if not following:
      self.push.reset()
      return
    self.driver_max_units = self.push.update(
      lever=lever, frame_id=frame_id, own_echo=bool(sent_ms) and now_ms - sent_ms < SPOOF_ECHO_WINDOW_MS, now_ms=now_ms,
      maximum=self.driver_max_units, set_units=float(set_units) if set_units else None, prev_set=self.prev_set_units,
      units=speed_units, v_units=v_ego * (CV.MS_TO_MPH if speed_units == "MPH" else CV.MS_TO_KPH), foot=foot, cap=cap)
    self.driver_moved_ms += self.push.moved * (CV.MPH_TO_MS if speed_units == "MPH" else CV.KPH_TO_MS)

  def openpilot_off(self):
    """openpilot ended control by itself, as when the car's messages stop for a moment, or never took the pull.

    This stayed engaged then: MAX stayed on the screen, nobody followed, and a pull
    was no new engagement. Now the next pull starts afresh, at the present speed.
    """
    self._reset_control()
    self.kept_max_units = None

  def _reset_control(self):
    self.cruiseEnabled = False
    self.enableLongControl = False
    self.enableJustCC = False
    self.pending_enable = False
    self.pedal_speed_kph = 0.0
    self.driver_max_units = None
    self.stalk_pull_time_ms = 0
    self.prev_stalk_pull_time_ms = -1000
    self.pending_cancel_at_ms = 0

  def _drop_longitudinal(self):
    self.longCtrlEvent = "pccDisabled"
    self.enableLongControl = False
    self.enableJustCC = True
    self.pending_enable = False
    self.pedal_speed_kph = 0.0

  def go_after_stop(self, target_kph):
    """Stop and go (stop_go.py): speed control back on after the driver's brake, with the maximum from before it."""
    if not self.cruiseEnabled or self.preap_brake_pressed_prev:
      return
    self.enableLongControl = True
    self.enableJustCC = False
    self.pedal_speed_kph = float(target_kph)

  def hold_off_for_brake(self):
    """Stop and go: a pull while the driver still brakes waits for the foot to come off."""
    if self.enableLongControl:
      self._drop_longitudinal()

  def _disengage_all(self, curr_time_ms, di_cruise_state="OFF"):
    """Brake turned everything off. Keep the driver's maximum for a
    later pull, like a firm-steering disengage does."""
    self.keep_driver_max(curr_time_ms)
    if self.enableLongControl:
      self.longCtrlEvent = "pccDisabled"
    self.cruiseEnabled = False
    self.enableLongControl = False
    self.enableJustCC = False
    self.pending_enable = False
    self.pedal_speed_kph = 0.0
    self.driver_max_units = None
    self.brake_pause_armed = False
    if di_cruise_state == "ENABLED":  # stock cruise should drop on brake; make sure
      self.preap_cc_cancel_needed = True

  def check_can_engage(self, seatbelt_unlatched):
    """Check engagement prerequisites. Resets state if blocked. Doors and gears never block."""
    if seatbelt_unlatched and self.cruiseEnabled:
      carlog.debug("ENGAGE BLOCKED: seatbelt")
      self.cruiseEnabled = False
      self.enableLongControl = False
      self.enableJustCC = False
      self.pending_enable = False
    return not seatbelt_unlatched

  def handle_gear(self, gear_shifter, di_cruise_state="OFF"):
    """Leaving Drive ends speed control and keeps steering.

    A gear that briefly reads unknown changes nothing here. Until it is known
    again, the car controller and the panda send no speed or steering commands.
    """
    if not gear_is_known(gear_shifter) or gear_shifter == GearShifter.drive or not self.enableLongControl:
      return
    self.enableLongControl = False
    self.enableJustCC = True
    self.pending_enable = False
    self.pedal_speed_kph = 0.0
    self.driver_max_units = None
    self.kept_max_units = None
    self.stalk_pull_time_ms = 0
    self.prev_stalk_pull_time_ms = -1000
    self.longCtrlEvent = "pccDisabled"
    self.preap_cc_engage_needed = False
    if di_cruise_state == "ENABLED":  # the car should have dropped it already
      self.preap_cc_cancel_needed = True

  def _capture_driver_max(self, v_ego, speed_units, curr_time_ms, cruise_set_units=None):
    # Cruise that was already on: the set speed on the cluster is the driver's
    # maximum. Otherwise the engage spoof sets cruise at current speed.
    if cruise_set_units:
      max_units = float(cruise_set_units)
    else:
      to_units = CV.MS_TO_MPH if speed_units == "MPH" else CV.MS_TO_KPH
      max_units = float(round(v_ego * to_units))
    if self.kept_max_units is not None and curr_time_ms <= self.kept_max_until_ms:
      max_units = max(max_units, self.kept_max_units)
    self.driver_max_units = max_units
    self.driver_move_until_ms = -1

  def _watch_held_down(self, lever, now_ms, frame_id):
    """Is the driver holding the lever down? Goes by the stalk's own frames: with none coming it is not held."""
    if frame_id is not None and frame_id == self.move_frame_id:
      return
    self.move_frame_id = frame_id
    if not CruiseButtons.is_decel(lever):
      self.move_down_since_ms = None
    elif self.move_down_since_ms is None:
      self.move_down_since_ms = now_ms
    elif now_ms - self.move_down_since_ms >= MOVE_HELD_MS:
      self.move_held_until_ms = now_ms + MOVE_ANSWER_MS
      if now_ms < self.driver_move_until_ms:
        self.driver_move_until_ms = now_ms + DRIVER_MOVE_SYNC_MS

  def _follow_driver_move(self, set_units, speed_units, now_ms):
    delta = self.move_count
    if self.move_from is not None and set_units:
      moved = float(set_units) - self.move_from
      if moved * delta > 0:
        if delta < 0 and now_ms < self.move_held_until_ms:
          self.move_count = min(self.move_count, moved)  # the car repeats a held lever
          delta = moved
        else:  # never more than was pressed
          delta = min(moved, delta) if delta > 0 else max(moved, delta)
    self.driver_max_units = min(250.0, max(0.0, self.move_base + delta))
    self.driver_moved_ms += (delta - self.move_counted) * (CV.MPH_TO_MS if speed_units == "MPH" else CV.KPH_TO_MS)
    self.move_counted = delta

  def _handle_double_pull(self, curr_time_ms, v_ego, speed_units,
                          use_pedal, pedal_long_allowed, long_control_allowed,
                          di_cruise_state="OFF", di_cruise_set_units=None):
    self.prev_stalk_pull_time_ms = self.stalk_pull_time_ms
    self.stalk_pull_time_ms = curr_time_ms
    double_pull = (self.stalk_pull_time_ms - self.prev_stalk_pull_time_ms) < self.double_pull_window_ms

    if double_pull:
      self.pending_cancel_at_ms = 0
      carlog.debug("STALK double-pull (dt=%dms)", self.stalk_pull_time_ms - self.prev_stalk_pull_time_ms)
      self.cruiseEnabled = True
      self.pending_enable = False
      self.enableLongControl = long_control_allowed
      self.enableJustCC = not long_control_allowed
      if pedal_long_allowed:
        self.longCtrlEvent = "pccEnabled"
        self.pedal_speed_kph = self._capture_target_speed(v_ego, speed_units)
      else:
        self.pedal_speed_kph = 0.0
        if not use_pedal and long_control_allowed:
          # Never the cluster's set speed here: the first pull switched cruise
          # off, and the car answers the second one by resuming its OLD set
          # speed (video 2026-12-23: 31 at 47 mph, so the car slowed right down).
          self._capture_driver_max(v_ego, speed_units, curr_time_ms)
        # Always fire engage_needed on a no-pedal double-pull. The first pull
        # already fired an immediate cancel; even if di_cruise_state still
        # reads ENABLED at this frame (CAN lag — DI hasn't observed the cancel
        # yet), our cancel is in-flight and will land within ~100ms, dropping
        # DI to STANDBY. The spoofer's ENGAGING phase exits cleanly if DI is
        # observed ENABLED on any frame, so a no-op retry costs nothing.
        if not use_pedal and long_control_allowed:
          self.preap_cc_engage_needed = True
          self.preap_last_cc_spoof_ms = curr_time_ms
    else:
      carlog.debug("STALK first pull — lateral only (window=%dms)", self.double_pull_window_ms)
      was_long_active = self.enableLongControl
      self.cruiseEnabled = True
      self.enableLongControl = False
      self.enableJustCC = True
      self.pedal_speed_kph = 0.0
      self.pending_enable = True
      if was_long_active:
        self.longCtrlEvent = "pccDisabled"
      # No-pedal: the driver's physical MAIN pull engages stock CC at the DI
      # whenever it's armed (STANDBY → ENABLED on the same pull). Fire the
      # cancel immediately so unintended CC engagement is killed within ~100 ms
      # (CANCEL_DELAY_FRAMES + frame slot alignment in the spoofer). A
      # subsequent second pull within the window will set engage_needed and
      # the spoofer will re-engage via SET_ACCEL — visible briefly as a
      # cancel-then-engage flicker, which is the safety-favoring tradeoff.
      if not use_pedal:
        self.preap_cc_cancel_needed = True
        self.preap_last_cc_spoof_ms = curr_time_ms

  def _make_button_event(self, cruise_buttons, prev_cruise_buttons, curr_time_ms,
                         v_ego, speed_units, use_pedal, acc_spoof_ms=0, cancel_spoof_ms=0,
                         di_cruise_set_units=None, max_cap_units=None, di_cruise_state="ENABLED", acc_spoof_button=None):
    be = structs.CarState.ButtonEvent()
    be.pressed = cruise_buttons != CruiseButtons.IDLE
    state = cruise_buttons if be.pressed else prev_cruise_buttons

    if state == CruiseButtons.MAIN:
      be.type = ButtonType.setCruise
      if be.pressed:
        self.last_stalk_non_cancel_ms = curr_time_ms

    elif state == CruiseButtons.CANCEL:
      # Suppress only the echo of our own spoofed CANCEL, timed from its
      # actual TX (cancel_spoof_ms, set by StockCCSpoofer). No window keyed
      # off the engage pull: a fresh driver cancel always wins. A held
      # cancel repeats with fresh frames and is honored once this short
      # echo window passes.
      is_echo = bool(cancel_spoof_ms) and 0 <= (curr_time_ms - cancel_spoof_ms) < SPOOF_ECHO_WINDOW_MS
      if not is_echo:
        carlog.debug("STALK CANCEL — disabling all control")
        be.type = ButtonType.cancel
        was_long_active = self.enableLongControl
        self.cruiseEnabled = False
        self.enableLongControl = False
        self.enableJustCC = False
        self.pending_enable = False
        self.pedal_speed_kph = 0.0
        self.driver_max_units = None
        self.kept_max_units = None
        self.stalk_pull_time_ms = 0
        self.prev_stalk_pull_time_ms = -1000
        self.pending_cancel_at_ms = 0
        if was_long_active:
          self.longCtrlEvent = "pccDisabled"
      else:
        be.type = ButtonType.unknown
        if be.pressed:
          self.pending_driver_cancel = True

    elif CruiseButtons.is_accel(state) or CruiseButtons.is_decel(state):
      # Our own stalk-ACC step echoing back must not look like the driver
      # changing the maximum speed. Another lever than ours is the driver at once,
      # as in the panda: a tap down while following steps up used to be lost.
      if (acc_spoof_ms and (curr_time_ms - acc_spoof_ms) < SPOOF_ECHO_WINDOW_MS and
          (acc_spoof_button is None or state == acc_spoof_button)):
        be.type = ButtonType.unknown
        if be.pressed:
          self.pending_driver_step = state
        return be
      if be.pressed:
        self.last_driver_stalk_ms = curr_time_ms
        # Real driver up/down (our spoof echo returned above) moves the
        # driver maximum by the same step the DI applies natively.
        if self.push.on:
          self.kept_max_units = None  # the maximum itself: see _update_push
        elif not use_pedal and self.cruiseEnabled and self.enableLongControl:
          step = 5.0 if state in (CruiseButtons.RES_ACCEL_2ND, CruiseButtons.DECEL_2ND) else 1.0
          base = self.driver_max_units
          if base is None:
            base = float(di_cruise_set_units) if di_cruise_set_units else 0.0
          self.kept_max_units = None
          set_units = float(di_cruise_set_units) if di_cruise_state == "ENABLED" and di_cruise_set_units else None
          if curr_time_ms >= self.driver_move_until_ms:
            # down from what counts now, or taps above the top speed setting do nothing
            self.move_base = min(base, max_cap_units) if max_cap_units and CruiseButtons.is_decel(state) else base
            self.move_from = self.prev_set_units
            self.move_count = self.move_counted = 0.0
          self.move_count += -step if CruiseButtons.is_decel(state) else step
          self.driver_move_until_ms = curr_time_ms + DRIVER_MOVE_SYNC_MS
          self._follow_driver_move(set_units, speed_units, curr_time_ms)
      if CruiseButtons.is_accel(state):
        be.type = ButtonType.accelCruise
      else:
        be.type = ButtonType.decelCruise
      if be.pressed and CruiseButtons.is_accel(state):
        self.last_stalk_non_cancel_ms = curr_time_ms
        # No-pedal: the DI handles speed adjust natively from the driver's
        # direct stalk message — NAP stays out. Only mutate our target when
        # we own longitudinal (pedal mode, long active).
        if use_pedal and self.enableLongControl:
          speed_uom_kph = CV.MPH_TO_KPH if speed_units == "MPH" else 1.0
          actual_kph = int(v_ego * CV.MS_TO_KPH / speed_uom_kph + 0.5) * speed_uom_kph
          if state == CruiseButtons.RES_ACCEL:
            self.pedal_speed_kph = max(self.pedal_speed_kph, actual_kph) + speed_uom_kph
          else:
            self.pedal_speed_kph = max(self.pedal_speed_kph, actual_kph) + 5 * speed_uom_kph
          self.pedal_speed_kph = min(self.pedal_speed_kph, 270.0)

      if be.pressed and CruiseButtons.is_decel(state):
        self.last_stalk_non_cancel_ms = curr_time_ms
        if use_pedal and self.enableLongControl:
          speed_uom_kph = CV.MPH_TO_KPH if speed_units == "MPH" else 1.0
          if state == CruiseButtons.DECEL_SET:
            self.pedal_speed_kph -= speed_uom_kph
          else:
            self.pedal_speed_kph -= 5 * speed_uom_kph
          self.pedal_speed_kph = max(self.pedal_speed_kph, 0.0)

    else:
      be.type = ButtonType.unknown

    return be

  @staticmethod
  def _capture_target_speed(v_ego, speed_units):
    speed_uom_kph = CV.MPH_TO_KPH if speed_units == "MPH" else 1.0
    current_speed_kph = int(v_ego * CV.MS_TO_KPH / speed_uom_kph + 0.5) * speed_uom_kph
    return max(current_speed_kph, 0.0)
