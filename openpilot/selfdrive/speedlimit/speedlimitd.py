#!/usr/bin/env python3
"""Says what the speed limit is on the road the car is on, from the map on the device. Works without a route and without internet."""
import time

import openpilot.cereal.messaging as messaging
from opendbc.car.structs import car
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.realtime import Ratekeeper
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.controls.lib.speed_limit import clamp_speed_limit_offset_mph
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.speedlimit import HOLD_LAST, PARAM_ASSIST, PARAM_OFFSET, PARAM_POSITION, PARAM_UNKNOWN, maps_folder, tiles_folder
from openpilot.selfdrive.speedlimit.hold import Driver, Hold
from openpilot.selfdrive.speedlimit.matcher import SpeedLimit
from openpilot.selfdrive.speedlimit.road_map import RoadMap, installed
from openpilot.selfdrive.speedlimit.tile_map import TileMap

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
  """Where the car is, for the map download. Rounded to about a kilometer, only kept on the device."""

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


class StalkTaps:
  """The driver's taps of the cruise stalk, added up, in m/s. Only they move the car's set speed while cruise is on."""

  def __init__(self):
    self.total = 0.0
    self.last: float | None = None

  def update(self, set_speed: float | None) -> float:
    """set_speed: None while cruise is off. The speed that it comes on with is no tap."""
    if set_speed is not None and self.last is not None:
      self.total += set_speed - self.last
    self.last = set_speed
    return self.total


def driver_now(sm, taps: StalkTaps) -> Driver:
  if not sm.alive['carState']:
    taps.update(None)
    return Driver(stalk=None)
  CS = sm['carState']
  maximum = CS.cruiseState.speed if CS.cruiseState.enabled else 0.0
  return Driver(v_ego=CS.vEgo, gas=CS.gasPressed, maximum=maximum, park=str(CS.gearShifter) == 'park', stalk=taps.update(maximum or None))


def main():
  pm = messaging.PubMaster(['speedLimitMap'])
  sm = messaging.SubMaster(['gpsLocation', 'gpsLocationExternal', 'carState'])
  params = Params()
  CP = messaging.log_from_bytes(params.get("CarParams", block=True), car.CarParams)
  hold, taps = Hold(), StalkTaps()
  limit = SpeedLimit(load_maps(), TileMap(tiles_folder()))
  position = PositionSaver(params)
  rk = Ratekeeper(RATE, print_delay_threshold=None)
  while True:
    sm.update(0)
    now = time.monotonic()
    source = latest_gps_source(sm)
    fix = sm[source] if source is not None else None
    limit.update(now, fix)
    # with the truck's own cruise nothing follows the limit, so there is nothing to hold: the screen shows what the map says
    enabled = CP.openpilotLongitudinalControl and params.get_bool(PARAM_ASSIST) and params.get(PARAM_UNKNOWN, return_default=True) == HOLD_LAST
    offset = clamp_speed_limit_offset_mph(params.get(PARAM_OFFSET, return_default=True)) * CV.MPH_TO_MS
    status, speed = hold.update(limit.status, limit.limit, enabled, offset, driver_now(sm, taps))
    msg = messaging.new_message('speedLimitMap', valid=True)
    msg.speedLimitMap.speedLimit = speed
    msg.speedLimitMap.status = status.name
    pm.send('speedLimitMap', msg)
    position.update(now, fix)
    rk.keep_time()


if __name__ == "__main__":
  main()
