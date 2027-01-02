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
# mph: steering waits below this while the driver signals. Lane changes start above 20
SIGNAL_PAUSE_SPEEDS = (5, 10, 15, 20)


def clamp_brake_behavior(value) -> int:
  try:
    value = int(float(value))
  except (TypeError, ValueError):
    return BRAKE_KEEP_STEERING
  return value if value in (BRAKE_KEEP_STEERING, BRAKE_PAUSE_BELOW_SPEED, BRAKE_STEERING_OFF) else BRAKE_KEEP_STEERING


# What is heard when regen won't be enough. The warnings themselves are the same.
# Anything softer than the default counts only with the safety warning for that
# same choice accepted (owner, 2026-12-25), see regen_alarm_choice().
REGEN_ALARM_LOUD = 0           # default: the loudest sound as soon as it says Brake Now, a low one before that
REGEN_ALARM_LOW_THEN_LOUD = 1
REGEN_ALARM_LOW = 2
REGEN_ALARM_NO_SOUND = 3       # on the screen only


def clamp_regen_alarm(value) -> int:
  try:
    number = float(value)
  except (TypeError, ValueError):
    return REGEN_ALARM_LOUD
  # not the nearest choice: a damaged setting must never end up softer
  return int(number) if number in (REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_LOW, REGEN_ALARM_NO_SOUND) else REGEN_ALARM_LOUD


def regen_alarm_choice(saved, accepted) -> int:
  """The choice in force. A softer one that was saved, restored or written without its warning is the loudest."""
  choice = clamp_regen_alarm(saved)
  return choice if choice == clamp_regen_alarm(accepted) else REGEN_ALARM_LOUD


def read_regen_alarm(params) -> int:
  return regen_alarm_choice(params.get(NAPParamKeys.REGEN_ALARM), params.get(NAPParamKeys.REGEN_ALARM_ACCEPTED))


def save_regen_alarm(params, choice: int):
  """Only for the settings pages, and for a softer choice only once its warning is accepted."""
  # cut off in between, the two differ and the alarm is the loudest
  params.put(NAPParamKeys.REGEN_ALARM_ACCEPTED, choice, block=True)
  params.put(NAPParamKeys.REGEN_ALARM, choice, block=True)


def clamp_signal_pause_speed(value) -> int:
  return value if value in SIGNAL_PAUSE_SPEEDS else SIGNAL_PAUSE_SPEEDS[-1]


# What a full push of the cruise stalk does (stalk_push.py). The number goes to the panda as it is.
STALK_PUSH_OFF = 0  # the car's own 5 mph
STALK_PUSH_ONE = 1  # default (owner, 2026-12-25): 1 mph, the car's jump is taken back
STALK_PUSH_FREE = (STALK_PUSH_OFF, STALK_PUSH_ONE)
# Experimental: each counts only after its warning was accepted, else it is ONE
# Slow and go, for a push that is held
STALK_PUSH_HELD = 2
# The same at once, above 35 mph only
STALK_PUSH_FAST = 3
# Down: the present speed is the maximum. Up: the earlier one again
STALK_PUSH_MATCH = 4
# Calm traffic on and off
STALK_PUSH_CALM = 5
# Following distance
STALK_PUSH_GAP = 6
# Held: 1 mph after the other, getting faster
STALK_PUSH_RAMP = 7
# Held up: faster until released. Held down: full regen
STALK_PUSH_PASS = 8
# Without its line here, a choice is gone from the settings and counts as ONE
STALK_PUSH_CHOICES = STALK_PUSH_FREE + (
  # slow and go
  STALK_PUSH_HELD,
  # by speed
  STALK_PUSH_FAST,
  # match traffic
  STALK_PUSH_MATCH,
  # calm traffic
  STALK_PUSH_CALM,
  # gap
  STALK_PUSH_GAP,
  # ramp
  STALK_PUSH_RAMP,
  # pass
  STALK_PUSH_PASS,
)


def clamp_stalk_push(value) -> int:
  try:
    number = float(value)
  except (TypeError, ValueError):
    return STALK_PUSH_ONE
  return int(number) if number in STALK_PUSH_CHOICES else STALK_PUSH_ONE


