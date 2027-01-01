"""The options that Tesla Open adds, here for a 2025-26 Ford Maverick.

Here are their saved names, their values as installed and their limits, for what drives, what draws and the settings pages.
What each one does is said where it is used. An option that the Tesla branches have too keeps its name (NAP...), so that work on
one branch fits the other. What counts only behind a warning does not (MAV...): an answer that was given in another car must
not count here, also when the same comma moves over.
"""
import math

from openpilot.common.constants import CV

MAVERICK = "FORD_MAVERICK_MK1_5"  # as opendbc calls it


def is_maverick(CP) -> bool:
  return CP is not None and CP.carFingerprint == MAVERICK


class OptionKeys:
  NEW_MENUS = "NAPNewMenus"  # settings pages of both commas, see ui/lib/settings_map.py
  SETTINGS_BACKUP = "NAPSettingsBackup"  # a JSON copy of the options, see ui/lib/settings_backup.py

  # Driving screen
  SCREEN_COLORS = "NAPScreenColors"  # 0 calm, 1 bright, see ui/lib/calm.py
  SCREEN_NIGHT_DIM = "NAPScreenNightDim"  # 0-2, see ui/lib/screen_dim.py
  THEME = "NAPTheme"  # color of the path, see ui/lib/theme_path.py
  RAINBOW_PATH = "NAPRainbowPath"
  OWN_SPEED = "NAPOwnSpeed"  # comma 4, see ui/mici/onroad/own_speed.py
  STANDSTILL_TIMER = "NAPStandstillTimer"  # see ui/lib/standstill.py
  MARK_KEY = "NAPMarkKey"  # comma 3X, see ui/onroad/mark_key.py
  NEW_LOOK = "NAPNewLook"  # comma 3X, see ui/onroad/side_view.py
  QUICK_CONTROLS = "NAPQuickControls"  # one-tap settings while driving, see ui/lib/quick_controls.py
  STATUS_LINE = "NAPStatusLine"  # see ui/lib/status_line.py
  DEVELOPER_HUD = "NAPDeveloperHud"  # see ui/lib/dev_hud.py

  # Sounds and warnings
  LEAD_DEPARTED_ALERT = "NAPLeadDepartedAlert"  # see selfdrived/chimes.py
  GREEN_LIGHT_ALERT = "NAPGreenLightAlert"
  ROUTINE_ALERT_VOLUME = "NAPRoutineAlertVolume"  # 0-3: 25, 50, 75, 100%, see ui/lib/alert_volumes.py
  STEER_CHECK = "NAPSteerCheck"  # warn when the wheel doesn't follow, see selfdrived/steer_check.py

  # Each counts only after its warning
  THIS_IS_A_MAVERICK = "MAVThisIsAMaverick"  # for a comma that does not recognize the truck, see selfdrive/car/card.py
  SIGNAL_LANE_CHANGE = "MAVSignalLaneChange"  # lane changes on the turn signal alone, see controls/lib/desire_helper.py
  SIGNAL_LANE_CHANGE_DELAY = "NAPSignalLaneChangeDelay"  # tenths of a second, 0-50

  # Speed limits (selfdrive/speedlimit)
  SPEED_LIMIT_ASSIST = "NAPSpeedLimitAssist"  # only sets a speed while openpilot controls it
  SPEED_LIMIT_OFFSET = "NAPSpeedLimitOffset"  # mph
  SPEED_LIMIT_UNKNOWN = "NAPSpeedLimitUnknown"  # 0 hold the last one, 1 go by the maximum
  WHY_SLOWER = "NAPWhySlower"  # under MAX: traffic, curve, limit or stop, see controls/lib/slower_reason.py


# Wait between the turn signal and a lane change on the signal alone, in tenths of a second
LANE_CHANGE_DELAY_MAX = 50
LANE_CHANGE_DELAY_DEFAULT = 15

K = OptionKeys
# As installed. The same as in common/params_keys.h
DEFAULTS = {
  K.NEW_MENUS: True,
  K.SCREEN_COLORS: 0,
  K.SCREEN_NIGHT_DIM: 0,
  K.THEME: 0,
  K.RAINBOW_PATH: False,
  K.OWN_SPEED: False,
  K.STANDSTILL_TIMER: False,
  K.MARK_KEY: False,
  K.NEW_LOOK: False,
  K.QUICK_CONTROLS: False,
  K.STATUS_LINE: False,
  K.DEVELOPER_HUD: False,
  K.LEAD_DEPARTED_ALERT: False,
  K.GREEN_LIGHT_ALERT: False,
  K.ROUTINE_ALERT_VOLUME: 3,
  K.STEER_CHECK: False,
  K.THIS_IS_A_MAVERICK: False,
  K.SIGNAL_LANE_CHANGE: False,
  K.SIGNAL_LANE_CHANGE_DELAY: LANE_CHANGE_DELAY_DEFAULT,
  K.SPEED_LIMIT_ASSIST: False,
  K.SPEED_LIMIT_OFFSET: 0,
  K.SPEED_LIMIT_UNKNOWN: 0,
  K.WHY_SLOWER: False,
}


def clamp_int(value, low: int, high: int, default: int) -> int:
  """A saved number may be damaged or come from another version."""
  try:
    value = float(value)
  except (TypeError, ValueError):
    return default
  return int(max(low, min(high, round(value)))) if math.isfinite(value) else default


def speed_label(mph: int, is_metric: bool) -> str:
  return f"{round(mph * CV.MPH_TO_KPH)} km/h" if is_metric else f"{mph} mph"


def clamp_lane_change_delay(value) -> int:
  return clamp_int(value, 0, LANE_CHANGE_DELAY_MAX, LANE_CHANGE_DELAY_DEFAULT)


# Settings of the car's own pages that belong to how the driver likes it
DRIVING_FEEL = ("DrivingLaneOffsetCm", "NAPFollowDistance", "DrivingAccelProfile", "DrivingDecelProfile")


def behind_a_warning(key: str) -> bool:
  """Counts only after its safety warning was accepted, in this car."""
  return key.startswith("MAV")
