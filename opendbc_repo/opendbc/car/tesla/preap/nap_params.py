"""
NAP (NotAutopilot) Parameter Keys

Single source of truth for all NAP param key names used by
the UI settings panel and Tesla Pre-AP car code.

Storage: openpilot Params system (params_keys.h)
"""
import math

# Top speed for following, stored in mph on every car
FOLLOW_MAX_SPEED_MIN = 25
FOLLOW_MAX_SPEED_MAX = 75
FOLLOW_MAX_SPEED_STEP = 5
FOLLOW_MAX_SPEED_DEFAULT = 75


def clamp_follow_max_speed(value) -> int:
  try:
    value = float(value)
  except (TypeError, ValueError):
    return FOLLOW_MAX_SPEED_DEFAULT
  if not math.isfinite(value):
    return FOLLOW_MAX_SPEED_DEFAULT
  return int(max(FOLLOW_MAX_SPEED_MIN, min(FOLLOW_MAX_SPEED_MAX, round(value))))


def follow_max_speed_units(mph, speed_units) -> int:
  """The setting in the units of the cluster, rounded down to a speed cruise can be set to."""
  mph = clamp_follow_max_speed(mph)
  return mph if speed_units == "MPH" else int(mph * 1.609344)


def follow_max_speed_choices() -> list[int]:
  return list(range(FOLLOW_MAX_SPEED_MIN, FOLLOW_MAX_SPEED_MAX + 1, FOLLOW_MAX_SPEED_STEP))


def follow_max_speed_label(mph, is_metric: bool) -> str:
  units = "KPH" if is_metric else "MPH"
  return f"{follow_max_speed_units(mph, units)} {'km/h' if is_metric else 'mph'}"


# Wait between the turn signal and a lane change on the signal alone, in tenths of a second
LANE_CHANGE_DELAY_MAX = 50
LANE_CHANGE_DELAY_DEFAULT = 15


def clamp_lane_change_delay(value) -> int:
  try:
    value = float(value)
  except (TypeError, ValueError):
    return LANE_CHANGE_DELAY_DEFAULT
  if not math.isfinite(value):
    return LANE_CHANGE_DELAY_DEFAULT
  return int(max(0, min(LANE_CHANGE_DELAY_MAX, round(value))))


# "Steering stays on": what the brake does to steering while it is on.
# 0 keep steering (speed control drops), 1 pause: brake at/below the pause
# speed turns steering off too, 2 brake always turns steering off.
BRAKE_KEEP_STEERING = 0
BRAKE_PAUSE_BELOW_SPEED = 1
BRAKE_STEERING_OFF = 2
STEERING_PAUSE_SPEED_MIN = 5
STEERING_PAUSE_SPEED_MAX = 35
STEERING_PAUSE_SPEED_DEFAULT = 15


def clamp_brake_behavior(value) -> int:
  try:
    value = int(float(value))
  except (TypeError, ValueError):
    return BRAKE_KEEP_STEERING
  return value if value in (BRAKE_KEEP_STEERING, BRAKE_PAUSE_BELOW_SPEED, BRAKE_STEERING_OFF) else BRAKE_KEEP_STEERING


# What is heard when regen won't be enough. The warnings themselves are the same.
REGEN_ALARM_LOUD = 0           # the loudest sound from the first warning
REGEN_ALARM_LOW_THEN_LOUD = 1
REGEN_ALARM_LOW = 2
REGEN_ALARM_NO_SOUND = 3       # on the screen only


def clamp_regen_alarm(value) -> int:
  try:
    number = float(value)
  except (TypeError, ValueError):
    return REGEN_ALARM_LOW_THEN_LOUD
  # not the nearest choice: a damaged setting must never end up as no sound
  return int(number) if number in (REGEN_ALARM_LOUD, REGEN_ALARM_LOW, REGEN_ALARM_NO_SOUND) else REGEN_ALARM_LOW_THEN_LOUD