def stalk_push_in_force(saved, accepted) -> int:
  """An experimental choice that was saved, restored or written without its warning is 1 mph."""
  choice = clamp_stalk_push(saved)
  return choice if choice in STALK_PUSH_FREE or choice == clamp_stalk_push(accepted) else STALK_PUSH_ONE


def read_stalk_push(params) -> int:
  return stalk_push_in_force(params.get(NAPParamKeys.STALK_PUSH), params.get(NAPParamKeys.STALK_PUSH_ACCEPTED))


def save_stalk_push(params, choice: int):
  """Only for the settings pages, and for an experimental choice only once its warning is accepted."""
  params.put(NAPParamKeys.STALK_PUSH_ACCEPTED, choice, block=True)
  params.put(NAPParamKeys.STALK_PUSH, choice, block=True)


# As in openpilot's driving_prefs.py: 1 is 2.0 s. Under it, down to 0.7 s, only once the warning was accepted
FOLLOW_GAP_MIN, FOLLOW_GAP_MAX, FOLLOW_GAP_DEFAULT = 1, 7, 5
FOLLOW_GAP_SHORTEST = -4


def clamp_follow_gap(value, short_accepted=False) -> int:
  try:
    return max(FOLLOW_GAP_SHORTEST if short_accepted else FOLLOW_GAP_MIN, min(FOLLOW_GAP_MAX, int(value)))
  except (TypeError, ValueError, OverflowError):
    return FOLLOW_GAP_DEFAULT


def clamp_steering_pause_speed(value) -> int:
  try:
    value = float(value)
  except (TypeError, ValueError):
    return STEERING_PAUSE_SPEED_DEFAULT
  if not math.isfinite(value):
    return STEERING_PAUSE_SPEED_DEFAULT
  return int(max(STEERING_PAUSE_SPEED_MIN, min(STEERING_PAUSE_SPEED_MAX, round(value))))


# The owner's favorites for diagnosis (2026-12-29), in the order in which the driving screen shows them
CAN_SIGNALS_DEFAULT = "motor_torque,battery_current,cac,cell_min,cell_max,isolation"


