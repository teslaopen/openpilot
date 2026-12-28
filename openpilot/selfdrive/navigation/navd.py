#!/usr/bin/env python3
import os
import time
from concurrent.futures import Future
from threading import Thread

import numpy as np
import requests

import openpilot.cereal.messaging as messaging
from openpilot.common.api import API_HOST, Api
from openpilot.common.params import Params
from openpilot.common.realtime import Ratekeeper
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.navigation.lanes import LaneAdvisor
from openpilot.selfdrive.navigation.osm import get_route_steps
from openpilot.selfdrive.navigation.phone_route import PARAM_ROUTE, PARAM_ROUTE_ID, unpack_steps
from openpilot.selfdrive.navigation.route import along_path, heading_along, local_meters

REROUTE_DISTANCE = 25
MANEUVER_TRANSITION_THRESHOLD = 10
NEARER_STEP_MARGIN = 5  # meters
REROUTE_COUNTER_MIN = 3
ROUTE_RESEND_PERIOD = 10  # updates (seconds); a restarted mapsd gets the route within this
RECOMPUTE_HOLD = 10  # updates (seconds) between route requests
MAX_FAILURE_DOUBLINGS = 3  # each request in a row that the server refused doubles the hold, up to 80 seconds
OFFLINE_HOLD = 5  # updates (seconds); without internet the server never sees the question, so asking again soon costs nobody anything
MIN_BEARING_SPEED = 2  # m/s; the GPS bearing is noise in a parked car
RESUME_SECONDS = 4 * 3600  # a saved destination outlives a stop or a restart this long
RESAVE_SECONDS = 600
ARRIVAL_DISTANCE = 200  # meters; the next drive doesn't start with a route back here
THERE_DISTANCE = 60  # meters from the destination, or from the end of the route: some places are far from any road
THERE_SPEED = 2  # m/s
LEAVING_DISTANCE = 100  # meters from the destination after being there
PARKING_DISTANCE = 150  # meters; slowly looking for a place to park there is not off the route
PARKING_SPEED = 7  # m/s
WRONG_WAY = 120  # degrees between the car and the road it should follow
WRONG_WAY_SPEED = 3  # m/s
WRONG_WAY_CLEAR = 40  # meters around a maneuver where the car may point anywhere
REJOIN_DISTANCE = 15  # meters from a later part of the route, going its way
REJOIN_HEADING = 45  # degrees
PHONE_FIRST = 8  # updates (seconds) that a phone which plans the route has to send one, before the comma asks for its own
NO_GPS = 5  # updates (seconds) without a position, then the distance to an exit is a guess
OFF_ROUTE = 'off route'  # the maneuver type of an instruction that isn't valid, because the car isn't on the route any more


def set_banner(instruction, banners, distance_to_maneuver):
  """Fill the banner fields from the banner to show now: the last one still ahead of the ego, else the first."""
  if not banners:
    return
  banner = next((b for b in reversed(banners) if distance_to_maneuver < b['distanceAlongGeometry']), banners[0])
  instruction.showFull = distance_to_maneuver < banner['distanceAlongGeometry']
  primary = banner['primary']
  instruction.maneuverPrimaryText = primary.get('text') or ''
  instruction.maneuverType = primary.get('type') or ''
  instruction.maneuverModifier = primary.get('modifier') or ''
  if banner.get('secondary') is not None:
    instruction.maneuverSecondaryText = banner['secondary']['text']


def set_lanes(instruction, call):
  """Fill in the exit or split that needs a lane soon, with its lanes where the map names them."""
  told = instruction.laneCall
  told.stage, told.kind, told.side = call.stage, call.choice.kind, call.choice.side or 'none'
  told.distance, told.outerLane, told.lanesToCross = float(call.distance), call.choice.outer, call.choice.cross
  told.earlierExits, told.thenSide, told.number = min(call.earlier_exits, 255), call.then_side or 'none', call.number
  instruction.lanes = [{'directions': list(lane.directions), 'active': lane.good, 'activeDirection': lane.used} for lane in call.choice.lanes]


