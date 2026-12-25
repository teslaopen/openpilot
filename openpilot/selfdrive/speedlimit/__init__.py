import os

PARAM_ASSIST = "NAPSpeedLimitAssist"
PARAM_OFFSET = "NAPSpeedLimitOffset"
PARAM_UNKNOWN = "NAPSpeedLimitUnknown"
HOLD_LAST, GO_BY_MAX = 0, 1
PARAM_POSITION = "SpeedLimitMapPosition"  # {latitude, longitude}, where the car was last
PARAM_REQUEST = "SpeedLimitMapRequest"    # tapped: get the map now, also over a phone's hotspot
PARAM_STATUS = "SpeedLimitMapStatus"      # what the settings say about the map


def maps_folder() -> str:
  from openpilot.common.hardware import PC  # not at the top: make_tiles.py runs on GitHub's computers, where openpilot isn't built
  from openpilot.common.hardware.hw import Paths
  return os.path.join(Paths.comma_home(), "speed_limits") if PC else "/data/media/0/speed_limits"


def tiles_folder() -> str:
  return os.path.join(maps_folder(), "tiles")
