import math

import numpy as np
from opendbc.can import CANPacker
from opendbc.car import Bus, ButtonType
from opendbc.car.carlog import carlog
from opendbc.car.lateral import apply_steer_angle_limits_vm
from opendbc.car.interfaces import CarControllerBase
from opendbc.car.tesla.teslacan import TeslaCAN
from opendbc.car.tesla.values import CarControllerParams, CANBUS, CAR
from opendbc.car.vehicle_model import VehicleModel
from opendbc.car.tesla.preap.carcontroller import PreAPLongController, init_preap_can
from opendbc.car.tesla.preap.stock_cc_spoofer import StockCCSpoofer
from opendbc.car.tesla.preap import stalk_acc as _stalk_acc
from opendbc.car.tesla.preap.stalk_acc import StalkACC
from opendbc.car.tesla.preap.stop_go import StopGo
from opendbc.car.tesla.preap.cruise_tune import calm
from opendbc.car.tesla.preap.nap_params import STALK_PUSH_CALM
from opendbc.car.tesla.preap.speed_test import SpeedTest
from opendbc.car.tesla.preap.body import BodyControls
from opendbc.car.tesla.preap.interface import PREAP_FLAG_AUTO_BEAM, PREAP_FLAG_AUTO_WIPE
from opendbc.car.tesla.preap.gears import steering_paused
from opendbc.car.tesla.preap.nap_conf import nap_conf as _nap_conf
from opendbc.car.common.conversions import Conversions as CV
import time as _time


# Least time between two spoofed stalk cancels (panda: PREAP_SPOOF_ECHO_REARM_US)
CANCEL_SPACING_MS = 1100
# With NAPStalkPush the lever's own rules say when to step again (push_follow.py)
PUSH_PAUSE_FRAMES = 30
TUNE_READ_FRAMES = 50  # 0.5 s
# openpilot off this long while the stalk state is still engaged: selfdrived warns after 1 s
OPENPILOT_OFF_FRAMES = 150
# The panda takes the 5 mph down detent (tesla_preap.h)
FIVE_DOWN_AVAILABLE = hasattr(_stalk_acc, "DECEL_5")


def get_safety_CP():
  # We use the TESLA_MODEL_Y platform for lateral limiting to match safety
  # A Model 3 at 40 m/s using the Model Y limits sees a <0.3% difference in max angle (from curvature factor)
  from opendbc.car.tesla.interface import CarInterface
  return CarInterface.get_non_essential_params("TESLA_MODEL_Y")


def _unpack_stop_targets(flat):
  """(gap, speed, acceleration, time constant) of each thing ahead."""
  flat = [float(x) for x in flat]
  if not all(math.isfinite(x) for x in flat):
    return ()
  return tuple(zip(*[iter(flat)] * 4, strict=False))


