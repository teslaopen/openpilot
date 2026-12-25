"""Stock-CC stalk spoofer (engage/cancel + stalk-ACC speed steps).

Translates engagement-FSM stalk intent (CS.preap_cc_cancel_needed,
CS.preap_cc_engage_needed) into 0x45 STW_ACTN_RQ CAN frames the Tesla DI obeys.
Owns the cancel-pending and ENGAGING state machines, the DI-cruiseState edge
events for teslaCCEngaged/Disengaged, and the cadence/timing of spoof TX.

Independent of pedal mode: runs every carcontroller tick. The pedal-control
side and this module communicate exclusively through CarState flags so
neither has to reach into the other's state.
"""
import time

from opendbc.car.carlog import carlog
from opendbc.car.tesla.values import CruiseButtons


# Phases
_PHASE_IDLE = 0
_PHASE_ENGAGING = 1

# Delay between cancel-pending becoming true and CANCEL hitting the bus.
# Lets pedal mode (when engaging) establish control before the DI drops.
CANCEL_DELAY_FRAMES = 10  # 100 ms at 100 Hz

# Max time to keep retrying SET_ACCEL before giving up. The DI may stay in
# STANDBY (e.g. below min cruise speed) and never accept the engage.
CC_ENGAGE_TIMEOUT_FRAMES = 50  # 500 ms at 100 Hz

# The driver's own pull makes the car resume its OLD set speed: 31 mph while
# driving 47 (video, 2026-12-23). Then switch cruise off and set it again with
# the lever up, which takes the present speed. Once per engage: if the car still
# picks another speed, stalk_acc.py steps it there.
WRONG_SPEED_UNITS = {"MPH": 3.0, "KPH": 5.0}
WRONG_SPEED_SLOTS = 2
# The panda takes only one of our cancels per second as our own echo; a second
# one would count as the driver's cancel and end steering.
CANCEL_SPACING_FRAMES = 110
# A cancel needs this long to show in DI_state: "on" before that is old news.
CANCEL_LAND_FRAMES = 30
CRUISE_ON = ("ENABLED", "OVERRIDE")
# The drive unit has given up on cruise ("Cruise control disabled" on the cluster).
# It stays so until the car is restarted, and pressing on at it can't help.
CRUISE_FAULT = ("FAULT", "PRE_FAULT")
# The car takes no set below 18 mph. A double pull at 10 mph used to send five of
# them in half a second all the same.
SET_FROM = {"MPH": 17.5, "KPH": 28.5}