def clamp_steering_pause_speed(value) -> int:
  try:
    value = float(value)
  except (TypeError, ValueError):
    return STEERING_PAUSE_SPEED_DEFAULT
  if not math.isfinite(value):
    return STEERING_PAUSE_SPEED_DEFAULT
  return int(max(STEERING_PAUSE_SPEED_MIN, min(STEERING_PAUSE_SPEED_MAX, round(value))))


class NAPParamKeys:
  # Longitudinal Control
  ADAPTIVE_ACCEL = "NAPAdaptiveAccel"
  PEDAL_ENABLED = "NAPPedalEnabled"
  FOLLOW_DISTANCE = "NAPFollowGap"  # 1-7 = 2.0-4.0 s, also the stalk dial's seven positions
  FOLLOW_LEAD_ENABLED = "NAPFollowLeadEnabled"  # stalk-emulated ACC, no pedal
  FOLLOW_MAX_SPEED = "NAPFollowMaxSpeed"  # mph, 25-75
  SIGNAL_LANE_CHANGE = "NAPSignalLaneChange"  # lane changes on the turn signal alone, after a crash warning
  SIGNAL_LANE_CHANGE_DELAY = "NAPSignalLaneChangeDelay"  # tenths of a second, 0-50
  TURN_STEERING = "NAPTurnSteering"  # the car steers turns, experimental, after its own warning

  # Driving-enjoyment mods: all off by default (params_keys.h), except that steering stays on when you brake
  STEERING_STAYS_ON = "NAPSteeringStaysOn"
  STEERING_BRAKE_BEHAVIOR = "NAPSteeringBrakeBehavior"
  STEERING_PAUSE_SPEED = "NAPSteeringPauseSpeed"  # mph
  REGEN_ALARM = "NAPRegenAlarm"  # what is heard when regen won't be enough
  DEVELOPER_HUD = "NAPDeveloperHud"
  CURVE_SPEED = "NAPCurveSpeed"
  CURVE_SPEED_STRENGTH = "NAPCurveSpeedStrength"
  SPEED_LIMIT_ASSIST = "NAPSpeedLimitAssist"
  SPEED_LIMIT_OFFSET = "NAPSpeedLimitOffset"  # mph
  SPEED_LIMIT_UNKNOWN = "NAPSpeedLimitUnknown"  # 0 hold the last one, 1 go by the maximum
  CONDITIONAL_EXPERIMENTAL = "NAPConditionalExperimental"
  COND_EXP_CURVE = "NAPCondExpCurve"
  COND_EXP_LEAD = "NAPCondExpLead"
  COND_EXP_STOP = "NAPCondExpStop"
  DRIVING_MODEL = "NAPDrivingModel"
  GREEN_LIGHT_ALERT = "NAPGreenLightAlert"
  LEAD_DEPARTED_ALERT = "NAPLeadDepartedAlert"
  RAINBOW_PATH = "NAPRainbowPath"
  ROUTINE_ALERT_VOLUME = "NAPRoutineAlertVolume"  # index 0-3, routine sounds only, warnings floored at stock
  SCREEN_DIM_CAP = "NAPScreenDimCap"  # 0 stock, 1 dimmer, 2 dimmest; alerts bypass
  THEME = "NAPTheme"
  CLOSED_COURSE_JOYSTICK = "NAPClosedCourseJoystick"
  SETTINGS_BACKUP = "NAPSettingsBackup"  # experimental: JSON copy of option settings, see ui/lib/settings_backup.py

  # Wipers and high beams from the camera (body.py)
  AUTO_WIPERS = "NAPAutoWipers"
  AUTO_BEAMS = "NAPAutoBeams"

  # Pedal Hardware
  PEDAL_PROFILE = "NAPPedalProfile"
  PEDAL_CAN_BUS = "NAPPedalCanBus"
  PEDAL_CALIB_DONE = "NAPPedalCalibDone"
  PEDAL_CALIB_MIN = "NAPPedalCalibMin"
  PEDAL_CALIB_MAX = "NAPPedalCalibMax"
  PEDAL_CALIB_FACTOR = "NAPPedalCalibFactor"
  PEDAL_CALIB_ZERO = "NAPPedalCalibZero"

  # Radar
  RADAR_ENABLED = "NAPRadarEnabled"
  RADAR_BEHIND_NOSECONE = "NAPRadarBehindNosecone"
  RADAR_OFFSET = "NAPRadarOffset"

  # iBooster / Braking
  IBOOSTER_ENABLED = "NAPiBoosterEnabled"
  BRAKE_FACTOR = "NAPBrakeFactor"

  # Speed tests (speed_test.py)
  SPEED_TEST_REQUEST = "NAPSpeedTestRequest"
  CRUISE_TUNE = "NAPCruiseTune"
  CRUISE_TUNE_BEFORE = "NAPCruiseTuneBefore"  # what it was before this drive's first change
  SPEED_TEST_RESULT = "NAPSpeedTestResult"

  # Advanced
  FORCE_PRE_AP = "NAPForcePreAP"


