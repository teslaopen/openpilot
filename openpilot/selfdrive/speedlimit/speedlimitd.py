#!/usr/bin/env python3
"""Says what the speed limit is on the road the car is on, from the map on the device. Works without a route and without internet."""
import time

import openpilot.cereal.messaging as messaging
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.realtime import Ratekeeper
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.controls.lib.enjoyment_long import clamp_curve_strength, clamp_speed_limit_offset_mph
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.speedlimit import (HOLD_LAST, PARAM_ASSIST, PARAM_CORRECT, PARAM_CURVE_OFFSET, PARAM_CURVES, PARAM_CURVE_STRENGTH,
                                            PARAM_OFFSET, PARAM_POSITION, PARAM_SIGNS, PARAM_UNKNOWN, maps_folder, tiles_folder)
from openpilot.selfdrive.speedlimit.corrections import Corrections
from openpilot.selfdrive.speedlimit.hold import Driver, Hold
from openpilot.selfdrive.speedlimit.matcher import Match, SpeedLimit
from openpilot.selfdrive.speedlimit.osm_pbf import LIGHT, STOP
from openpilot.selfdrive.speedlimit.road_ahead import CURVE_G, curve_faster
from openpilot.selfdrive.speedlimit.road_map import RoadMap, installed
from openpilot.selfdrive.speedlimit.tile_map import TileMap

RATE = 2.0  # Hz
SAVE_POSITION_S = 60.0
MARK_S = 60.0  # the driver's number is for the road where the box was tapped, not for where it was saved


def curve_settings(params: Params) -> tuple[float | None, float]:
  """(how hard a curve may push to the side, or None to leave curves out, how many times that speed)"""
  if not params.get_bool(PARAM_CURVES):
    return None, 1.0
  curve_g = CURVE_G[clamp_curve_strength(params.get(PARAM_CURVE_STRENGTH, return_default=True))]
  percent = params.get(PARAM_CURVE_OFFSET, return_default=True)
  return curve_g, curve_faster(percent if isinstance(percent, int) else 0, curve_g)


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


def driver_now(sm) -> Driver:
  if not sm.alive['carState']:
    return Driver(stalk=None)
  CS = sm['carState']
  return Driver(v_ego=CS.vEgo, gas=CS.gasPressed, maximum=CS.preapDriverMaxSpeed, park=str(CS.gearShifter) == 'park',
                stalk=CS.preapDriverMoved)


class DriversLimits:
  """What the driver does with the LIMIT box on the screen."""

  def __init__(self, params: Params, corrections: Corrections, limit: SpeedLimit):
    self.params, self.corrections, self.limit = params, corrections, limit
    self.params.remove(PARAM_CORRECT)  # from an earlier drive: it was about another road
    self.marked: Match | None = None
    self.marked_at = 0.0

  def update(self, now: float) -> None:
    request = self.params.get(PARAM_CORRECT)
    if request is None:
      return
    self.params.remove(PARAM_CORRECT)
    try:
      self._do(request, now)
    except (KeyError, TypeError, ValueError):
      cloudlog.exception("speed limit correction not understood")

  def _do(self, request: dict, now: float) -> None:
    if request['do'] == 'mark':
      self.marked, self.marked_at = self.limit.here, now
      return
    match = self.marked if self.marked is not None and now - self.marked_at < MARK_S else self.limit.here
    self.marked = None
    if match is None or match.piece is None:
      return
    if request['do'] == 'save':
      self.corrections.add(match.piece, self.limit.maps_at(match), float(request['limit']))
    elif request['do'] == 'map':
      self.corrections.remove(match.piece)
    self.limit.corrections_changed()


def slowed(speed: float, offset: float, maximum: float, limit: SpeedLimit) -> tuple[float, dict]:
  """(what cruise goes by, for the message why it is less than the limit). speed: the limit here, or 0."""
  may, what = limit.ahead.speed(offset)
  now = speed + offset if speed > 0 else maximum
  if what is None or may >= now:
    return speed, {}
  return may - offset, {'aheadFor': 'curve' if what.curve else 'limit', 'aheadSpeed': what.speed, 'aheadDistance': max(0.0, what.at - limit.ahead.way_driven)}


def signs_ahead(limit: SpeedLimit, driver: Driver) -> dict:
  """For the message: the stop sign that the car slows for, and how far away it and the next light are."""
  signs, driven = limit.ahead.signs, limit.ahead.way_driven
  signs.driver(driven, driver.v_ego, driver.gas, 1 / RATE)
  may, sign = signs.speed(driven)
  slows = sign is not None and (driver.maximum <= 0 or may < driver.maximum)
  return {'stopSpeed': may if slows else 0.0, 'stopDistance': signs.next(driven, STOP), 'lightDistance': signs.next(driven, LIGHT)}


def main():
  pm = messaging.PubMaster(['speedLimitMap'])
  sm = messaging.SubMaster(['gpsLocation', 'gpsLocationExternal', 'carState'])
  params = Params()
  hold = Hold()
  corrections = Corrections(maps_folder())
  limit = SpeedLimit(load_maps(), TileMap(tiles_folder()), corrections.limit)
  drivers = DriversLimits(params, corrections, limit)
  position = PositionSaver(params)
  rk = Ratekeeper(RATE, print_delay_threshold=None)
  while True:
    sm.update(0)
    now = time.monotonic()
    source = latest_gps_source(sm)
    fix = sm[source] if source is not None else None
    driver = driver_now(sm)
    drivers.update(now)
    limit.update(now, fix, driver.v_ego, *curve_settings(params), signs=params.get_bool(PARAM_SIGNS))
    enabled = params.get_bool(PARAM_ASSIST) and params.get(PARAM_UNKNOWN, return_default=True) == HOLD_LAST
    offset = clamp_speed_limit_offset_mph(params.get(PARAM_OFFSET, return_default=True)) * CV.MPH_TO_MS
    status, speed = hold.update(limit.status, limit.limit, enabled, offset, driver)
    msg = messaging.new_message('speedLimitMap', valid=True)
    by, why = slowed(speed, offset, driver.maximum, limit)
    msg.speedLimitMap = {'speedLimit': by, 'status': status.name, 'roadLimit': speed, 'canCorrect': limit.here is not None,
                         'corrected': limit.here is not None and corrections.find(limit.here.piece) is not None} | why | signs_ahead(limit, driver)
    pm.send('speedLimitMap', msg)
    position.update(now, fix)
    rk.keep_time()


if __name__ == "__main__":
  main()