class StockCCSpoofer:
  """Stalk-spoof state machine. One TX slot per `frame % 10 == 0`."""

  def __init__(self):
    self.cc_engage_phase = _PHASE_IDLE
    self.cc_engage_start_frame = 0
    self.speed_corrected = False
    self.wrong_speed_slots = 0
    self.cancel_tx_frame = -1_000_000
    self.cancel_pending = False
    self.cancel_frame = -1_000_000
    self.prev_di_cc_engaged = False
    self.pending_step_button = None  # latched stalk-ACC step awaiting TX slot
    self.pcc_event = None
    # How far ahead of the newest real stalk frame ours is counted (body.py)
    self.counter_step = lambda counter: 1

  @property
  def busy(self):
    """A cruise frame is about to go out."""
    return self.engaging or self.cancel_pending or self.pending_step_button is not None

  @property
  def engaging(self):
    return self.cc_engage_phase == _PHASE_ENGAGING

  @staticmethod
  def _wrong_speed(CS):
    set_units, v_units = getattr(CS, "di_cruise_set_units", None), getattr(CS, "preap_v_units", None)
    if not set_units or v_units is None:
      return False
    return abs(set_units - v_units) > WRONG_SPEED_UNITS.get(getattr(CS, "speed_units", "MPH"), 3.0)

  @staticmethod
  def _too_slow(CS):
    v_units = getattr(CS, "preap_v_units", None)
    return v_units is not None and v_units < SET_FROM.get(getattr(CS, "speed_units", "MPH"), SET_FROM["MPH"])

  def update(self, CS, frame, tesla_can, can_bus_party):
    can_sends = []

    # --- Bridge engagement-FSM intent to internal state ---
    if getattr(CS, "preap_cc_cancel_needed", False):
      self.pending_step_button = None
      self.cancel_pending = True
      self.cancel_frame = frame
      # Cancel beats engage: abort any in-flight ENGAGING.
      self.cc_engage_phase = _PHASE_IDLE
      CS.preap_cc_cancel_needed = False

    if getattr(CS, "preap_cc_engage_needed", False) and self.cc_engage_phase == _PHASE_IDLE:
      self.cc_engage_phase = _PHASE_ENGAGING
      self.cc_engage_start_frame = frame
      self.speed_corrected = False
      self.wrong_speed_slots = 0
      carlog.debug("StockCC: ENGAGING (di=%s)", getattr(CS, "di_cruise_state", "OFF"))
      CS.preap_cc_engage_needed = False

    # Latch stalk-ACC step: StalkACC returns a button for ONE frame, but TX
    # only happens on frame % 10 == 0 slots and carcontroller clears
    # CS.preap_acc_step_button next frame -- without latching, ~90% of steps
    # were dropped before reaching the bus (set speed never changed).
    if getattr(CS, "preap_acc_step_button", None) is not None:
      self.pending_step_button = CS.preap_acc_step_button
      CS.preap_acc_step_button = None

    # Outside Drive only CANCEL may go out (the panda blocks the rest too)
    if not getattr(CS, "preap_in_drive", True):
      self.pending_step_button = None
      self.cc_engage_phase = _PHASE_IDLE

    # Brake, cancel or firm steering while switching cruise on: leave it off
    if getattr(CS, "real_brake_pressed", False) or not getattr(CS, "enableLongControl", True):
      self.cc_engage_phase = _PHASE_IDLE
    if getattr(CS, "di_cruise_state", "OFF") in CRUISE_FAULT:
      if self.engaging:
        carlog.warning("StockCC: the car's cruise has a fault, not asking for it")
      self.cc_engage_phase = _PHASE_IDLE
      self.pending_step_button = None
    if self.engaging:
      self.pending_step_button = None
    stale = getattr(CS, "preap_cruise_stale", False)  # what cruise does now is not known: wait, a cancel may go
    if stale:
      self.pending_step_button = None

    # --- TX one frame per slot (frame % 10 == 0, i.e. every 100 ms) ---
    cancel_ready = (frame - self.cancel_frame) >= CANCEL_DELAY_FRAMES
    if self.cancel_pending and cancel_ready and frame % 10 == 0:
      sent = self._send(CS, tesla_can, can_bus_party, CruiseButtons.CANCEL)
      if sent is not None:
        can_sends.append(sent)
        # Actual TX time: engagement/panda echo suppression keys off this,
        # never off the driver's engage pull.
        CS.preap_cancel_last_spoof_ms = int(time.time() * 1000)
        self.cancel_tx_frame = frame
        self.cancel_pending = False
    elif self.pending_step_button is not None and frame % 10 == 0:
      # Stalk-ACC one-unit speed step (stalk_acc.py decides, panda bounds).
      button = self.pending_step_button
      self.pending_step_button = None
      sent = self._send(CS, tesla_can, can_bus_party, button)
      if sent is not None:
        can_sends.append(sent)
        CS.preap_acc_last_spoof_ms = int(time.time() * 1000)
        CS.preap_acc_last_spoof_button = button
        carlog.warning("StockCC: stalk step TX button=%s di=%s set=%s frame=%d",
                       button, getattr(CS, "di_cruise_state", "?"),
                       getattr(CS, "di_cruise_set_units", "?"), frame)
      else:
        carlog.warning("StockCC: stalk step DROPPED (no STW frame) button=%s", button)
    elif self.cc_engage_phase == _PHASE_ENGAGING and frame % 10 == 0:
      di_state = getattr(CS, "di_cruise_state", "OFF")
      timed_out = (frame - self.cc_engage_start_frame) >= CC_ENGAGE_TIMEOUT_FRAMES
      if di_state in CRUISE_ON and frame - self.cancel_tx_frame < CANCEL_LAND_FRAMES:
        pass  # our cancel is still on its way
      elif di_state in CRUISE_ON and self._wrong_speed(CS) and not self.speed_corrected:
        self.wrong_speed_slots += 1
        if self.wrong_speed_slots >= WRONG_SPEED_SLOTS and frame - self.cancel_tx_frame >= CANCEL_SPACING_FRAMES:
          sent = self._send(CS, tesla_can, can_bus_party, CruiseButtons.CANCEL)
          if sent is not None:
            can_sends.append(sent)
            CS.preap_cancel_last_spoof_ms = int(time.time() * 1000)
            self.cancel_tx_frame = frame
            carlog.warning("StockCC: cruise resumed at %s while driving %.0f, setting it again",
                           CS.di_cruise_set_units, CS.preap_v_units)
          self.speed_corrected = True
          self.cc_engage_start_frame = frame
      elif di_state in CRUISE_ON:
        carlog.debug("StockCC: ENABLED — exiting ENGAGING")
        self.cc_engage_phase = _PHASE_IDLE
      elif timed_out:
        carlog.warning("StockCC: engage timeout after %d frames",
                       frame - self.cc_engage_start_frame)
        self.cc_engage_phase = _PHASE_IDLE
      elif not (stale or self._too_slow(CS)):
        sent = self._send(CS, tesla_can, can_bus_party, CruiseButtons.SET_ACCEL)
        if sent is not None:
          can_sends.append(sent)
          CS.preap_acc_last_spoof_ms = int(time.time() * 1000)  # its echo is not the driver
          CS.preap_acc_last_spoof_button = CruiseButtons.SET_ACCEL

    # --- Edge events for teslaCCEngaged / teslaCCDisengaged ---
    di_cc_engaged = getattr(CS, "di_cruise_state", "OFF") == "ENABLED"
    if di_cc_engaged and not self.prev_di_cc_engaged:
      self.pcc_event = "teslaCCEngaged"
    elif not di_cc_engaged and self.prev_di_cc_engaged:
      self.pcc_event = "teslaCCDisengaged"
    else:
      self.pcc_event = None
    self.prev_di_cc_engaged = di_cc_engaged

    return can_sends

  def stop_engaging(self):
    self.cc_engage_phase = _PHASE_IDLE

  def _send(self, CS, tesla_can, can_bus_party, button):
    msg_stw = getattr(CS, "msg_stw_actn_req", None)
    if msg_stw is None:
      return None
    real = int(msg_stw.get("MC_STW_ACTN_RQ", 0))
    counter = (real + self.counter_step(real)) % 16
    return tesla_can.create_action_request(button, can_bus_party, counter, msg_stw)
