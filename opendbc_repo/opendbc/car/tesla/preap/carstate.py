import copy
import math
import time

from opendbc.can import CANParser
from opendbc.car import Bus, structs
from opendbc.car.common.conversions import Conversions as CV
from opendbc.car.tesla.values import DBC, CANBUS, GEAR_MAP, STEER_THRESHOLD, CruiseButtons
from opendbc.car.tesla.preap.nap_params import NAPParamKeys, follow_max_speed_units
from opendbc.car.tesla.preap.body import BodyState
from opendbc.car.tesla.preap.gears import GearShifter
from opendbc.car.tesla.preap.interface import stalk_push_choice
from opendbc.car.tesla.preap.nap_conf import nap_conf, PEDAL_DI_PRESSED
from opendbc.car.tesla.preap.pull_answer import PullAnswer
from opendbc.car.tesla.preap.stock_cc_spoofer import CRUISE_FAULT

try:
  from openpilot.common.params import Params as _NAPParams
  _nap_params = _NAPParams()
except ImportError:
  _nap_params = None

# Pre-AP door signal names from GTW_carState. The trunk (BOOT_STATE) is not used.
_DOORS = ("DOOR_STATE_FL", "DOOR_STATE_FR", "DOOR_STATE_RL", "DOOR_STATE_RR")
_HOOD = "DOOR_STATE_FrontTrunk"

# "Opened" alerts: only while moving, and a loose sensor may not chime constantly
OPENED_MIN_SPEED = 1.0  # m/s
OPENED_ALERT_MS = 3000
OPENED_REPEAT_MS = 10000

# Stock cruise leaves DI_pedalPos nonzero for a moment after it drops out
# (25% -> 0% within 1 s on the car), so keep ignoring it that long.
CRUISE_PEDAL_DECAY_MS = 1000

# The car's cruise state and the stalk come ten times a second. Older than this,
# as with a loose connector, nothing is pressed on what they said last.
CRUISE_STALE_NS = 500_000_000

# "Cruise is off" alert while following is engaged
FOLLOW_MIN_CRUISE_SPEED = 19 * CV.MPH_TO_MS
CRUISE_MISSING_ALERT_MS = 1500

# "No speed" alert: ESP_B reads standing still while two other sources move
NO_SPEED_MAX = 0.5  # m/s
NO_SPEED_OTHERS_MIN = 8.0  # mph on the drive unit, dash units on the dash
NO_SPEED_ALERT_MS = 2000


def _current_time_millis():
  return int(round(time.time() * 1000))


def stock_cruise_owns_pedal(cs, di_cruise_state, pedal_di, curr_time_ms):
  """True while DI_pedalPos is stock cruise's own power request, not a foot.

  On pre-AP the DI reports the cruise torque request as DI_pedalPos: in a
  logged drive it was never below 10% in ENABLED (10-32% typical) with the
  driver's foot off, and fell to 0% once cruise was cancelled. Reading it as
  gas put openpilot in gas override for as long as cruise was on, so stalk
  following never sent a step. OVERRIDE still counts as the driver's foot.
  """
  if di_cruise_state == "ENABLED":
    cs.preap_cruise_pedal_until_ms = curr_time_ms + CRUISE_PEDAL_DECAY_MS
    return True
  if di_cruise_state == "OVERRIDE" or pedal_di <= PEDAL_DI_PRESSED:
    cs.preap_cruise_pedal_until_ms = 0
    return False
  return curr_time_ms < getattr(cs, "preap_cruise_pedal_until_ms", 0)


def following_without_cruise(cs, engaged, v_ego, curr_time_ms):
  """Follow mode is on but stock cruise is only armed, not holding a speed.

  Following can only move the set speed of a running stock cruise. On the car
  a double pull left cruise off and nothing told the driver, who then waited
  for a slowdown that could not come. Quiet for 1.5 s (engage hand-over) and
  below the speed stock cruise can be set at. OVERRIDE is cruise on, with the
  driver's foot on the accelerator.
  """
  if not engaged or cs.di_cruise_state in ("ENABLED", "OVERRIDE") or v_ego < FOLLOW_MIN_CRUISE_SPEED:
    cs.preap_cruise_missing_since_ms = curr_time_ms
    return False
  since = getattr(cs, "preap_cruise_missing_since_ms", curr_time_ms)
  cs.preap_cruise_missing_since_ms = since
  return nap_conf.follow_lead_enabled and curr_time_ms - since > CRUISE_MISSING_ALERT_MS