class CarController(CarControllerBase):
  def __init__(self, dbc_names, CP):
    super().__init__(dbc_names, CP)
    self.apply_angle_last = 0
    self.packer = CANPacker(dbc_names[Bus.party])
    self.tesla_can = TeslaCAN(CP, self.packer)

    # Vehicle model used for lateral limiting
    self.VM = VehicleModel(get_safety_CP())

    if CP.carFingerprint == CAR.TESLA_MODEL_S_PREAP:
      self.packers = {CANBUS.party: CANPacker(dbc_names[Bus.party]),
                      CANBUS.autopilot_party: CANPacker(dbc_names[Bus.party])}
      self.preap_long = PreAPLongController()
      self.stock_cc = StockCCSpoofer()
      self.body = BodyControls()
      self.stock_cc.counter_step = self.body.cruise_counter_step
      self._body_failed = False
      self._auto_wipers = self._auto_beams = False
      self.stalk_acc = StalkACC(_nap_conf.cruise_tune)
      self.stop_go = StopGo()
      self._stop_go_on = False
      self._stop_go_failed = False
      self.speed_test = SpeedTest(five_down=FIVE_DOWN_AVAILABLE)
      self._speed_test_request = None
      self._speed_test_failed = False
      self._last_driver_stalk_ms = -10000
      self._openpilot_off_frames = 0
      self._traffic = False      # TRAFFIC of the quick controls
      self.tesla_can = init_preap_can(dbc_names, self.packers)
      # Limiter vehicle model must match the safety VM params
      # (wheelbase 2.960, steer ratio 15.0 from the pre-AP platform specs).
      from opendbc.car.tesla.interface import CarInterface
      self.VM = VehicleModel(CarInterface.get_non_essential_params("TESLA_MODEL_S_PREAP"))

  def update(self, CC, CS, now_nanos):
    if self.CP.carFingerprint == CAR.TESLA_MODEL_S_PREAP:
      return self._update_preap(CC, CS)
    actuators = CC.actuators
    can_sends = []

    # Tesla EPS enforces disabling steering on heavy lateral override force.
    # When enabling in a tight curve, we wait until user reduces steering force to start steering.
    # Canceling is done on rising edge and is handled generically with CC.cruiseControl.cancel
    lat_active = CC.latActive and CS.hands_on_level < 3

    if self.frame % 2 == 0:
      # Angular rate limit based on speed
      self.apply_angle_last = apply_steer_angle_limits_vm(actuators.steeringAngleDeg, self.apply_angle_last, CS.out.vEgoRaw, CS.out.steeringAngleDeg,
                                                          lat_active, CarControllerParams, self.VM)

      can_sends.append(self.tesla_can.create_steering_control(self.apply_angle_last, lat_active))

    if self.frame % 10 == 0:
      can_sends.append(self.tesla_can.create_steering_allowed())

    # Longitudinal control
    if self.CP.openpilotLongitudinalControl:
      if self.frame % 4 == 0:
        state = 13 if CC.cruiseControl.cancel else 4  # 4=ACC_ON, 13=ACC_CANCEL_GENERIC_SILENT
        accel = float(np.clip(actuators.accel, CarControllerParams.ACCEL_MIN, CarControllerParams.ACCEL_MAX))
        cntr = (self.frame // 4) % 8
        can_sends.append(self.tesla_can.create_longitudinal_command(state, accel, cntr, CS.out.vEgo, CC.longActive))

    else:
      # Increment counter so cancel is prioritized even without openpilot longitudinal
      if CC.cruiseControl.cancel:
        cntr = (CS.das_control["DAS_controlCounter"] + 1) % 8
        can_sends.append(self.tesla_can.create_longitudinal_command(13, 0, cntr, CS.out.vEgo, False))

    # TODO: HUD control
    new_actuators = actuators.as_builder()
    new_actuators.steeringAngleDeg = self.apply_angle_last

    self.frame += 1
    return new_actuators, can_sends

  def _update_body(self, CC, CS, cruise_sent):
    """Automatic wipes and dipped beams (preap/body.py)."""
    if self._body_failed:
      return []
    try:
      if self.frame % 20 == 0:
        param = self.CP.safetyConfigs[0].safetyParam  # what the panda allows since the car was turned on
        self._auto_wipers = bool(param & PREAP_FLAG_AUTO_WIPE) and _nap_conf.auto_wipers
        self._auto_beams = bool(param & PREAP_FLAG_AUTO_BEAM) and _nap_conf.auto_beams
      busy = self.stock_cc.busy or CS.preap_cc_cancel_needed or CS.preap_cc_engage_needed
      sends = self.body.update(CS, self.frame, self.tesla_can, CANBUS.party, self._auto_wipers, self._auto_beams,
                               int(CC.preapWipeCount), str(CC.preapBeams), busy, cruise_sent)
      CS.preap_our_wipes = self.body.our_wipes
      CS.preap_beams_not_dipping = self.body.not_dipping
      return sends
    except Exception:
      # Never let wipers or lamps take steering down with them
      carlog.exception("automatic wipers and beams failed, off until the next start")
      self._body_failed = True
      CS.preap_beams_not_dipping = False
      return []

  def _read_tune(self, CS):
    """The driver may change how following feels while driving (live_tune.py on the comma 3X)."""
    tune = _nap_conf.read_cruise_tune()
    self.stalk_acc.regen_stop.short_gap = _nap_conf.short_gap
    push = CS.engagement.push
    if push.choice == STALK_PUSH_CALM:
      traffic, self._traffic = self._traffic, _nap_conf.traffic
      if self._traffic and not traffic and push.calm:
        push.calm, push.return_max = False, None  # only one of the two is on at a time, and that one came last
        carlog.warning("calm traffic off: TRAFFIC was switched on")
      if tune is not None and push.calm:
        tune = calm(tune)
    if tune is not None and tune != self.stalk_acc.tune_wanted:
      carlog.warning("cruise tune changed: %s", tune)  # in the log next to what the car then did
      self.stalk_acc.follow_tune(tune)

  def _update_stop_go(self, CC, CS):
    """Pedal box only: speed control comes back after a stop (preap/stop_go.py)."""
    if self._stop_go_failed:
      return
    try:
      if self.frame % TUNE_READ_FRAMES == 0:
        self._stop_go_on = _nap_conf.stop_and_go
      self.stop_go.update(
        on=self._stop_go_on, engaged=bool(CC.enabled and CS.cruiseEnabled), long_on=bool(CS.enableLongControl),
        target_kph=float(CS.pedal_speed_kph), in_drive=bool(CS.preap_in_drive), brake=bool(CS.real_brake_pressed),
        foot=bool(CS.out.gasPressed), v_ego=float(CS.out.vEgo), a_ego=float(CS.out.aEgo),
        targets=_unpack_stop_targets(CC.preapStopTargets))
      if self.stop_go.hold_off:
        CS.engagement.hold_off_for_brake()
      if self.stop_go.go:
        carlog.warning("stop and go: back to %.0f km/h", self.stop_go.target_kph)
        CS.engagement.go_after_stop(self.stop_go.target_kph)
    except Exception:
      # Never let this take steering down with it
      carlog.exception("stop and go failed, off until the next start")
      self._stop_go_failed = True
      self.stop_go = StopGo()

  def _update_speed_test(self, CC, CS, units, to_units):
    """Open road speed test, armed from the settings page. Uses following's state of the last frame."""
    if self._speed_test_failed:
      return
    try:
      self._speed_test_step(CC, CS, units, to_units)
    except Exception:
      # Never let a test take steering down with it
      carlog.exception("speed test failed, off until the next start")
      self._speed_test_failed = True
      self.speed_test = SpeedTest()
    CS.preap_speed_test = self.speed_test.status()

  def _speed_test_step(self, CC, CS, units, to_units):
    if self.frame % 20 == 0:
      self._speed_test_request = _nap_conf.speed_test_request
    pressed = [be.type for be in CS.out.buttonEvents if be.pressed and be.type != ButtonType.unknown]
    self.speed_test.update(
      frame=self.frame, request=self._speed_test_request,
      v=float(CS.out.vEgo) * to_units, set_speed=getattr(CS, "di_cruise_set_units", None),
      max_speed=float(CS.out.preapDriverMaxSpeed) * to_units, units=units,
      accel=float(CC.actuators.accel), a_ego=float(CS.out.aEgo),
      long_active=bool(CC.longActive and CS.cruiseEnabled and CS.enableLongControl and CS.preap_in_drive),
      cruise_on=getattr(CS, "di_cruise_state", "OFF") == "ENABLED",
      lead=bool(CC.hudControl.leadVisible),
      gas=bool(CS.out.gasPressed) or getattr(CS, "di_cruise_state", "OFF") == "OVERRIDE",
      brake=bool(getattr(CS, "real_brake_pressed", False)),
      steering_pressed=bool(CS.out.steeringPressed), steering_override=bool(CS.out.steeringDisengage),
      turn_signal=bool(CS.out.leftBlinker or CS.out.rightBlinker),
      driver_up=ButtonType.accelCruise in pressed, driver_stalk=len(pressed) > 0,
      following_busy=self.stalk_acc.brake_now or self.stalk_acc.regen_drop or self.stock_cc.engaging,
    )

  def _update_preap(self, CC, CS):
    actuators = CC.actuators
    can_sends = []

    # Paused in reverse and in an unknown gear: engaged, but no steering command.
    # apply_angle_last then follows the wheel, so steering resumes from there.
    lat_active = CC.latActive and CS.hands_on_level < 3 and not steering_paused(CS.out.gearShifter)

    if self.frame % 2 == 0:
      self.apply_angle_last = apply_steer_angle_limits_vm(actuators.steeringAngleDeg, self.apply_angle_last, CS.out.vEgoRaw, CS.out.steeringAngleDeg,
                                                          lat_active, CarControllerParams, self.VM)
      cntr = (self.frame // 2) % 16
      can_sends.append(self.tesla_can.create_steering_control(cntr, self.apply_angle_last, lat_active))
      # EPB_epasControl mode 1 (EAC allow) is gated by controls_allowed in
      # panda safety; only request it while lateral is active.
      can_sends.append(self.tesla_can.create_epas_control(cntr, 1 if lat_active else 0))

    # Engaged here and not in openpilot, longer than any normal start takes
    self._openpilot_off_frames = self._openpilot_off_frames + 1 if CS.engagement.cruiseEnabled and not CC.enabled else 0
    if self._openpilot_off_frames >= OPENPILOT_OFF_FRAMES:
      carlog.warning("openpilot is off, the stalk state follows")
      CS.engagement.openpilot_off()

    # One-frame edge events for teslaCC{Engaged,Disengaged} alerts
    CS.pccEvent = None

    if self.CP.openpilotLongitudinalControl:
      can_sends.extend(self.preap_long.update(CC, CS, self.frame, self.tesla_can, CANBUS.party))

    if self.CP.openpilotLongitudinalControl and _nap_conf.use_pedal:
      self._update_stop_go(CC, CS)

    # Stalk-emulated ACC (no pedal, follow-lead opt-in)
    CS.preap_acc_step_button = None
    if self.CP.openpilotLongitudinalControl and not _nap_conf.use_pedal and _nap_conf.follow_lead_enabled:
      if self.frame % TUNE_READ_FRAMES == 0:
        self._read_tune(CS)
      push = CS.engagement.push if CS.engagement.push.on else None
      driver_stalk_ms = getattr(CS, "preap_driver_stalk_ms", -10000)
      if driver_stalk_ms != self._last_driver_stalk_ms:
        self._last_driver_stalk_ms = driver_stalk_ms
        if int(_time.time() * 1000) - driver_stalk_ms < 3000:
          self.stalk_acc.note_driver_stalk(self.frame, *((PUSH_PAUSE_FRAMES,) if push is not None else ()))
      units = getattr(CS, "speed_units", "MPH") or "MPH"
      to_units = CV.MS_TO_MPH if units == "MPH" else CV.MS_TO_KPH
      self._update_speed_test(CC, CS, units, to_units)
      CS.preap_acc_step_button = self.stalk_acc.update(
        frame=self.frame,
        # enableLongControl is only set by a double pull. A single pull is
        # steering only: never touch the driver's cruise speed there.
        active=bool(CC.enabled and CS.cruiseEnabled and CS.enableLongControl and CS.preap_in_drive),
        accel=float(actuators.accel),
        v_ego_units=float(CS.out.vEgo) * to_units,
        set_speed_units=getattr(CS, "di_cruise_set_units", None),
        # Driver maximum, not hudControl.setSpeed/DI_cruiseSet readback:
        # readback ratchets down with our own steps (audit blocker).
        max_speed_units=(float(CS.out.preapDriverMaxSpeed) * to_units
                         if getattr(CS.out, "preapDriverMaxSpeed", 0) > 0
                         else (float(CC.hudControl.setSpeed) * to_units if CC.hudControl.setSpeed > 0 else None)),
        speed_units=units,
        di_cruise_state=getattr(CS, "di_cruise_state", "OFF"),
        # The accelerator also clears longActive. It only pauses following.
        gas_pressed=bool(CS.out.gasPressed or not CC.longActive),
        brake_pressed=bool(getattr(CS, "real_brake_pressed", False)),
        a_ego=float(getattr(CS.out, "aEgo", 0.0)),
        hold_steps=self.stock_cc.engaging or self.speed_test.active or getattr(CS, "preap_cruise_stale", False),
        # Panda treats only one of our cancels per second as our own echo.
        cancel_allowed=int(_time.time() * 1000) - getattr(CS, "preap_cancel_last_spoof_ms", 0) >= CANCEL_SPACING_MS,
        stop_ahead=bool(CC.preapStopAhead),
        stop_targets=_unpack_stop_targets(CC.preapStopTargets),
        follow_speed=float(CC.preapFollowSpeed) * to_units,
        foot=bool(CS.out.gasPressed),
        pedal_pos=float(getattr(CS, "preap_pedal_pos", 0.0)),
        push=push,
        in_drive=bool(CS.preap_in_drive),
        pitch=float(CC.orientationNED[1]) if len(CC.orientationNED) == 3 else None,
      )
      if push is not None and (CS.real_brake_pressed or not push.lever_idle):
        # decided just before the driver's brake or lever. Only a step down may go on while a push down slows the car
        if CS.real_brake_pressed or not (push.slowing and self.stock_cc.pending_step_button == _stalk_acc.DECEL_SET):
          self.stock_cc.pending_step_button = None
      if push is not None and push.slowing:
        self.stock_cc.stop_engaging()  # cruise was on its way back from before this push
      if self.stalk_acc.cancel_request:
        CS.preap_cc_cancel_needed = True
      if self.stalk_acc.resume_request:
        CS.preap_cc_engage_needed = True
      # Brake Now and a cancel decided this frame come before the test's step
      if self.speed_test.active and not (self.stalk_acc.brake_now or self.stalk_acc.regen_drop):
        CS.preap_acc_step_button = self.speed_test.button
    else:
      self.stalk_acc.reset()

    CS.preap_push_status = self.stalk_acc.push_follow.status
    CS.preap_brake_now = self.stalk_acc.brake_now or self.stop_go.brake_now
    CS.preap_brake_soon = self.stalk_acc.brake_soon or self.stop_go.brake_soon
    CS.preap_cruise_dropped = self.stalk_acc.regen_drop
    CS.preap_not_answering = self.stalk_acc.not_answering
    CS.preap_cruise_failed = self.stalk_acc.cruise_failed
    CS.preap_stop_wait = self.stalk_acc.stop_wait
    CS.preap_cruise_ready = self.stalk_acc.handover.ready
    CS.preap_slowing_for = self.stalk_acc.slowing_for
    CS.preap_cruise_resumed = self.stalk_acc.resumed

    # Stock-CC stalk spoofs (CANCEL / SET_ACCEL), the only cruise 0x45 TX path
    cruise_sends = self.stock_cc.update(CS, self.frame, self.tesla_can, CANBUS.party)
    can_sends.extend(cruise_sends)
    can_sends.extend(self._update_body(CC, CS, len(cruise_sends) > 0))
    if self.stock_cc.pcc_event:
      CS.pccEvent = self.stock_cc.pcc_event

    new_actuators = actuators.as_builder()
    new_actuators.steeringAngleDeg = self.apply_angle_last

    self.frame += 1
    return new_actuators, can_sends
