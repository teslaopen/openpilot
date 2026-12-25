"""The speed that openpilot aims for where the map knows the road's limit (selfdrive/speedlimit). Only where openpilot controls the speed."""
from openpilot.common.constants import CV

MAX_AGE_S = 10.0
MIN_CAP_MS = 5 * CV.MPH_TO_MS  # a low limit with a negative offset is not a request to stop
MAX_MS = 70.0  # ~157 mph; above this the data is bogus
OFFSET_MIN, OFFSET_MAX = -10, 15  # mph


def clamp_speed_limit_offset_mph(value) -> int:
  try:
    return max(OFFSET_MIN, min(OFFSET_MAX, int(value)))
  except (TypeError, ValueError):
    return 0


def speed_limit_cap_ms(limit_ms: float, offset_mph: int, driver_max_ms: float, valid: bool, age_s: float) -> float:
  """The driver's own maximum, or the road's limit plus the offset where that is lower. An old or impossible limit has no effect."""
  if not valid or not 0 <= age_s <= MAX_AGE_S or not 0 < limit_ms <= MAX_MS or driver_max_ms <= 0:
    return driver_max_ms
  return min(driver_max_ms, max(MIN_CAP_MS, limit_ms + clamp_speed_limit_offset_mph(offset_mph) * CV.MPH_TO_MS))
