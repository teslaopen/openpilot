"""Single wipes and dipped beams, asked for by the camera (selfdrive/glass).

Wipes are one press of the button at the end of the left lever, sent as a copy
of the driver's own stalk frame. Cruise uses the same message, so a wipe waits
for any cruise business and never carries a cruise lever value.

The beam lever on this car stays where it is put: away from the driver is high
beams. Sending the other position between the real frames would make the lamps
flicker. So the lever is left alone, and DAS_bodyControls asks for low beams
while it is at high, as the Autopilot cars do. Nothing here can turn high beams
on: with the lever at low, or this off, the car is as it always was.
"""
from opendbc.car.carlog import carlog
from opendbc.car.tesla.values import CruiseButtons

FRESH_FRAMES = 25          # 0.25 s: a stalk frame older than this is not copied
WIPE_WAIT_FRAMES = 100     # a wipe that could not go out in 1 s is dropped
WIPE_GAP_FRAMES = 110      # panda: PREAP_WIPE_GAP_US
CRUISE_QUIET_FRAMES = 15   # after a cruise frame of ours
LEVER_QUIET_FRAMES = 100   # after the driver used the cruise lever
KNOB_RUNNING = (5, 6, 7)   # STAGE1, STAGE2, SNA: the wipers already run, or the switch is not known

BEAM_PERIOD_FRAMES = 50    # Autopilot sends this message twice a second
BEAM_MIN_FRAMES = 10       # a change goes out sooner
BEAM_ANSWER_FRAMES = 200   # high beams still on this long after asking for low
REPORT_FRAMES = 300        # BODY_R1 seen this recently

REASON_CAR = 1             # HIGH_BEAM_OFF_REASON_MOVING_VISION_TARGET
REASON_NONE = 0