def _pull_answer(cs, ret, button_events, use_pedal, real_brake_pressed, curr_time_ms):
  if not hasattr(cs, "preap_pull_answer"):
    cs.preap_pull_answer = PullAnswer()
  e = cs.engagement
  can_follow = nap_conf.follow_lead_enabled and not use_pedal and e.enableDoublePull
  return cs.preap_pull_answer.update(
    pulled=cs.cruise_buttons == CruiseButtons.MAIN and cs.prev_cruise_buttons != CruiseButtons.MAIN,
    cancelled=any(b.type == structs.CarState.ButtonEvent.Type.cancel for b in button_events),
    now_ms=curr_time_ms, window_ms=e.double_pull_window_ms, gear=ret.gearShifter, steering=e.cruiseEnabled and can_follow,
    speed_control=e.enableLongControl, cruise_on=ret.preapStockCruiseOn, too_slow=ret.vEgo < FOLLOW_MIN_CRUISE_SPEED,
    brake=real_brake_pressed)


def update_cruise_refused(cs, asked, v_ego, real_brake_pressed):
  """True from a double pull on until the car's own cruise has come on once.

  Only counts a pull the car should accept: fast enough and no brake.
  """
  if cs.di_cruise_state in ("ENABLED", "OVERRIDE", "STANDSTILL") or real_brake_pressed:
    cs.preap_cruise_asked = False
  if asked:
    cs.preap_cruise_asked = v_ego >= FOLLOW_MIN_CRUISE_SPEED and not real_brake_pressed
  return getattr(cs, "preap_cruise_asked", False) and cs.di_cruise_state != "OFF"


def speed_missing(cs, v_ego_raw, drive_unit_mph, dash_speed, curr_time_ms):
  """The stability system sends 0 although the car moves.

  vEgo comes from ESP_B alone. Both others must agree, so that one signal
  that reads oddly at a standstill (or SNA) can't raise the alert.
  """
  moving = NO_SPEED_OTHERS_MIN < drive_unit_mph < 150 and NO_SPEED_OTHERS_MIN < dash_speed < 250
  if not moving or v_ego_raw > NO_SPEED_MAX:
    cs.preap_no_speed_since_ms = curr_time_ms
    return False
  since = getattr(cs, "preap_no_speed_since_ms", curr_time_ms)
  cs.preap_no_speed_since_ms = since
  return curr_time_ms - since > NO_SPEED_ALERT_MS


class OpenedWhileMoving:
  """True for a few seconds after something that read closed reads open on the move."""
  def __init__(self):
    self.prev = None
    self.alert_until_ms = 0
    self.quiet_until_ms = 0

  def update(self, is_open, v_ego, curr_time_ms):
    if is_open and self.prev is False and v_ego > OPENED_MIN_SPEED and curr_time_ms >= self.quiet_until_ms:
      self.alert_until_ms = curr_time_ms + OPENED_ALERT_MS
      self.quiet_until_ms = curr_time_ms + OPENED_REPEAT_MS
    self.prev = is_open
    return curr_time_ms < self.alert_until_ms


def update_doors(cs, ret, state, curr_time_ms):
  """Doors, hood and trunk only warn. None of them block or end engagement."""
  is_open = {s: cs.can_defines["GTW_carState"][s].get(int(state[s]), "OPEN") == "OPEN" for s in (*_DOORS, _HOOD)}
  if not hasattr(cs, "preap_opened"):
    cs.preap_opened = {s: OpenedWhileMoving() for s in is_open}
  opened = {s: cs.preap_opened[s].update(is_open[s], ret.vEgo, curr_time_ms) for s in is_open}

  ret.doorOpen = False  # this one would end engagement
  ret.preapDoorOpen = any(is_open[s] for s in _DOORS)
  ret.preapDoorOpened = any(opened[s] for s in _DOORS)
  ret.preapHoodOpen = is_open[_HOOD]
  ret.preapHoodOpened = opened[_HOOD]


def _report_push(cs, ret):
  """The full stalk push: what it did, for the screen and the planner. And the part of it that is a setting."""
  push, status = cs.engagement.push, getattr(cs, "preap_push_status", "none")
  ret.preapStalkPush.shown = status if status != "none" else push.shown
  if push.return_max:
    ret.preapStalkPush.earlierMax = push.return_max * (CV.MPH_TO_MS if cs.speed_units == "MPH" else CV.KPH_TO_MS)
  # calm traffic
  if ret.gearShifter == GearShifter.park:
    push.calm = False
  ret.preapStalkPush.calm = push.calm
  # following gap
  if push.gap_step:
    cs.preap_gap = nap_conf.step_follow_gap(push.gap_step)
  ret.preapStalkPush.gap = getattr(cs, "preap_gap", 0)


