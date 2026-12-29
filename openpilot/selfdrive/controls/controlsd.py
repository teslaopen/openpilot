#!/usr/bin/env python3
import math
import time
from numbers import Number

from openpilot.cereal import log
from opendbc.car.structs import car
import openpilot.cereal.messaging as messaging
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.realtime import config_realtime_process, DT_CTRL, Priority, Ratekeeper
from openpilot.common.swaglog import cloudlog

from opendbc.car.car_helpers import interfaces
from opendbc.car.tesla.preap.gears import steering_paused
from opendbc.car.vehicle_model import VehicleModel
from openpilot.selfdrive.controls.lib.corner_steering import CornerSteering, read_corner_steering
from openpilot.selfdrive.controls.lib.drive_helpers import clip_curvature
from openpilot.selfdrive.controls.lib.driving_prefs import FailureLogLimiter, clamp_lane_offset_cm
from openpilot.selfdrive.glass.beams import beams_for_car
from openpilot.selfdrive.controls.lib.lateral_offset import LateralOffsetCorrector, inputs_from_model
from openpilot.selfdrive.controls.lib.latcontrol import LatControl
from openpilot.selfdrive.controls.lib.latcontrol_pid import LatControlPID
from openpilot.selfdrive.controls.lib.latcontrol_angle import LatControlAngle, STEER_ANGLE_SATURATION_THRESHOLD
from openpilot.selfdrive.controls.lib.latcontrol_curvature import LatControlCurvature
from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
from openpilot.selfdrive.controls.lib.longcontrol import LongControl
from openpilot.selfdrive.controls.lib.signal_pause import SignalPause, read_pause_speed
from openpilot.selfdrive.controls.lib.turn_helper import TurnTakeover
from openpilot.selfdrive.modeld.modeld import LAT_SMOOTH_SECONDS
from openpilot.selfdrive.locationd.helpers import PoseCalibrator, Pose

State = log.SelfdriveState.OpenpilotState
LaneChangeState = log.LaneChangeState
LaneChangeDirection = log.LaneChangeDirection

ACTUATOR_FIELDS = tuple(car.CarControl.Actuators.schema.fields.keys())


