import os

from openpilot.common.hardware import PC
from openpilot.common.hardware.hw import Paths

PARAM_ASSIST = "NAPSpeedLimitAssist"
PARAM_OFFSET = "NAPSpeedLimitOffset"
PARAM_UNKNOWN = "NAPSpeedLimitUnknown"
HOLD_LAST, GO_BY_MAX = 0, 1
PARAM_POSITION = "SpeedLimitMapPosition"  # {latitude, longitude}, where the car was last
PARAM_REQUEST = "SpeedLimitMapRequest"    # tapped: get the map now, also over a phone's hotspot
PARAM_STATUS = "SpeedLimitMapStatus"      # what the settings say about the map


def maps_folder() -> str:
  return os.path.join(Paths.comma_home(), "speed_limits") if PC else "/data/media/0/speed_limits"
