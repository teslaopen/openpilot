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
