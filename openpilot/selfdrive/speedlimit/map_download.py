#!/usr/bin/env python3
"""Gets the speed limit map for where the car is, for speedlimitd.

First the small ready-made tiles around the car (tile_download.py): a few MB, by themselves over any connection, also in a
drive. Where there are none, the whole state, while parked: OpenStreetMap's map cut into states by Geofabrik, which offers
the files to everyone for free. They are 20 MB to 1.2 GB, so a normal Wi-Fi is needed, or a tap in the settings to use a
phone's hotspot. Only the roads are kept. The one thing Geofabrik learns is which state's file is asked for."""
import hashlib
import json
import os
import shutil
import socket
import time
import zlib
from collections.abc import Callable
from urllib.parse import urlsplit

import requests

import openpilot.cereal.messaging as messaging
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.speedlimit import PARAM_ASSIST, PARAM_POSITION, PARAM_REQUEST, PARAM_SIGNS, PARAM_STATUS, maps_folder, tiles_folder
from openpilot.selfdrive.speedlimit.osm_pbf import BadExtract, Extract
from openpilot.selfdrive.speedlimit.road_map import inside, installed, save
from openpilot.selfdrive.speedlimit.tile_download import Damaged, NotThere, PhoneLimit, TileDownload

HOST = 'download.geofabrik.de'
INDEX_URL = f'https://{HOST}/index-v1.json'
HEADERS = {'User-Agent': 'openpilot-speed-limit-map'}
TIMEOUT = 30
DAY = 24 * 3600
INDEX_AGE = 180 * DAY
MAP_AGE = 60 * DAY       # then a newer one is fetched, over normal Wi-Fi only
FREE_SPACE = 1 << 30     # left over on the device
MAX_SIZE = 4 << 30
RETRY_S = (60, 300, 1800, 3 * 3600)
RETRY_BAD_FILE_S = 12 * 3600
RETRY_TILES_S = (30, 60, 120, 300)  # in a drive the connection comes back at any time
RETRY_DAMAGED_S = 1800   # it would come the same way again, and cost the phone's data
TILE_TRIES = 4           # then a whole state is the way to get a map at all
IPHONE_HOTSPOT = '172.20.10.'  # every iPhone's hotspot, which looks like normal Wi-Fi otherwise

# Whatever a file with wrong bytes in it can lead to
CANT_READ = (BadExtract, zlib.error, ValueError, IndexError, KeyError, OverflowError, MemoryError)

NetworkType = log.DeviceState.NetworkType


class Problem(Exception):
  """Something to say in the settings."""


class BadFile(Problem):
  """The whole file came and is no use: getting it again at once would only load the server."""


class Later(Problem):
  """The small tiles didn't come this time."""
  def __init__(self, why: str, wait: float):
    super().__init__(why)
    self.wait = wait


class DriveStarted(Exception):
  """A whole state is only fetched and unpacked while parked. It goes on where it was."""


def on_phone_hotspot() -> bool:
  with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    try:
      s.connect(('192.0.2.1', 9))  # sends nothing, only picks the address that would be used
      return s.getsockname()[0].startswith(IPHONE_HOTSPOT)
    except OSError:
      return False


def ask(url: str, headers: dict | None = None, stream: bool = False, method: str = 'GET') -> requests.Response:
  parts = urlsplit(url)
  if parts.scheme != 'https' or parts.hostname != HOST:
    raise Problem("The map index has an unknown address")
  return requests.request(method, url, headers=HEADERS | (headers or {}), stream=stream, timeout=TIMEOUT, allow_redirects=True)


def last_position(params: Params) -> tuple[float, float] | None:
  """(longitude, latitude) of the car."""
  position = params.get(PARAM_POSITION)
  if position is not None:
    return position['longitude'], position['latitude']
  try:
    gps = messaging.log_from_bytes(params.get("LastGPSPosition") or b'').gpsLocationExternal
    return gps.longitude, gps.latitude
  except Exception:  # nothing there yet
    return None


def _area(polygons: list) -> float:
  xs, ys = zip(*((p[0], p[1]) for rings in polygons for p in rings[0]), strict=True)
  return (max(xs) - min(xs)) * (max(ys) - min(ys))


def find_region(index: dict, longitude: float, latitude: float) -> dict | None:
  """The smallest extract that the place is in."""
  best, best_area = None, float('inf')
  for feature in index['features']:
    geometry, properties = feature.get('geometry'), feature['properties']
    if geometry is None or 'pbf' not in properties.get('urls', {}):
      continue
    polygons = geometry['coordinates'] if geometry['type'] == 'MultiPolygon' else [geometry['coordinates']]
    area = _area(polygons)
    if area < best_area and inside(polygons, longitude, latitude):
      best, best_area = {'id': properties['id'], 'name': properties['name'], 'url': properties['urls']['pbf'], 'area': polygons}, area
      best['in_us'] = properties['id'].split('/')[0] == 'us' or any(c.startswith('US-') for c in properties.get('iso3166-2', []))
  return best


