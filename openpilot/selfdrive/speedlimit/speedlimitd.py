#!/usr/bin/env python3
"""Says what the speed limit is on the road the car is on, from the map on the device. Works without a route and without internet."""
import time

import openpilot.cereal.messaging as messaging
from openpilot.common.params import Params
from openpilot.common.realtime import Ratekeeper
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.speedlimit import PARAM_POSITION, maps_folder
from openpilot.selfdrive.speedlimit.matcher import SpeedLimit
from openpilot.selfdrive.speedlimit.road_map import RoadMap, installed

RATE = 2.0  # Hz
SAVE_POSITION_S = 60.0


def load_maps() -> list[RoadMap]:
  maps = []
  for folder, meta in installed(maps_folder()).items():
    try:
      maps.append(RoadMap(folder, meta))
    except (OSError, ValueError):
      cloudlog.exception("speed limit map can't be read")
  return maps


class PositionSaver:
  """The state the car is in, for the map download. Rounded to about a kilometer, only kept on the device."""

  def __init__(self, params: Params):
    self.params = params
    self.saved_at = -SAVE_POSITION_S
    self.last = None

  def update(self, now: float, fix) -> None:
    if fix is None or now - self.saved_at < SAVE_POSITION_S:
      return
    position = {'latitude': round(fix.latitude, 2), 'longitude': round(fix.longitude, 2)}
    if position != self.last:
      self.params.put(PARAM_POSITION, position)
    self.saved_at, self.last = now, position


def main():
  pm = messaging.PubMaster(['speedLimitMap'])
  sm = messaging.SubMaster(['gpsLocation', 'gpsLocationExternal'])
  limit = SpeedLimit(load_maps())
  position = PositionSaver(Params())
  rk = Ratekeeper(RATE, print_delay_threshold=None)
  while True:
    sm.update(0)
    now = time.monotonic()
    source = latest_gps_source(sm)
    fix = sm[source] if source is not None else None
    limit.update(now, fix)
    msg = messaging.new_message('speedLimitMap', valid=True)
    msg.speedLimitMap.speedLimit = limit.limit
    msg.speedLimitMap.status = limit.status.name
    pm.send('speedLimitMap', msg)
    position.update(now, fix)
    rk.keep_time()


if __name__ == "__main__":
  main()