class Controls:
  def __init__(self) -> None:
    self.params = Params()
    cloudlog.info("controlsd is waiting for CarParams")
    self.CP = messaging.log_from_bytes(self.params.get("CarParams", block=True), car.CarParams)
    cloudlog.info("controlsd got CarParams")

    self.CI = interfaces[self.CP.carFingerprint](self.CP)

    self.sm = messaging.SubMaster(['lateralDelay', 'vehicleParameters', 'lateralTorqueParameters', 'modelV2', 'selfdriveState',
                                   'extrinsicsCalibration', 'deviceMotion', 'longitudinalPlan', 'lateralManeuverPlan', 'carState', 'carOutput',
                                   'driverMonitoringState', 'onroadEvents', 'driverAssistance', 'glassState'], poll='selfdriveState')
    self.pm = messaging.PubMaster(['carControl', 'controlsState'])

    self.steer_limited_by_safety = False
    self.curvature = 0.0
    self.desired_curvature = 0.0
    # Lane position preference: pref 0 = exactly zero correction
    # (centering_at_zero=False), so this is inert until opted in.
    self._lat_offset = LateralOffsetCorrector(centering_at_zero=False)
    self._lane_offset_cm = 0
    self._lane_offset_failed = False
    self._lane_offset_param_failed = False
    self._lane_offset_log_limiter = FailureLogLimiter()
    self._frame = 0
    # The first settings read is guarded like the live reads below: a
    # settings failure must never stop the steering process starting.
    try:
      self._lane_offset_cm = clamp_lane_offset_cm(self.params.get("DrivingLaneOffsetCm", return_default=True))
    except Exception:
      self._note_lane_offset_failure(param_read=True)

    self.pose_calibrator = PoseCalibrator()
    self.calibrated_pose: Pose | None = None

    self.LoC = LongControl(self.CP)
    self.VM = VehicleModel(self.CP)
    self.turn_takeover = TurnTakeover()
    self.signal_pause = SignalPause()
    self.corner_steering: CornerSteering | None = CornerSteering()  # None after a failure
    self.LaC: LatControl
    if self.CP.steerControlType == car.CarParams.SteerControlType.angle:
      self.LaC = LatControlAngle(self.CP, self.CI, DT_CTRL)
    elif self.CP.steerControlType == car.CarParams.SteerControlType.curvature:
      self.LaC = LatControlCurvature(self.CP, self.CI, DT_CTRL)
    elif self.CP.lateralTuning.which() == 'pid':
      self.LaC = LatControlPID(self.CP, self.CI, DT_CTRL)
    elif self.CP.lateralTuning.which() == 'torque':
      self.LaC = LatControlTorque(self.CP, self.CI, DT_CTRL)

  def _note_lane_offset_failure(self, alert=True, param_read=False):
    # A lane position failure must never stop the steering process, flood
    # the log, or silently leave the driver thinking the preference is
    # still on: log the first failure and then at most once every
    # 10 seconds, and flag it so the driver gets a one-time warning that
    # the setting is off and the car aims for the lane centre.
    if alert:
      self._lane_offset_failed = True
    if param_read:
      self._lane_offset_param_failed = True
    if self._lane_offset_log_limiter.should_log(time.monotonic()):
      cloudlog.exception("lane position preference failed; it is off and the car will aim for the centre of the lane")

  def _note_lane_offset_ok(self):
    self._lane_offset_failed = False
    self._lane_offset_log_limiter.reset()

  def _corner_steering(self, CS, lat_active: bool) -> float:
    """Pre-AP option: the wheel is asked for more or less, by what the motion sensor says about how much the car turns."""
    if self.CP.carFingerprint != 'TESLA_MODEL_S_PREAP' or self.calibrated_pose is None or self.corner_steering is None:
      return self.desired_curvature
    if self._frame % 100 == 0:
      self.corner_steering.on = read_corner_steering(self.params)
    motion = self.sm['deviceMotion']
    sensor_ok = self.sm.valid['deviceMotion'] and motion.angularVelocityDevice.valid and motion.sensorsOK and self.pose_calibrator.calib_valid
    asked = self.corner_steering.update(self.sm.updated['deviceMotion'], sensor_ok, float(self.calibrated_pose.angular_velocity.yaw),
                                        self.curvature, CS.vEgo, self.desired_curvature)
    return asked if lat_active and not self.sm.valid['lateralManeuverPlan'] else self.desired_curvature

  def update(self):
    self.sm.update(15)
    if self.sm.updated["extrinsicsCalibration"]:
      self.pose_calibrator.feed_extrinsics_calibration(self.sm['extrinsicsCalibration'])
    if self.sm.updated["deviceMotion"]:
      device_motion = Pose.from_device_motion(self.sm['deviceMotion'])
      self.calibrated_pose = self.pose_calibrator.build_calibrated_pose(device_motion)

  def state_control(self):
    CS = self.sm['carState']

    # Update VehicleModel
    lp = self.sm['vehicleParameters']
    x = max(lp.stiffnessFactor, 0.1)
    sr = max(lp.steerRatio, 0.1)
    self.VM.update_params(x, sr)

    steer_angle_without_offset = math.radians(CS.steeringAngleDeg - lp.angleOffsetDeg)
    self.curvature = -self.VM.calc_curvature(steer_angle_without_offset, CS.vEgo, lp.roll)

    # Update Torque Params
    if isinstance(self.LaC, LatControlTorque):
      torque_params = self.sm['lateralTorqueParameters']
      if self.sm.all_checks(['lateralTorqueParameters']) and torque_params.useParams:
        self.LaC.update_torque_parameters(torque_params.latAccelFactorFiltered, torque_params.latAccelOffsetFiltered,
                                           torque_params.frictionCoefficientFiltered)

    long_plan = self.sm['longitudinalPlan']
    model_v2 = self.sm['modelV2']

    CC = car.CarControl.new_message()
    CC.enabled = self.sm['selfdriveState'].enabled

    # Check which actuators can be enabled
    standstill = abs(CS.vEgo) <= max(self.CP.minSteerSpeed, 0.3) or CS.standstill
    CC.latActive = self.sm['selfdriveState'].active and not CS.steerFaultTemporary and not CS.steerFaultPermanent and \
                   (not standstill or self.CP.steerAtStandstill)
    # Pre-AP stays engaged in every gear, with steering paused in reverse. The
    # desired curvature follows the wheel meanwhile, so it resumes from there.
    if self.CP.carFingerprint == 'TESLA_MODEL_S_PREAP' and steering_paused(CS.gearShifter):
      CC.latActive = False
    # Pre-AP turns: the driver's hand or foot takes the steering at once, the same way
    CC.preapTurnPaused = self.turn_takeover.update(self.sm['selfdriveState'].active, model_v2.meta.turnState == log.TurnState.turning,
                                                   CS, self.curvature)
    # Pre-AP option: steering waits while the driver signals and drives slowly, the same way
    if self.CP.carFingerprint == 'TESLA_MODEL_S_PREAP':
      if self._frame % 100 == 0:
        self.signal_pause.max_speed = read_pause_speed(self.params)
      CC.preapSignalPaused = self.signal_pause.update(self.sm['selfdriveState'].active, model_v2.meta.laneChangeState == LaneChangeState.laneChangeStarting,
                                                      CS, self.curvature)
    if CC.preapTurnPaused or CC.preapSignalPaused:
      CC.latActive = False
    CC.longActive = CC.enabled and not any(e.overrideLongitudinal for e in self.sm['onroadEvents']) and self.CP.openpilotLongitudinalControl

    actuators = CC.actuators
    actuators.longControlState = self.LoC.long_control_state

    # Enable blinkers while lane changing
    if model_v2.meta.laneChangeState != LaneChangeState.off:
      CC.leftBlinker = model_v2.meta.laneChangeDirection == LaneChangeDirection.left
      CC.rightBlinker = model_v2.meta.laneChangeDirection == LaneChangeDirection.right

    if not CC.latActive:
      self.LaC.reset()
    if not CC.longActive:
      self.LoC.reset()

    CC.preapStopAhead = long_plan.preapStopAhead
    CC.preapStopTargets = long_plan.preapStopTargets
    CC.preapFollowSpeed = long_plan.preapFollowSpeed
    glass = self.sm['glassState']
    CC.preapWipeCount = glass.wipeCount
    CC.preapBeams = beams_for_car(str(glass.beams), self.sm.seen['glassState'], self.sm.alive['glassState'])

    # accel PID loop
    pid_accel_limits = self.CI.get_pid_accel_limits(self.CP, CS.vEgo, CS.vCruise * CV.KPH_TO_MS)
    actuators.accel = float(self.LoC.update(CC.longActive, CS, long_plan.aTarget, long_plan.shouldStop, pid_accel_limits))

    # Steering PID loop and lateral MPC
    # Reset desired curvature to current to avoid violating the limits on engage
    if self.sm.valid['lateralManeuverPlan']:
      new_desired_curvature = self.sm['lateralManeuverPlan'].desiredCurvature if CC.latActive else self.curvature
    else:
      new_desired_curvature = model_v2.action.desiredCurvature if CC.latActive else self.curvature
    # Lane position preference: bounded, yielding correction added BEFORE
    # clip_curvature so existing jerk/accel/curvature limits bound the
    # total. Only applied while latActive; the corrector still updates
    # while inactive so its authority decays instead of resuming stale.
    self._frame += 1
    _is_preap = (self.CP.brand == 'tesla' and self.CP.carFingerprint == 'TESLA_MODEL_S_PREAP')
    _maneuver = self.sm.valid['lateralManeuverPlan']
    _param_read = False
    try:
      # The settings read is inside the guard: if it fails, the preference
      # turns off with a one-time driver warning instead of stopping the
      # steering process.
      if self._frame % 100 == 0:  # ~1 s at DT_CTRL, live-editable
        _param_read = True
        self._lane_offset_cm = clamp_lane_offset_cm(self.params.get("DrivingLaneOffsetCm", return_default=True))
        self._lane_offset_param_failed = False
      _effective_cm = self._lane_offset_cm if (_is_preap and not _maneuver) else 0
      lat_inputs = inputs_from_model(model_v2, CS, _effective_cm, CC.latActive, dt=DT_CTRL)
      if lat_inputs is None:
        self._lat_offset.reset()
      else:
        delta_curvature = self._lat_offset.update(lat_inputs).delta_curvature
        if CC.latActive and math.isfinite(delta_curvature):
          new_desired_curvature += delta_curvature
      self._note_lane_offset_ok()
    except Exception:
      self._note_lane_offset_failure(alert=_param_read or (self._lane_offset_cm != 0 and _is_preap and not _maneuver),
                                     param_read=_param_read)
      self._lat_offset.reset()
    self.desired_curvature, curvature_limited = clip_curvature(CS.vEgo, self.desired_curvature, new_desired_curvature, lp.roll)
    lat_delay = self.sm["lateralDelay"].lateralDelay + LAT_SMOOTH_SECONDS

    actuators.curvature = self.desired_curvature
    try:
      asked_curvature = self._corner_steering(CS, CC.latActive)
    except Exception:  # an extra must never stop the steering process
      cloudlog.exception("corner steering failed, it is off for this drive")
      self.corner_steering, asked_curvature = None, self.desired_curvature
    steer, lateral_output, lac_log = self.LaC.update(CC.latActive, CS, self.VM, lp,
                                                     self.steer_limited_by_safety, asked_curvature,
                                                     curvature_limited, lat_delay)
    actuators.torque = float(steer)
    if self.CP.steerControlType == car.CarParams.SteerControlType.curvature:
      actuators.curvature = float(lateral_output)
    else:
      actuators.steeringAngleDeg = float(lateral_output)
    # Ensure no NaNs/Infs
    for p in ACTUATOR_FIELDS:
      attr = getattr(actuators, p)
      if not isinstance(attr, Number):
        continue

      if not math.isfinite(attr):
        cloudlog.error(f"actuators.{p} not finite {actuators.to_dict()}")
        setattr(actuators, p, 0.0)

    return CC, lac_log

  def publish(self, CC, lac_log):
    CS = self.sm['carState']

    # Orientation and angle rates can be useful for carcontroller
    # Only calibrated (car) frame is relevant for the carcontroller
    CC.currentCurvature = self.curvature
    if self.calibrated_pose is not None:
      CC.orientationNED = self.calibrated_pose.orientation.xyz.tolist()
      CC.angularVelocity = self.calibrated_pose.angular_velocity.xyz.tolist()

    CC.cruiseControl.override = CC.enabled and not CC.longActive and self.CP.openpilotLongitudinalControl
    CC.cruiseControl.cancel = CS.cruiseState.enabled and (not CC.enabled or not self.CP.pcmCruise)
    CC.cruiseControl.resume = CC.enabled and CS.cruiseState.standstill and not self.sm['longitudinalPlan'].shouldStop

    hudControl = CC.hudControl
    hudControl.setSpeed = float(CS.vCruiseCluster * CV.KPH_TO_MS)
    hudControl.speedVisible = CC.enabled
    hudControl.lanesVisible = CC.enabled
    hudControl.leadVisible = self.sm['longitudinalPlan'].hasLead
    hudControl.leadDistanceBars = self.sm['selfdriveState'].personality.raw + 1
    hudControl.visualAlert = self.sm['selfdriveState'].alertHudVisual

    hudControl.rightLaneVisible = True
    hudControl.leftLaneVisible = True
    if self.sm.valid['driverAssistance']:
      hudControl.leftLaneDepart = self.sm['driverAssistance'].leftLaneDeparture
      hudControl.rightLaneDepart = self.sm['driverAssistance'].rightLaneDeparture

    if self.sm['selfdriveState'].active:
      CO = self.sm['carOutput']
      if self.CP.steerControlType == car.CarParams.SteerControlType.angle:
        self.steer_limited_by_safety = abs(CC.actuators.steeringAngleDeg - CO.actuatorsOutput.steeringAngleDeg) > \
                                              STEER_ANGLE_SATURATION_THRESHOLD
      else:
        self.steer_limited_by_safety = abs(CC.actuators.torque - CO.actuatorsOutput.torque) > 1e-2

    # TODO: both controlsState and carControl valids should be set by
    #       sm.all_checks(), but this creates a circular dependency

    # controlsState
    dat = messaging.new_message('controlsState')
    dat.valid = CS.canValid
    cs = dat.controlsState

    cs.curvature = self.curvature
    cs.laneOffsetUnavailable = bool(self._lane_offset_failed or self._lane_offset_param_failed)
    cs.longitudinalPlanMonoTime = self.sm.logMonoTime['longitudinalPlan']
    cs.lateralPlanMonoTime = self.sm.logMonoTime['modelV2']
    cs.desiredCurvature = self.desired_curvature
    cs.longControlState = self.LoC.long_control_state
    cs.upAccelCmd = float(self.LoC.pid.p)
    cs.uiAccelCmd = float(self.LoC.pid.i)
    cs.ufAccelCmd = float(self.LoC.pid.f)
    cs.forceDecel = bool(self.sm['driverMonitoringState'].noResponseForceDecel or
                         (self.sm['selfdriveState'].state == State.softDisabling))

    # trigger the car's stock driver monitoring escalation
    CC.driverMonitoringEscalation = cs.forceDecel

    lat_tuning = self.CP.lateralTuning.which()
    if self.CP.steerControlType == car.CarParams.SteerControlType.angle:
      cs.lateralControlState.angleState = lac_log
    elif self.CP.steerControlType == car.CarParams.SteerControlType.curvature:
      cs.lateralControlState.curvatureState = lac_log
    elif lat_tuning == 'pid':
      cs.lateralControlState.pidState = lac_log
    elif lat_tuning == 'torque':
      cs.lateralControlState.torqueState = lac_log

    self.pm.send('controlsState', dat)

    # carControl
    cc_send = messaging.new_message('carControl')
    cc_send.valid = CS.canValid
    cc_send.carControl = CC
    self.pm.send('carControl', cc_send)

  def run(self):
    rk = Ratekeeper(100, print_delay_threshold=None)
    while True:
      self.update()
      CC, lac_log = self.state_control()
      self.publish(CC, lac_log)
      rk.monitor_time()


def main():
  config_realtime_process(4, Priority.CTRL_HIGH)
  controls = Controls()
  controls.run()


if __name__ == "__main__":
  main()