class MapDownload:
  def __init__(self, params: Params, folder: str):
    self.params = params
    self.folder = folder
    self.status: dict = {}
    self.tiles = TileDownload(os.path.join(folder, os.path.basename(tiles_folder())))
    self.tile_failures = 0
    self.wait_s = 5.0  # until the next look, after one that went well
    self.driving: Callable[[], bool] = lambda: False

  def say(self, state: str, **details) -> None:
    if state in ('downloading', 'packing') and self.driving():
      raise DriveStarted
    status = {'state': state} | details
    if status != self.status:
      self.status = status
      self.params.put(PARAM_STATUS, status)

  def index(self) -> dict:
    path = os.path.join(self.folder, 'index.json')
    try:
      if time.time() - os.path.getmtime(path) < INDEX_AGE:  # noqa: TID251 - compared across restarts
        with open(path) as f:
          return json.load(f)
    except (OSError, ValueError):
      pass
    response = ask(INDEX_URL)
    response.raise_for_status()
    index = response.json()
    with open(path + '.new', 'w') as f:
      json.dump(index, f)
    os.replace(path + '.new', path)
    return index

  def installed_for(self, position: tuple[float, float]) -> dict | None:
    return next((meta for meta in installed(self.folder).values() if inside(meta['area'], *position)), None)

  def region_for(self, position: tuple[float, float]) -> dict:
    region = find_region(self.index(), *position)
    if region is None:
      raise Problem("There is no map for this place")
    return region

  def download(self, region: dict) -> str:
    """The whole file, going on where an earlier try stopped."""
    path = os.path.join(self.folder, 'download.osm.pbf')
    note = path + '.json'
    try:
      with open(note) as f:
        source = json.load(f)
      if source['id'] != region['id']:
        raise ValueError
    except (OSError, ValueError, KeyError):
      source = self._fresh(region, path, note)
    have = os.path.getsize(path) if os.path.exists(path) else 0
    if have < source['size']:
      self._space(source['size'] - have + source['size'] // 2)
      go_on = {'Range': f"bytes={have}-"} | ({'If-Range': source['modified']} if source['modified'] else {})
      response = ask(source['url'], go_on if have else None, stream=True)
      if response.status_code in (404, 410, 416):  # a newer file took its place
        os.remove(note)
        raise requests.ConnectionError("map file changed")
      response.raise_for_status()
      with open(path, 'ab' if response.status_code == 206 else 'wb') as f:
        for chunk in response.iter_content(1 << 20):
          f.write(chunk)
          if f.tell() > source['size']:
            break
          self.say('downloading', name=region['name'], size=source['size'], percent=int(100 * f.tell() / source['size']))
    if os.path.getsize(path) < source['size']:
      raise requests.ConnectionError("connection broke off")  # goes on from here next time
    if os.path.getsize(path) != source['size'] or not self._md5_ok(path, source):
      self._forget(path)
      raise BadFile("The download was damaged")
    return path

  def _fresh(self, region: dict, path: str, note: str) -> dict:
    self._forget(path)
    response = ask(region['url'], method='HEAD')
    response.raise_for_status()
    size = int(response.headers.get('Content-Length', 0))
    if not 0 < size < MAX_SIZE:
      raise Problem("The map file has an unlikely size")
    # "latest" leads to a file with a date in its name: going on later has to be with the same one
    url = response.url if urlsplit(response.url).hostname == HOST else region['url']
    source = {'id': region['id'], 'url': url, 'size': size, 'modified': response.headers.get('Last-Modified')}
    with open(note, 'w') as f:
      json.dump(source, f)
    return source

  @staticmethod
  def _forget(path: str) -> None:
    for p in (path, path + '.json'):
      if os.path.exists(p):
        os.remove(p)

  def _space(self, needed: int) -> None:
    if shutil.disk_usage(self.folder).free < needed + FREE_SPACE:
      raise Problem("Not enough free space on the device")

  @staticmethod
  def _md5_ok(path: str, source: dict) -> bool:
    response = ask(source['url'] + '.md5')
    if response.status_code != 200:
      cloudlog.warning("no checksum for the speed limit map")
      return True  # each block in it has a check too
    digest = hashlib.md5(usedforsecurity=False)
    with open(path, 'rb') as f:
      while chunk := f.read(1 << 20):
        digest.update(chunk)
    return response.text.split()[0].lower() == digest.hexdigest()

  def pack(self, region: dict, path: str) -> None:
    def progress(share: float) -> None:
      self.say('packing', name=region['name'], percent=int(100 * share))
    progress(0)
    with Extract(path, progress) as extract:
      roads = extract.roads(needs_unit=region['in_us'])
    name = ''.join(c if c.isalnum() or c == '-' else '_' for c in region['id'])
    save(roads, os.path.join(self.folder, name),
         {'id': region['id'], 'name': region['name'], 'area': region['area'], 'made': int(time.time())})  # noqa: TID251

  def update(self, network: str) -> None:
    """One look at what is needed. network: 'none', 'phone' for one that may cost money, or 'wifi'."""
    asked = self.params.get_bool(PARAM_REQUEST)
    position = last_position(self.params)
    if position is None:
      self.say('noPosition')
      return
    if self.update_tiles(network, position, asked):
      return
    if self.driving() and network != 'none':
      if self.installed_for(position) is None:
        self.say('parked')
      return
    have = self.installed_for(position)
    old = have is not None and time.time() - have['made'] > MAP_AGE  # noqa: TID251 - compared across restarts
    if have is not None and not asked and not (old and network == 'wifi'):
      self.say('ready', name=have['name'], made=have['made'])
      return
    if network == 'none' or (network == 'phone' and not asked):
      self.say('waiting', phone=network == 'phone')
      return
    region = self.region_for(position)
    path = self.download(region)
    try:
      self.pack(region, path)
    except CANT_READ as e:
      cloudlog.exception("speed limit map can't be packed")
      self._forget(path)
      raise BadFile("The map file can't be read") from e
    self._forget(path)
    self.params.remove(PARAM_REQUEST)

  def update_tiles(self, network: str, position: tuple[float, float], asked: bool) -> bool:
    """The small tiles around the car. False where a whole state's map is the only way."""
    def ready() -> bool:
      if (day := self.tiles.has(position)) is None:
        return False
      self.say('ready', name="This area", made=int(time.mktime(time.strptime(day, '%Y%m%d'))) + DAY // 2)
      return True

    self.wait_s = 5.0
    if network == 'none':
      return ready()
    try:
      self.tiles.update(position, network == 'phone', asked, lambda done, size: self.say('area', done=done, size=size),
                        self.params.get_bool(PARAM_SIGNS))
    except NotThere:
      self.tile_failures = 0
      return False
    except PhoneLimit:
      if not ready():
        self.say('phoneLimit')
      return True
    except (Damaged, ValueError, requests.RequestException) as e:
      cloudlog.exception("speed limit tiles failed")
      self.tile_failures += 1
      damaged = not isinstance(e, requests.RequestException)
      self.wait_s = RETRY_DAMAGED_S if damaged else RETRY_TILES_S[min(self.tile_failures, len(RETRY_TILES_S)) - 1]
      if self.tiles.has(position) is None:
        if (state := self.installed_for(position)) is not None:
          self.say('ready', name=state['name'], made=state['made'])
          return True
        if self.tile_failures >= TILE_TRIES and network == 'wifi' and not self.driving():
          return False
      raise Later("The map came damaged" if damaged else "No connection to the map server", self.wait_s) from e
    self.tile_failures = 0
    self.params.remove(PARAM_REQUEST)
    return ready()


def network_now(sm) -> str:
  device = sm['deviceState']
  if not sm.seen['deviceState'] or device.networkType == NetworkType.none:
    return 'none'
  normal = device.networkType in (NetworkType.wifi, NetworkType.ethernet) and not device.networkMetered and not on_phone_hotspot()
  return 'wifi' if normal else 'phone'


def main():
  os.nice(19)
  params = Params()
  folder = maps_folder()
  os.makedirs(folder, exist_ok=True)
  download = MapDownload(params, folder)
  sm = messaging.SubMaster(['deviceState'])

  def driving() -> bool:
    sm.update(0)
    return not sm.seen['deviceState'] or sm['deviceState'].started
  download.driving = driving
  failures, wait_until = 0, 0.0
  while True:
    sm.update(1000)
    if params.get(PARAM_STATUS) is None:  # just started, or tapped: say it anew, and don't wait
      download.status, wait_until = {}, 0.0
    if time.monotonic() < wait_until or not any(params.get_bool(p) for p in (PARAM_ASSIST, PARAM_SIGNS, PARAM_REQUEST)):
      time.sleep(2)
      continue
    try:
      download.update(network_now(sm))
      failures = 0
      wait_until = time.monotonic() + download.wait_s
    except DriveStarted:
      wait_until = time.monotonic() + 5
    except Later as e:
      if download.tiles.has(last_position(params) or (0.0, 0.0)) is None:
        download.say('failed', why=str(e))
      wait_until = time.monotonic() + e.wait
    except (Problem, requests.RequestException, OSError, ValueError, KeyError) as e:
      cloudlog.exception("speed limit map failed")
      download.say('failed', why=str(e) if isinstance(e, Problem) else "No connection to the map server")
      wait_until = time.monotonic() + (RETRY_BAD_FILE_S if isinstance(e, BadFile) else RETRY_S[min(failures, len(RETRY_S) - 1)])
      failures += 1


if __name__ == "__main__":
  main()