class NAPParamKeys:
  # Longitudinal Control
  ADAPTIVE_ACCEL = "NAPAdaptiveAccel"
  PEDAL_ENABLED = "NAPPedalEnabled"
  FOLLOW_DISTANCE = "NAPFollowGap"  # 1-7 = 2.0-4.0 s, also the stalk dial's seven positions. 0 to -4 = 1.8-0.7 s
  SHORT_GAP_ACCEPTED = "NAPShortGapAccepted"  # the warning about gaps under 2 s. Never back up or restore
  FOLLOW_LEAD_ENABLED = "NAPFollowLeadEnabled"  # stalk-emulated ACC, no pedal
  FOLLOW_MAX_SPEED = "NAPFollowMaxSpeed"  # mph, 25-75
  PULL_ANSWER = "NAPPullAnswer"  # say why a pull gave steering alone, and a pull works again after a refusal
  STALK_PUSH = "NAPStalkPush"  # what a full push of the cruise stalk does. Counts from the next start
  STALK_PUSH_ACCEPTED = "NAPStalkPushAccepted"  # the choice whose warning was accepted. Never back up or restore
  TRAFFIC_BEFORE = "NAPTrafficBefore"  # there while TRAFFIC of the quick controls is on
  SIGNAL_LANE_CHANGE = "NAPSignalLaneChange"  # lane changes on the turn signal alone, after a crash warning
  SIGNAL_LANE_CHANGE_DELAY = "NAPSignalLaneChangeDelay"  # tenths of a second, 0-50
  TURN_STEERING = "NAPTurnSteering"  # the car steers turns, experimental, after its own warning

  # Driving-enjoyment mods: all off by default (params_keys.h), except that steering stays on when you brake
  STEERING_STAYS_ON = "NAPSteeringStaysOn"
  STEERING_BRAKE_BEHAVIOR = "NAPSteeringBrakeBehavior"
  STEERING_PAUSE_SPEED = "NAPSteeringPauseSpeed"  # mph
  WHY_SLOWER = "NAPWhySlower"  # under MAX: traffic, curve, limit or stop, see controls/lib/slower_reason.py
  STEER_CHECK = "NAPSteerCheck"  # warn when the wheel doesn't follow, see selfdrived/steer_check.py
  SIGNAL_PAUSE = "NAPSignalPause"  # steering waits while signalling, see controls/lib/signal_pause.py
  SIGNAL_PAUSE_SPEED = "NAPSignalPauseSpeed"  # mph
  REGEN_ALARM = "NAPRegenAlarm"  # what is heard when regen won't be enough
  REGEN_ALARM_ACCEPTED = "NAPRegenAlarmAccepted"  # the choice whose safety warning was accepted. Never back up or restore
  DEVELOPER_HUD = "NAPDeveloperHud"
  CAN_SIGNALS = "NAPCanSignals"  # both driving screens, see ui/lib/can_signals.py
  CAN_SIGNAL_LIST = "NAPCanSignalList"  # which ones, up to six
  CORNER_STEERING = "NAPCornerSteering"  # steering makes up for a car that turns more or less than it should, controls/lib/corner_steering.py
  CURVE_SPEED = "NAPCurveSpeed"
  CURVE_SPEED_STRENGTH = "NAPCurveSpeedStrength"
  CURVE_SPEED_OFFSET = "NAPCurveSpeedOffset"  # percent, 0 to 30
  SPEED_LIMIT_ASSIST = "NAPSpeedLimitAssist"
  SPEED_LIMIT_OFFSET = "NAPSpeedLimitOffset"  # mph
  MAP_STOP_SIGNS = "NAPMapStopSigns"  # slow for the stop signs on the speed limit map
  SPEED_LIMIT_UNKNOWN = "NAPSpeedLimitUnknown"  # 0 hold the last one, 1 go by the maximum
  CONDITIONAL_EXPERIMENTAL = "NAPConditionalExperimental"
  COND_EXP_CURVE = "NAPCondExpCurve"
  COND_EXP_LEAD = "NAPCondExpLead"
  COND_EXP_STOP = "NAPCondExpStop"
  DRIVING_MODEL = "NAPDrivingModel"
  GREEN_LIGHT_ALERT = "NAPGreenLightAlert"
  LEAD_DEPARTED_ALERT = "NAPLeadDepartedAlert"
  RAINBOW_PATH = "NAPRainbowPath"
  QUICK_CONTROLS = "NAPQuickControls"  # comma 3X driving screen, see ui/onroad/quick_controls.py
  NEW_LOOK = "NAPNewLook"  # comma 3X driving screen, see ui/onroad/side_view.py
  NEW_MENUS = "NAPNewMenus"  # settings pages of both commas, see ui/lib/settings_map.py
  STATUS_LINE = "NAPStatusLine"  # both driving screens, see ui/lib/status_line.py
  OWN_SPEED = "NAPOwnSpeed"  # comma 4 driving screen, see ui/mici/onroad/own_speed.py
  STANDSTILL_TIMER = "NAPStandstillTimer"  # see ui/lib/standstill.py
  MARK_KEY = "NAPMarkKey"  # comma 3X driving screen, see ui/onroad/mark_key.py
  SCREEN_COLORS = "NAPScreenColors"  # 0 calm, 1 bright, see ui/lib/calm.py
  SCREEN_NIGHT_DIM = "NAPScreenNightDim"  # 0-2, see ui/lib/screen_dim.py
  ROUTINE_ALERT_VOLUME = "NAPRoutineAlertVolume"  # 0-3: 25, 50, 75, 100%, see ui/lib/alert_volumes.py
  THEME = "NAPTheme"
  CLOSED_COURSE_JOYSTICK = "NAPClosedCourseJoystick"
  SETTINGS_BACKUP = "NAPSettingsBackup"  # experimental: JSON copy of option settings, see ui/lib/settings_backup.py

  # Wipers and high beams from the camera (body.py)
  AUTO_WIPERS = "NAPAutoWipers"
  AUTO_BEAMS = "NAPAutoBeams"

  # Pedal Hardware
  PEDAL_PROFILE = "NAPPedalProfile"
  STOP_AND_GO = "NAPStopAndGo"  # pedal box only: speed control comes back after a stop, see stop_go.py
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
  NAPParamKeys.SHORT_GAP_ACCEPTED: False,
  NAPParamKeys.FOLLOW_LEAD_ENABLED: True,
  NAPParamKeys.FOLLOW_MAX_SPEED: FOLLOW_MAX_SPEED_DEFAULT,
  NAPParamKeys.STALK_PUSH: STALK_PUSH_ONE,
  NAPParamKeys.STALK_PUSH_ACCEPTED: STALK_PUSH_ONE,
  NAPParamKeys.PULL_ANSWER: False,
  NAPParamKeys.SIGNAL_LANE_CHANGE: False,
  NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY: LANE_CHANGE_DELAY_DEFAULT,
  NAPParamKeys.TURN_STEERING: False,
  NAPParamKeys.STEERING_STAYS_ON: True,  # on purpose: braking never ended steering on this car (owner, 2026-12-24)
  NAPParamKeys.STEERING_BRAKE_BEHAVIOR: BRAKE_KEEP_STEERING,
  NAPParamKeys.STEERING_PAUSE_SPEED: STEERING_PAUSE_SPEED_DEFAULT,
  NAPParamKeys.SIGNAL_PAUSE: False,
  NAPParamKeys.STEER_CHECK: False,
  NAPParamKeys.WHY_SLOWER: False,
  NAPParamKeys.SIGNAL_PAUSE_SPEED: SIGNAL_PAUSE_SPEEDS[-1],
  NAPParamKeys.REGEN_ALARM: REGEN_ALARM_LOUD,
  NAPParamKeys.REGEN_ALARM_ACCEPTED: REGEN_ALARM_LOUD,
  NAPParamKeys.DEVELOPER_HUD: False,
  NAPParamKeys.CAN_SIGNALS: False,
  NAPParamKeys.CAN_SIGNAL_LIST: CAN_SIGNALS_DEFAULT,
  NAPParamKeys.CORNER_STEERING: False,
  NAPParamKeys.CURVE_SPEED: False,
  NAPParamKeys.CURVE_SPEED_STRENGTH: 1,
  NAPParamKeys.CURVE_SPEED_OFFSET: 0,
  NAPParamKeys.SPEED_LIMIT_ASSIST: False,
  NAPParamKeys.MAP_STOP_SIGNS: False,
  NAPParamKeys.SPEED_LIMIT_OFFSET: 0,
  NAPParamKeys.SPEED_LIMIT_UNKNOWN: 0,
  NAPParamKeys.CONDITIONAL_EXPERIMENTAL: False,
  NAPParamKeys.COND_EXP_CURVE: True,
  NAPParamKeys.COND_EXP_LEAD: True,
  NAPParamKeys.COND_EXP_STOP: False,
  NAPParamKeys.DRIVING_MODEL: "stock",
  NAPParamKeys.GREEN_LIGHT_ALERT: False,
  NAPParamKeys.LEAD_DEPARTED_ALERT: False,
  NAPParamKeys.ROUTINE_ALERT_VOLUME: 3,
  NAPParamKeys.SCREEN_COLORS: 0,
  NAPParamKeys.SCREEN_NIGHT_DIM: 0,
  NAPParamKeys.QUICK_CONTROLS: False,
  NAPParamKeys.NEW_LOOK: False,
  NAPParamKeys.NEW_MENUS: True,
  NAPParamKeys.STATUS_LINE: False,
  NAPParamKeys.MARK_KEY: False,
  NAPParamKeys.OWN_SPEED: False,
  NAPParamKeys.STANDSTILL_TIMER: False,
  NAPParamKeys.RAINBOW_PATH: False,
  NAPParamKeys.THEME: 0,
  NAPParamKeys.CLOSED_COURSE_JOYSTICK: False,
  NAPParamKeys.AUTO_WIPERS: False,
  NAPParamKeys.AUTO_BEAMS: False,
  NAPParamKeys.PEDAL_PROFILE: 4,
  NAPParamKeys.STOP_AND_GO: False,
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