def update_preap(cs, can_parsers):
  cp_ap_party = can_parsers[Bus.ap_party]
  cp_pt = can_parsers[Bus.pt]
  cp_chassis = can_parsers[Bus.chassis]
  ret = structs.CarState()

  # Vehicle speed
  ret.vEgoRaw = cp_chassis.vl["ESP_B"]["ESP_vehicleSpeed"] * CV.KPH_TO_MS
  ret.vEgo, ret.aEgo = cs.update_speed_kf(ret.vEgoRaw)

  # Gas pedal — threshold avoids sticky overrides from DI_pedalPos noise
  cs.preap_pedal_pos = cp_pt.vl["DI_torque1"]["DI_pedalPos"]
  ret.gasPressed = cp_pt.vl["DI_torque1"]["DI_pedalPos"] > PEDAL_DI_PRESSED

  # Brake pedal
  # CarState.brake was removed in 1.0; brakePressed below is the signal.
  real_brake_pressed = cp_chassis.vl["BrakeMessage"]["driverBrakeStatus"] == 2
  ret.brakePressed = real_brake_pressed
  ret.preapDriverBrake = real_brake_pressed

  # Steering wheel
  epas_status = cp_chassis.vl["EPAS_sysStatus"]
  cs.hands_on_level = epas_status["EPAS_handsOnLevel"]
  ret.steeringAngleDeg = -epas_status["EPAS_internalSAS"]
  ret.steeringRateDeg = -cp_chassis.vl["STW_ANGLHP_STAT"]["StW_AnglHP_Spd"]
  ret.steeringTorque = -epas_status["EPAS_torsionBarTorque"]
  ret.steeringPressed = cs.update_steering_pressed(abs(ret.steeringTorque) > STEER_THRESHOLD, 5)

  eac_status = cs.can_defines["EPAS_sysStatus"]["EPAS_eacStatus"].get(int(epas_status["EPAS_eacStatus"]), None)
  ret.steerFaultPermanent = eac_status == "EAC_FAULT"
  ret.preapSteerStatus, ret.preapSteerError = int(epas_status["EPAS_eacStatus"]), int(epas_status["EPAS_eacErrorCode"])
  # EAC_INHIBITED is the normal Pre-AP idle state (no AP ECU), not a real fault.
  # Mapping it to steerFaultTemporary would deadlock: latActive stays False, so the EPS
  # never transitions to AVAILABLE/ACTIVE.
  ret.steerFaultTemporary = False

  eac_error_code = cs.can_defines["EPAS_sysStatus"]["EPAS_eacErrorCode"].get(int(epas_status["EPAS_eacErrorCode"]), None)
  # Disengage on hands-on override OR EPAS actively rejecting steering commands.
  # Error codes 6/7/8/9 = EPAS request validators rejected angle/rate/safety.
  # All indicate the EPAS stopped steering — driver must be notified immediately.
  epas_rejecting = eac_status == "EAC_INHIBITED" and eac_error_code in (
    "EAC_ERROR_HIGH_ANGLE_REQ", "EAC_ERROR_HIGH_ANGLE_RATE_REQ",
    "EAC_ERROR_HIGH_ANGLE_SAFETY", "EAC_ERROR_HIGH_ANGLE_RATE_SAFETY",
  )
  ret.steeringDisengage = cs.hands_on_level >= 3 or epas_rejecting
  cs.engagement.handle_steering_disengage(ret.steeringDisengage, _current_time_millis())

  # Cruise state
  cruise_state = cs.can_defines["DI_state"]["DI_cruiseState"].get(int(cp_chassis.vl["DI_state"]["DI_cruiseState"]), None)
  cs.di_cruise_state = cruise_state or "OFF"
  ret.preapCarCruise = int(cp_chassis.vl["DI_state"]["DI_cruiseState"])
  speed_units = cs.can_defines["DI_state"]["DI_speedUnits"].get(int(cp_chassis.vl["DI_state"]["DI_speedUnits"]), None)

  ret.cruiseState.available = True

  if speed_units is not None:
    cs.speed_units = speed_units

  # DI_cruiseSet is the stock cruise set speed (readback for stalk ACC);
  # DI_digitalSpeed is actual speed and must not pose as the set speed.
  cs.di_cruise_set_units = float(cp_chassis.vl["DI_state"]["DI_cruiseSet"])
  cs.real_brake_pressed = real_brake_pressed
  if cs.enableLongControl and nap_conf.use_pedal:
    ret.cruiseState.speed = cs.pedal_speed_kph * CV.KPH_TO_MS
  elif speed_units == "KPH":
    ret.cruiseState.speed = max(cs.di_cruise_set_units * CV.KPH_TO_MS, 1e-3)
  elif speed_units == "MPH":
    ret.cruiseState.speed = max(cs.di_cruise_set_units * CV.MPH_TO_MS, 1e-3)
  ret.cruiseState.speedCluster = ret.cruiseState.speed

  ret.cruiseState.standstill = False
  ret.standstill = cruise_state == "STANDSTILL"
  # A cruise fault ends cruise only: accFaulted would end steering too. The
  # driver sees teslaCCNotArmed ("Cruise Is Off, No Speed Control") instead.
  ret.accFaulted = False

  # Gear
  ret.gearShifter = GEAR_MAP[cs.can_defines["DI_torque2"]["DI_gear"].get(int(cp_chassis.vl["DI_torque2"]["DI_gear"]), "DI_GEAR_INVALID")]

  # Doors
  update_doors(cs, ret, cp_chassis.vl["GTW_carState"], _current_time_millis())

  # Blinkers
  ret.leftBlinker = cp_chassis.vl["GTW_carState"]["BC_indicatorLStatus"] == 1
  ret.rightBlinker = cp_chassis.vl["GTW_carState"]["BC_indicatorRStatus"] == 1

  # Seatbelt — SDM1 (0x201) collides with Comma Pedal, hardcode for now
  ret.seatbeltUnlatched = False

  # AEB/LKAS — Pre-AP has no DAS ECU
  ret.stockAeb = False
  ret.stockLkas = False

  # Buttons + engagement FSM
  cs.prev_cruise_buttons = cs.cruise_buttons
  cs.cruise_buttons = int(cp_chassis.vl["STW_ACTN_RQ"]["SpdCtrlLvr_Stat"])
  cs.msg_stw_actn_req = copy.copy(cp_chassis.vl["STW_ACTN_RQ"])
  newest = max(cp_chassis.ts_nanos["DI_torque2"]["DI_gear"], cp_chassis.ts_nanos["DI_state"]["DI_cruiseState"])
  cs.preap_cruise_stale = newest - min(cp_chassis.ts_nanos["DI_state"]["DI_cruiseState"], cp_chassis.ts_nanos["STW_ACTN_RQ"]["SpdCtrlLvr_Stat"]) > CRUISE_STALE_NS

  # Follow distance dial. Until the first message has come everything in it reads 0, which would be the dial at 1:
  # that put the driver's own setting back to 2.0 s at every start (2026-12-27)
  if _nap_params is not None and cp_chassis.ts_nanos["STW_ACTN_RQ"]["DTR_Dist_Rq"] > 0:
    dtr_dist = int(cp_chassis.vl["STW_ACTN_RQ"]["DTR_Dist_Rq"])
    if dtr_dist != 255:  # 255 = SNA
      stalk_follow = min((dtr_dist // 33) + 1, 7)
      if stalk_follow != cs.prev_stalk_follow:
        _nap_params.put(NAPParamKeys.FOLLOW_DISTANCE, stalk_follow)
        cs.prev_stalk_follow = stalk_follow

  curr_time_ms = _current_time_millis()
  cs.engagement.push.choice = stalk_push_choice(cs.CP)  # as the panda has it: the two count alike
  use_pedal = nap_conf.use_pedal
  pedal_factor = float(nap_conf.pedal_factor)
  pedal_transform_valid = math.isfinite(pedal_factor) and abs(pedal_factor) > 1e-6
  pedal_long_allowed = use_pedal and pedal_transform_valid
  long_control_allowed = (not use_pedal) or pedal_transform_valid

  if getattr(cs, "preap_cruise_dropped", False):  # our own cancel in a hard slowdown
    cs.engagement.keep_driver_max(curr_time_ms)
  # Top speed setting: a cap on what following may ask for
  max_cap_units = None if use_pedal or not nap_conf.follow_lead_enabled else follow_max_speed_units(nap_conf.follow_max_speed, cs.speed_units)
  button_events = cs.engagement.process_buttons(
    cs.cruise_buttons, cs.prev_cruise_buttons, curr_time_ms,
    ret.vEgo, cs.speed_units, use_pedal, pedal_long_allowed,
    long_control_allowed, real_brake_pressed, cs.di_cruise_state,
    acc_spoof_ms=getattr(cs, "preap_acc_last_spoof_ms", 0),
    cancel_spoof_ms=getattr(cs, "preap_cancel_last_spoof_ms", 0),
    di_cruise_set_units=cs.di_cruise_set_units,
    gear_shifter=ret.gearShifter, max_cap_units=max_cap_units,
    steering_stays_on=nap_conf.steering_stays_on,
    brake_behavior=nap_conf.steering_brake_behavior,
    steering_pause_speed_ms=nap_conf.steering_pause_speed * CV.MPH_TO_MS,
    stalk_frame_id=cp_chassis.ts_nanos["STW_ACTN_RQ"]["SpdCtrlLvr_Stat"],
    acc_spoof_button=getattr(cs, "preap_acc_last_spoof_button", None), foot=getattr(cs, "preap_foot", False))
  cs.engagement.handle_gear(ret.gearShifter, cs.di_cruise_state)
  ret.preapStockCruiseOn = cs.di_cruise_state in ("ENABLED", "OVERRIDE")
  if nap_conf.pull_answer:
    ret.preapPullAnswer = _pull_answer(cs, ret, button_events, use_pedal, real_brake_pressed, curr_time_ms)
  # Suppress brakePressed so generic brake-disengage path doesn't kill lateral
  ret.brakePressed = False
  ret.buttonEvents = button_events

  can_engage = cs.engagement.check_can_engage(ret.seatbeltUnlatched)
  ret.cruiseState.enabled = cs.engagement.cruiseEnabled and can_engage

  # Bridge engagement state for carcontroller
  cs.cruiseEnabled = cs.engagement.cruiseEnabled
  cs.enableLongControl = cs.engagement.enableLongControl
  cs.enableJustCC = cs.engagement.enableJustCC
  cs.preap_in_drive = ret.gearShifter == GearShifter.drive
  if not hasattr(cs, "preap_body"):
    cs.preap_body = BodyState()
  cs.preap_body.update(cs, ret, cs.msg_stw_actn_req, cp_chassis.vl["BODY_R1"], cp_chassis.ts_nanos["BODY_R1"]["HiBm_On"], curr_time_ms)
  cs.pedal_speed_kph = cs.engagement.pedal_speed_kph
  cs.longCtrlEvent = cs.engagement.longCtrlEvent
  cs.preap_cc_cancel_needed = cs.engagement.preap_cc_cancel_needed
  cs.preap_cc_engage_needed = cs.engagement.preap_cc_engage_needed
  cs.preap_v_units = ret.vEgo * (CV.MS_TO_MPH if cs.speed_units == "MPH" else CV.MS_TO_KPH)
  cs.preap_driver_stalk_ms = cs.engagement.last_driver_stalk_ms

  # Comma Pedal parsing
  gas_sensor = cp_ap_party.vl.get("GAS_SENSOR", {})
  cs.pedal.update(gas_sensor, curr_time_ms)
  cs.pedal.update_torque(cp_pt.vl.get("DI_torque1", {}))
  ret.preapMotorTorque = float(cs.pedal.torque_level)

  cs.pedal_interceptor_value = cs.pedal.interceptor_value
  cs.pedal_timeout = cs.pedal.timeout

  if nap_conf.use_pedal:
    ret.gasPressed = cs.pedal.gas_pressed
  elif stock_cruise_owns_pedal(cs, cs.di_cruise_state, cp_pt.vl["DI_torque1"]["DI_pedalPos"], curr_time_ms):
    ret.gasPressed = False

  cs.preap_foot = ret.gasPressed
  cs.das_control = None
  cs.cruise_enabled_prev = ret.cruiseState.enabled

  ret.pedalMaxRegen = cs.pccEvent == "pedalMaxRegen"
  ret.teslaCCEngaged = cs.pccEvent == "teslaCCEngaged"
  ret.teslaCCDisengaged = cs.pccEvent == "teslaCCDisengaged"
  stock_cruise_engaged = not nap_conf.use_pedal and cs.cruiseEnabled and cs.enableLongControl
  cruise_missing = following_without_cruise(cs, stock_cruise_engaged, ret.vEgo, curr_time_ms)
  # After a fault of the car's cruise nothing comes back by itself: don't say so.
  cruise_fault = cs.di_cruise_state in CRUISE_FAULT
  returns = stock_cruise_engaged and not cruise_fault and not getattr(cs, "preap_cruise_failed", False)
  # We cancelled cruise ourselves for full regen: that alert says so already.
  ret.preapCruiseDropped = bool(getattr(cs, "preap_cruise_dropped", False)) and returns
  # Cruise is off for a stop and comes back by itself (stalk_acc.py)
  if returns:
    if getattr(cs, "preap_cruise_resumed", False):
      ret.preapCruiseReturn = "back"
    elif slowing_for := getattr(cs, "preap_slowing_for", 0):
      ret.preapCruiseReturn = "slowingStop" if slowing_for == 1 else "slowingLead"
    elif getattr(cs, "preap_cruise_ready", False):
      ret.preapCruiseReturn = "ready"
    elif getattr(cs, "preap_stop_wait", False):
      ret.preapCruiseReturn = "waiting"
  cruise_returns = ret.preapCruiseDropped or str(ret.preapCruiseReturn) != "none"
  ret.teslaCCNotArmed = (stock_cruise_engaged and not cruise_returns and
                         (cs.di_cruise_state not in ("STANDBY", "ENABLED", "OVERRIDE") or cruise_missing))
  refused = update_cruise_refused(cs, cs.preap_cc_engage_needed and stock_cruise_engaged, ret.vEgo, real_brake_pressed)
  ret.preapCruiseRefused = (refused or cruise_fault) and ret.teslaCCNotArmed
  ret.preapNoSpeed = speed_missing(cs, ret.vEgoRaw, cp_chassis.vl["DI_torque2"]["DI_vehicleSpeed"],
                                   cp_chassis.vl["DI_state"]["DI_digitalSpeed"], curr_time_ms)
  ret.pedalLongActive = cs.enableLongControl and nap_conf.use_pedal
  driver_max_units = getattr(cs.engagement, "driver_max_units", None)
  if driver_max_units:
    # Top speed setting: a cap on what following may ask for. The driver's own
    # maximum stays as it was, so raising the setting later brings it back.
    if stock_cruise_engaged and nap_conf.follow_lead_enabled:
      driver_max_units = min(driver_max_units, follow_max_speed_units(nap_conf.follow_max_speed, cs.speed_units))
      driver_max_units = cs.engagement.push.ceiling(driver_max_units, cs.speed_units)
    ret.preapDriverMaxSpeed = driver_max_units * (CV.MPH_TO_MS if cs.speed_units == "MPH" else CV.KPH_TO_MS)
  if cs.engagement.push.on:
    _report_push(cs, ret)
  ret.preapDriverMoved = getattr(cs.engagement, "driver_moved_ms", 0.0)
  ret.preapBrakeNow = bool(getattr(cs, "preap_brake_now", False))
  ret.preapBrakeSoon = bool(getattr(cs, "preap_brake_soon", False))
  ret.preapNotAnswering = bool(getattr(cs, "preap_not_answering", False)) and stock_cruise_engaged
  for name, value in getattr(cs, "preap_speed_test", {}).items():
    setattr(ret.preapSpeedTest, name, value)

  return ret


def get_preap_can_parsers(CP):
  chassis_messages = [
    ("ESP_B", 0), ("BrakeMessage", 0), ("DI_state", 0), ("DI_torque2", 0),
    ("GTW_carState", 0), ("STW_ANGLHP_STAT", 0), ("EPAS_sysStatus", 0), ("STW_ACTN_RQ", 0),
    ("BODY_R1", math.nan),  # lamps, only for automatic beams: missing must not invalidate CAN
  ]
  pt_messages = [("DI_torque1", 0), ("ESP_B", 0)]
  party_messages = [("ESP_B", 0)]

  pedal_bus = 0 if nap_conf.pedal_can_zero else 2
  # math.nan frequency = don't invalidate CAN health if pedal is absent
  pedal_messages = [("GAS_SENSOR", math.nan)]

  # Bus.ap_pt was removed in opendbc 1.0; all pre-AP traffic is on the party
  # bus (0) except the optional pedal interceptor (bus 0 or 2).
  return {
    Bus.party: CANParser(DBC[CP.carFingerprint][Bus.party], party_messages, CANBUS.party),
    Bus.ap_party: CANParser(DBC[CP.carFingerprint][Bus.party], pedal_messages, pedal_bus),
    Bus.pt: CANParser(DBC[CP.carFingerprint][Bus.pt], pt_messages, CANBUS.party),
    Bus.chassis: CANParser(DBC[CP.carFingerprint][Bus.chassis], chassis_messages, CANBUS.party),
  }