# Default values matching params_keys.h declarations
DEFAULTS = {
  NAPParamKeys.ADAPTIVE_ACCEL: True,
  NAPParamKeys.PEDAL_ENABLED: False,
  NAPParamKeys.FOLLOW_DISTANCE: 5,  # 3.0 s
  NAPParamKeys.FOLLOW_LEAD_ENABLED: True,
  NAPParamKeys.FOLLOW_MAX_SPEED: FOLLOW_MAX_SPEED_DEFAULT,
  NAPParamKeys.SIGNAL_LANE_CHANGE: False,
  NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY: LANE_CHANGE_DELAY_DEFAULT,
  NAPParamKeys.TURN_STEERING: False,
  NAPParamKeys.STEERING_STAYS_ON: True,  # on purpose: braking never ended steering on this car (owner, 2026-12-24)
  NAPParamKeys.STEERING_BRAKE_BEHAVIOR: BRAKE_KEEP_STEERING,
  NAPParamKeys.STEERING_PAUSE_SPEED: STEERING_PAUSE_SPEED_DEFAULT,
  NAPParamKeys.REGEN_ALARM: REGEN_ALARM_LOW_THEN_LOUD,
  NAPParamKeys.DEVELOPER_HUD: False,
  NAPParamKeys.CURVE_SPEED: False,
  NAPParamKeys.CURVE_SPEED_STRENGTH: 1,
  NAPParamKeys.SPEED_LIMIT_ASSIST: False,
  NAPParamKeys.SPEED_LIMIT_OFFSET: 0,
  NAPParamKeys.SPEED_LIMIT_UNKNOWN: 0,
  NAPParamKeys.CONDITIONAL_EXPERIMENTAL: False,
  NAPParamKeys.COND_EXP_CURVE: True,
  NAPParamKeys.COND_EXP_LEAD: True,
  NAPParamKeys.COND_EXP_STOP: False,
  NAPParamKeys.DRIVING_MODEL: "stock",
  NAPParamKeys.GREEN_LIGHT_ALERT: False,
  NAPParamKeys.LEAD_DEPARTED_ALERT: False,
  NAPParamKeys.RAINBOW_PATH: False,
  NAPParamKeys.THEME: 0,
  NAPParamKeys.CLOSED_COURSE_JOYSTICK: False,
  NAPParamKeys.AUTO_WIPERS: False,
  NAPParamKeys.AUTO_BEAMS: False,
  NAPParamKeys.PEDAL_PROFILE: 4,
  NAPParamKeys.PEDAL_CAN_BUS: 2,
  NAPParamKeys.PEDAL_CALIB_DONE: False,
  NAPParamKeys.PEDAL_CALIB_MIN: -3.0,
  NAPParamKeys.PEDAL_CALIB_MAX: 99.6,
  NAPParamKeys.PEDAL_CALIB_FACTOR: 1.0,
  NAPParamKeys.PEDAL_CALIB_ZERO: 0.0,
  NAPParamKeys.RADAR_ENABLED: False,
  NAPParamKeys.RADAR_BEHIND_NOSECONE: False,
  NAPParamKeys.RADAR_OFFSET: 0.0,
  NAPParamKeys.IBOOSTER_ENABLED: False,
  NAPParamKeys.BRAKE_FACTOR: 1.0,
  NAPParamKeys.FORCE_PRE_AP: False,
}