class RouteEngine:
  def __init__(self, sm, pm, params=None):
    self.sm = sm
    self.pm = pm
    self.params = params if params is not None else Params()

    self.last_position = None  # (longitude, latitude)
    self.last_bearing = None
    self.last_speed = 0.0

    self.nav_destination = None
    self.step_idx = None
    self.route = None
    self.route_geometry = None  # an (n, 2) array of (longitude, latitude) per step

    self.recompute_hold = 0
    self.reroute_counter = 0
    self.requested_destination = None
    self.failures = 0  # route requests refused in a row
    self.off_route = False
    self.lane_advisor = LaneAdvisor()
    self.updates_without_gps = 0
    self.been_there = False
    self.phone_route_id = None
    self.phone_waits = 0  # updates left for the phone to send its route

    self.start = in_background  # an answer can take 10 seconds, and the old route goes on meanwhile
    self.pending: tuple[tuple[float, float], Future] | None = None

    self.mapbox_token = os.environ.get("MAPBOX_TOKEN")
    # comma's route service is part of prime; without it, routes come from OpenStreetMap data
    self.use_osm = self.mapbox_token is None and (self.params.get("PrimeType") or 0) <= 0
    self.api = Api(self.params.get("DongleId")) if self.mapbox_token is None and not self.use_osm else None
    self.mapbox_host = "https://api.mapbox.com" if self.mapbox_token is not None else API_HOST.rstrip('/') + '/v1/nav'

    self.resume_destination()

  def resume_destination(self):
    """Go on to the destination the phone sent if it was cleared since: the car was switched off on the way, or the device started up."""
    saved = self.params.get("NavDestinationSaved")
    if saved is None or self.params.get("NavDestination") is not None:
      return
    if time.time() - saved['time'] < RESUME_SECONDS:  # noqa: TID251 - compared across restarts
      self.params.put("NavDestination", {'latitude': saved['latitude'], 'longitude': saved['longitude']}, block=True)
    else:
      self.params.remove("NavDestinationSaved")

  def update_saved_destination(self, destination):
    """Keep the saved destination fresh on a long drive, and drop it on arrival or when another destination replaced it."""
    saved = self.params.get("NavDestinationSaved")
    if saved is None:
      return
    same = (saved['longitude'], saved['latitude']) == destination
    if not same or np.linalg.norm(local_meters(self.last_position, destination)) < ARRIVAL_DISTANCE:
      self.params.remove("NavDestinationSaved")
    elif time.time() - saved['time'] > RESAVE_SECONDS:  # noqa: TID251 - compared across restarts
      self.params.put("NavDestinationSaved", saved | {'time': time.time()}, block=True)  # noqa: TID251

  def update(self):
    self.sm.update(0)

    source = latest_gps_source(self.sm)
    if source is not None:
      gps = self.sm[source]
      self.last_position, self.last_bearing = (gps.longitude, gps.latitude), gps.bearingDeg
      self.last_speed = gps.speed
    self.updates_without_gps = 0 if source is not None else self.updates_without_gps + 1
    route = self.route
    try:
      self.recompute_route(gps_ok=source is not None)
      self.send_instruction()
    except Exception:
      cloudlog.exception("navd.failed_to_compute")
    # mapsd dedupes repeats, so a periodic resend is how a restarted mapsd gets the route
    if self.route is not route or self.sm.frame % ROUTE_RESEND_PERIOD == 0:
      self.send_route()

  def recompute_route(self, gps_ok: bool):
    if self.last_position is None:
      return

    destination = self.params.get("NavDestination")
    if destination is None:
      self.clear_route()
      self.requested_destination = None
      self.recompute_hold = 0
      return
    new_destination = (destination['longitude'], destination['latitude'])
    if gps_ok:
      self.update_saved_destination(new_destination)
    if new_destination != self.requested_destination:  # a new destination doesn't wait for the last one's hold
      self.requested_destination = new_destination
      self.recompute_hold = 0
      self.failures = 0
      self.been_there = False
      self.phone_waits = PHONE_FIRST if destination.get('phone') else 0
      if self.nav_destination is not None and new_destination != self.nav_destination:
        self.clear_route()
    self.take_phone_route(new_destination)
    self.take_answer()

    # Don't recompute when GPS drifts in tunnels
    if not gps_ok and self.step_idx is not None:
      return
    self.advance_after_turn()
    self.rejoin()

    self.recompute_hold -= 1
    if not self.should_recompute():
      return
    if self.phone_waits > 0:
      self.phone_waits -= 1
      return
    if self.recompute_hold <= 0 and self.pending is None:
      self.recompute_hold = RECOMPUTE_HOLD * 2**min(self.failures, MAX_FAILURE_DOUBLINGS)
      self.calculate_route(new_destination)

  def advance_after_turn(self):
    """Go to the next step once the car is off this one and nearer to the next.

    Right after a turn off a long straight road, the distance along that road barely grows, so waiting for it to pass the
    maneuver takes until the car counts as off route."""
    if self.step_idx is None or self.step_idx + 1 >= len(self.route):
      return
    off_this, off_next = (along_path(self.route_geometry[i], self.last_position)[1] for i in (self.step_idx, self.step_idx + 1))
    if off_this > MANEUVER_TRANSITION_THRESHOLD and off_next < off_this - NEARER_STEP_MARGIN:
      self.step_idx += 1
      self.reroute_counter = 0
      self.recompute_hold = 0

  def rejoin(self):
    """Go on with a later part of the route when the car is on it again: after a detour, a shortcut, or turning around."""
    if self.step_idx is None or self.last_speed < WRONG_WAY_SPEED:
      return
    if along_path(self.route_geometry[self.step_idx], self.last_position)[1] <= REROUTE_DISTANCE:
      return
    for i in (*range(self.step_idx + 1, len(self.route)), *range(self.step_idx - 1, -1, -1)):
      path = self.route_geometry[i]
      if len(path) > 1 and along_path(path, self.last_position)[1] < REJOIN_DISTANCE and self.heading_error(path) < REJOIN_HEADING:
        self.step_idx = i
        self.reroute_counter = 0
        self.off_route = False
        return

  def heading_error(self, path) -> float:
    """Degrees between where the car goes and where the path goes there. 0 when the car is too slow to tell."""
    if self.last_bearing is None or self.last_speed < WRONG_WAY_SPEED:
      return 0.0
    heading = heading_along(path, self.last_position)
    return 0.0 if heading is None else abs((self.last_bearing - heading + 180) % 360 - 180)

  def wrong_way(self) -> bool:
    """Whether the car follows the road of this step backwards. Around a maneuver it may point anywhere."""
    path, length = self.route_geometry[self.step_idx], self.route[self.step_idx]['distance']
    along, _ = along_path(path, self.last_position)
    return WRONG_WAY_CLEAR < along < length - WRONG_WAY_CLEAR and self.heading_error(path) > WRONG_WAY

  def take_phone_route(self, destination):
    """The phone that plans the route sends one when it starts, and again after each missed turn."""
    route_id = self.params.get(PARAM_ROUTE_ID)
    if route_id is None or route_id == self.phone_route_id:
      return
    route = self.params.get(PARAM_ROUTE)
    if route is None or (route['longitude'], route['latitude']) != destination:
      return
    self.phone_route_id = route_id
    self.pending = None
    self.set_route(unpack_steps(route['steps']), destination)
    self.rejoin()
    self.phone_waits = PHONE_FIRST

  def set_route(self, steps, destination):
    self.nav_destination = destination
    self.route = steps
    self.route_geometry = [np.array(step['geometry']['coordinates'], dtype=np.float64).reshape((-1, 2)) for step in steps]
    try:
      self.lane_advisor.set_route(steps, self.route_geometry)
    except Exception:  # the directions go on without lanes
      cloudlog.exception("navd.no_lanes")
      self.lane_advisor.clear()
    self.step_idx = 0
    self.reroute_counter = 0
    self.off_route = False
    self.failures = 0
    self.recompute_hold = RECOMPUTE_HOLD

  def calculate_route(self, destination):
    assert self.last_position is not None
    cloudlog.warning(f"Calculating route {self.last_position} -> {destination}")
    lang = self.params.get('LanguageSetting')
    if lang is not None:
      lang = lang.replace('main_', '')
    self.pending = (destination, self.start(self.request_osm if self.use_osm else self.request_mapbox, destination, lang))
    self.take_answer()

  def take_answer(self):
    """The route that was asked for, once it's here. Without one the old route stays: the car may still come back to it."""
    if self.pending is None or not self.pending[1].done():
      return
    (destination, answer), self.pending = self.pending, None
    if destination != self.requested_destination and self.requested_destination is not None:
      return
    try:
      steps = answer.result()
    except requests.exceptions.ConnectionError:
      cloudlog.exception("no connection for a route")
      self.recompute_hold = min(self.recompute_hold, OFFLINE_HOLD)
      return
    except requests.exceptions.ReadTimeout:
      cloudlog.exception("no answer for a route")
      return
    except Exception:
      cloudlog.exception("failed to get route")
      self.failures += 1
      return
    if len(steps):
      self.set_route(steps, destination)
    else:
      cloudlog.warning("Got empty route response")
      self.failures += 1

  def request_osm(self, destination, lang):
    bearing = self.last_bearing if self.last_speed > MIN_BEARING_SPEED else None
    return get_route_steps(self.last_position, destination, bearing, lang)

  def request_mapbox(self, destination, lang):
    token = self.mapbox_token
    if self.api is not None:
      token = self.api.get_token()

    params = {
      'access_token': token,
      'geometries': 'geojson',
      'overview': 'full',
      'steps': 'true',
      'banner_instructions': 'true',
      'alternatives': 'false',
      'language': lang,
    }
    if self.last_bearing is not None:
      params['bearings'] = f"{(self.last_bearing + 360) % 360:.0f},90;"

    coords_str = ';'.join(f'{lon},{lat}' for lon, lat in (self.last_position, destination))
    url = self.mapbox_host + '/directions/v5/mapbox/driving-traffic/' + coords_str
    resp = requests.get(url, params=params, timeout=10)
    if resp.status_code != 200:
      cloudlog.event("API request failed", status_code=resp.status_code, text=resp.text, error=True)
    resp.raise_for_status()

    routes = resp.json()['routes']
    return routes[0]['legs'][0]['steps'] if len(routes) else []

  def send_instruction(self):
    msg = messaging.new_message('navInstruction', valid=True)

    if self.step_idx is None or self.off_route:
      msg.valid = False
      if self.off_route:
        msg.navInstruction.maneuverType = OFF_ROUTE  # what the old route says next would be wrong here
      self.pm.send('navInstruction', msg)
      if self.off_route:
        self.end_after_leaving()
      return

    assert self.route is not None and self.route_geometry is not None and self.last_position is not None
    step = self.route[self.step_idx]
    along_geometry, from_route = along_path(self.route_geometry[self.step_idx], self.last_position)
    distance_to_maneuver_along_geometry = step['distance'] - along_geometry

    # Banner instructions are for the following maneuver step, don't use empty last step
    banner_step = step
    if not len(banner_step['bannerInstructions']) and self.step_idx == len(self.route) - 1:
      banner_step = self.route[max(self.step_idx - 1, 0)]

    # Current instruction
    msg.navInstruction.maneuverDistance = distance_to_maneuver_along_geometry
    set_banner(msg.navInstruction, banner_step['bannerInstructions'], distance_to_maneuver_along_geometry)

    # Total remaining distance and time: the rest of this step, then every step after it
    remaining = 1.0 - along_geometry / max(step['distance'], 1)
    future = self.route[self.step_idx + 1:]
    msg.navInstruction.distanceRemaining = step['distance'] * remaining + sum(s['distance'] for s in future)
    msg.navInstruction.timeRemaining = step['duration'] * remaining + sum(s['duration'] for s in future)

    if self.updates_without_gps < NO_GPS and from_route <= REROUTE_DISTANCE and not self.wrong_way():
      try:
        call = self.lane_advisor.update(self.step_idx, along_geometry, self.last_speed)
      except Exception:
        cloudlog.exception("navd.no_lanes")
        self.lane_advisor.clear()
        call = None
      if call is not None:
        set_lanes(msg.navInstruction, call)

    self.pm.send('navInstruction', msg)

    # Transition to next route segment
    if distance_to_maneuver_along_geometry < -MANEUVER_TRANSITION_THRESHOLD:
      if self.step_idx + 1 < len(self.route):
        self.step_idx += 1
        self.recompute_hold = 0
    self.end_after_leaving()

  def end_after_leaving(self):
    """The directions end when the car drives away after it was there. Passing the destination without stopping is a missed turn."""
    if self.route is None:
      return
    from_place = np.linalg.norm(local_meters(self.last_position, self.nav_destination))
    from_end = np.linalg.norm(local_meters(self.last_position, self.route_geometry[-1][-1]))
    # A red light on the way can be close to the place too, so the route has to be nearly done
    left = sum(step['distance'] for step in self.route[self.step_idx:]) - along_path(self.route_geometry[self.step_idx], self.last_position)[0]
    if min(from_place, from_end) < THERE_DISTANCE and self.last_speed < THERE_SPEED and (self.off_route or left < PARKING_DISTANCE):
      self.been_there = True
    elif self.been_there and min(from_place, from_end) > LEAVING_DISTANCE:
      cloudlog.warning("Destination reached")
      self.params.remove("NavDestination")
      self.params.remove("NavDestinationSaved")
      self.clear_route()

  def send_route(self):
    coords = np.concatenate(self.route_geometry) if self.route_geometry is not None else np.empty((0, 2))
    msg = messaging.new_message('navRoute', valid=True)
    msg.navRoute.coordinates = [{'longitude': lon, 'latitude': lat} for lon, lat in coords.tolist()]
    self.pm.send('navRoute', msg)

  def clear_route(self):
    self.route = None
    self.route_geometry = None
    self.lane_advisor.clear()
    self.step_idx = None
    self.nav_destination = None
    self.pending = None
    self.off_route = False
    self.reroute_counter = 0

  def should_recompute(self):
    if self.step_idx is None:
      return True

    assert self.route is not None and self.route_geometry is not None and self.last_position is not None
    if self.been_there or (self.last_speed < PARKING_SPEED and
                           np.linalg.norm(local_meters(self.last_position, self.nav_destination)) < PARKING_DISTANCE):
      self.reroute_counter = 0
    elif along_path(self.route_geometry[self.step_idx], self.last_position)[1] > REROUTE_DISTANCE or self.wrong_way():
      self.reroute_counter += 1
    else:
      self.reroute_counter = 0
    self.off_route = self.reroute_counter > REROUTE_COUNTER_MIN
    return self.off_route


def in_background(function, *args) -> Future:
  """Run a function on a thread that doesn't keep navd from stopping."""
  answer: Future = Future()

  def run():
    try:
      answer.set_result(function(*args))
    except Exception as e:
      answer.set_exception(e)
  Thread(target=run, daemon=True).start()
  return answer


def main():
  pm = messaging.PubMaster(['navInstruction', 'navRoute'])
  sm = messaging.SubMaster(['gpsLocation', 'gpsLocationExternal'])

  rk = Ratekeeper(1.0)
  route_engine = RouteEngine(sm, pm)
  while True:
    route_engine.update()
    rk.keep_time()


if __name__ == "__main__":
  main()