class BodyControls:
  def __init__(self):
    self.frame = 0
    self.counter = None          # of the newest real stalk frame
    self.stalk_frame = -10_000
    self.lever_frame = -10_000
    self.cruise_tx_frame = -10_000
    self.wipe_count = None       # last one asked for, None until the first is seen
    self.wipe_asked_frame = None
    self.wipe_tx_frame = -10_000
    self.wipe_tx_counter = None
    self.beam_tx_frame = -10_000
    self.beam_counter = 0
    self.beam_last = None
    self.dip_since = None
    self.our_wipes = 0
    self.not_dipping = False

  def cruise_counter_step(self, counter):
    """Steps a cruise frame must be ahead of the newest real frame: past a wipe the car has just seen."""
    recent = self.frame - self.wipe_tx_frame < 20
    return 2 if recent and self.wipe_tx_counter == (counter + 1) % 16 else 1

  def update(self, CS, frame, tesla_can, bus, wipers_on, beams_on, wipe_count, beams, cruise_busy, cruise_sent):
    self.frame = frame
    stw = getattr(CS, "msg_stw_actn_req", None)
    if stw is None:
      return []
    counter = int(stw["MC_STW_ACTN_RQ"])
    new_stalk = self.counter is not None and counter != self.counter
    if new_stalk:
      self.stalk_frame = frame
    self.counter = counter
    if int(stw["SpdCtrlLvr_Stat"]) != CruiseButtons.IDLE:
      self.lever_frame = frame
    if cruise_sent:
      self.cruise_tx_frame = frame

    out = []
    in_drive = bool(getattr(CS, "preap_in_drive", False))
    wipe = self._wipe(stw, new_stalk, in_drive and wipers_on, wipe_count, cruise_busy or cruise_sent)
    if wipe:
      out.append(tesla_can.create_wipe_request(bus, stw))
    dip = self._beam(CS, stw, in_drive and beams_on, beams)
    if dip is not None:
      out.append(tesla_can.create_beam_request(bus, self.beam_counter, dip, REASON_CAR if dip else REASON_NONE))
      self.beam_counter = (self.beam_counter + 1) % 16
    return out

  def _wipe(self, stw, new_stalk, on, wipe_count, cruise_busy):
    # a restarted camera process counts from zero again: that is not a wipe
    if self.wipe_count is not None and 0 < (wipe_count - self.wipe_count) % 256 <= 3:
      self.wipe_asked_frame = self.frame
    self.wipe_count = wipe_count
    if not on or (self.wipe_asked_frame is not None and self.frame - self.wipe_asked_frame > WIPE_WAIT_FRAMES):
      self.wipe_asked_frame = None
    if self.wipe_asked_frame is None or not new_stalk or cruise_busy:
      return False
    if (self.frame - self.lever_frame < LEVER_QUIET_FRAMES or self.frame - self.cruise_tx_frame < CRUISE_QUIET_FRAMES or
        self.frame - self.wipe_tx_frame < WIPE_GAP_FRAMES):
      return False
    if int(stw["WprWashSw_Psd"]) != 0 or int(stw["WprSw6Posn"]) in KNOB_RUNNING:
      self.wipe_asked_frame = None  # the driver is wiping
      return False
    self.wipe_asked_frame = None
    self.wipe_tx_frame = self.frame
    self.wipe_tx_counter = (int(stw["MC_STW_ACTN_RQ"]) + 1) % 16
    self.our_wipes += 1
    carlog.info("body: single wipe")
    return True

  def _beam(self, CS, stw, on, beams):
    """True: ask for low beams now. False: say there is no reason to. None: send nothing."""
    lever_high = int(stw["HiBmLvr_Stat"]) == 1 and self.frame - self.stalk_frame < FRESH_FRAMES
    if not on or not lever_high or beams == "none":
      self.beam_last = self.dip_since = None
      self.not_dipping = False
      return None
    dip = beams != "clear"
    if not dip:
      self.dip_since = None
      self.not_dipping = False
    else:
      self.dip_since = self.frame if self.dip_since is None else self.dip_since
      self.not_dipping = (getattr(CS, "preap_beams_reported", False) and CS.preap_high_beams and
                          self.frame - self.dip_since > BEAM_ANSWER_FRAMES)
    since = self.frame - self.beam_tx_frame
    if since < (BEAM_PERIOD_FRAMES if dip == self.beam_last else BEAM_MIN_FRAMES):
      return None
    if self.beam_last is None and not dip:
      # nothing was dipped: stay silent until there is a reason
      return None
    self.beam_tx_frame = self.frame
    self.beam_last = dip
    return dip


class BodyState:
  """What the car says about its lamps and wiper switch, for the log and selfdrive/glass."""
  def __init__(self):
    self.tip_prev = 0
    self.driver_wipes = 0
    self.reported_ms = None
    self.last_report_ns = 0

  def update(self, cs, ret, stw, body_r1, report_ns, now_ms):
    if report_ns > self.last_report_ns:
      self.last_report_ns = report_ns
      self.reported_ms = now_ms
    cs.preap_beams_reported = self.reported_ms is not None and now_ms - self.reported_ms < REPORT_FRAMES * 10
    cs.preap_high_beams = bool(body_r1["HiBm_On"])
    tip = int(stw["WprWashSw_Psd"])
    if tip in (1, 2) and self.tip_prev == 0:
      self.driver_wipes = (self.driver_wipes + 1) % 65536
    self.tip_prev = tip
    b = ret.preapBody
    b.beamLever = int(stw["HiBmLvr_Stat"]) == 1
    b.highBeams = cs.preap_high_beams
    b.reported = cs.preap_beams_reported
    b.wiperSwitch = int(stw["WprSw6Posn"])
    b.driverWipes = self.driver_wipes
    b.ourWipes = getattr(cs, "preap_our_wipes", 0) % 65536
    b.beamsNotDipping = bool(getattr(cs, "preap_beams_not_dipping", False))
    b.inDrive = bool(cs.preap_in_drive)
