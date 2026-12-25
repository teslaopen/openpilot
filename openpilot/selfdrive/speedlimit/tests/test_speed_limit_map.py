"""From a map extract to the limit of the road the car is on. The roads and drives are made up."""
import functools
import http.server
import json
import os
import re
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlsplit, urlunsplit
import numpy as np
import requests
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.speedlimit import PARAM_ASSIST, PARAM_POSITION, PARAM_REQUEST, PARAM_STATUS, map_download
from openpilot.selfdrive.speedlimit.map_download import MapDownload, Problem, find_region
from openpilot.selfdrive.speedlimit.matcher import KEEP_S, NEW_ROAD_S, RAMP_S, SpeedLimit, Status
from openpilot.selfdrive.speedlimit.osm_pbf import MPH_TO_MS, BadExtract, Extract, parse_maxspeed
from openpilot.selfdrive.speedlimit.road_map import RoadMap, inside, installed, read_meta, save
from openpilot.selfdrive.speedlimit.tests import helpers
from openpilot.selfdrive.speedlimit.tests.helpers import near, raises
from openpilot.selfdrive.speedlimit.tests.make_extract import extract
from openpilot.selfdrive.speedlimit.tile_download import NotThere, TileDownload
tmp_path = helpers.tmp_path  # the tests ask for it by name
LON, LAT = -30.0, 40.0  # in the ocean
M_LAT = 1 / 111194.9
M_LON = M_LAT / np.cos(np.radians(LAT))
AREA = [[[[LON - 1, LAT - 1], [LON + 1, LAT - 1], [LON + 1, LAT + 1], [LON - 1, LAT + 1], [LON - 1, LAT - 1]]]]
def at(east, north):
  return round(LON + east * M_LON, 7), round(LAT + north * M_LAT, 7)
def road(points, highway="secondary", mph=None, **tags):
  return {"highway": highway} | ({"maxspeed": f"{mph} mph"} if mph else {}) | {k.replace("__", ":"): v for k, v in tags.items()}, [at(*p) for p in points]
def make_map(tmp_path, roads, name="test", area=AREA):
  path = tmp_path / "x.osm.pbf"
  path.write_bytes(extract(roads))
  with Extract(str(path)) as e:
    save(e.roads(needs_unit=True), str(tmp_path / name), {"id": name, "name": name, "area": area, "made": 0})
  return RoadMap(str(tmp_path / name), read_meta(str(tmp_path / name)))
class Drive:
  """One GPS fix every half second along a path, on a made-up clock."""
  def __init__(self, maps):
    self.limit, self.now = SpeedLimit(maps), 100.0

  def fix(self, east, north, bearing, speed=20.0, accuracy=2.0):
    lon, lat = at(east, north)
    fix = SimpleNamespace(longitude=lon, latitude=lat, bearingDeg=bearing, speed=speed, horizontalAccuracy=accuracy, verticalAccuracy=0.0)
    self.limit.update(self.now, fix)
    self.now += 0.5
    return self.mph

  def lost(self, seconds):
    for _ in range(round(seconds * 2)):
      self.limit.update(self.now, None)
      self.now += 0.5
    return self.mph

  def along(self, start, end, speed=20.0, side=0.0, noise=0.0, seed=0, **kw):
    """The limits seen on the way, driving from start to end, `side` meters to the right of the line."""
    (x0, y0), (x1, y1) = start, end
    length, bearing = np.hypot(x1 - x0, y1 - y0), np.degrees(np.arctan2(x1 - x0, y1 - y0))
    right = np.array([np.cos(np.radians(bearing)), -np.sin(np.radians(bearing))])
    rng = np.random.default_rng(seed)
    out = []
    for d in np.arange(0, length, speed / 2):
      p = np.array(start) + np.array([x1 - x0, y1 - y0]) * d / length + right * side + rng.normal(size=2) * noise
      out.append(self.fix(*p, bearing + rng.normal() * noise, speed=speed, **kw))
    return out

  @property
  def mph(self):
    return round(self.limit.limit / MPH_TO_MS) or None
def region(region_id, name, half, url, iso=None):
  ring = [[LON - half, LAT - half], [LON + half, LAT - half], [LON + half, LAT + half], [LON - half, LAT + half], [LON - half, LAT - half]]
  return {"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": [[ring]]},
          "properties": {"id": region_id, "name": name, "urls": {"pbf": url}} | ({"iso3166-2": iso} if iso else {})}
class Server(http.server.SimpleHTTPRequestHandler):
  """As much of the map server as is needed: a "latest" that leads to a dated file, parts of files, and a connection that breaks."""
  break_after: int | None = None
  requests: list = []

  def log_message(self, *_):
    pass

  def do_HEAD(self):
    self.answer(False)

  def do_GET(self):
    self.answer(True)

  def answer(self, body):
    self.requests.append((self.command, self.path, self.headers.get("Range")))
    assert self.headers["User-Agent"] == "openpilot-speed-limit-map"
    if "latest" in self.path:
      self.send_response(302)
      self.send_header("Location", self.path.replace("latest", "261224"))
      self.end_headers()
      return
    path = self.directory + self.path
    if not os.path.isfile(path):
      self.send_error(404)
      return
    with open(path, "rb") as f:
      content = f.read()
    start = int(re.match(r"bytes=(\d+)-", self.headers["Range"])[1]) if "Range" in self.headers else 0
    self.send_response(206 if start else 200)
    self.send_header("Content-Length", str(len(content) - start))
    self.send_header("Last-Modified", "Thu, 24 Dec 2026 21:00:00 GMT")
    self.end_headers()
    if body:
      cut, Server.break_after = Server.break_after, None
      self.wfile.write(content[start:] if cut is None else content[start:start + cut])
def server(tmp_path, monkeypatch):
  www = tmp_path / "www"
  www.mkdir()
  Server.requests, Server.break_after = [], None
  httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Server, directory=str(www)))
  threading.Thread(target=httpd.serve_forever, daemon=True).start()
  real = requests.request

  def to_server(method, url, **kw):
    parts = urlsplit(url)
    assert parts.scheme == "https" and parts.hostname == map_download.HOST
    response = real(method, urlunsplit(("http", f"127.0.0.1:{httpd.server_port}", parts.path, "", "")), **kw)
    response.url = urlunsplit(("https", map_download.HOST, urlsplit(response.url).path, "", ""))
    return response
  monkeypatch.setattr(map_download.requests, "request", to_server)

  def none(*_, **__):
    raise NotThere
  monkeypatch.setattr(TileDownload, "update", none)  # test_tiles.py has those
  yield www
  httpd.shutdown()
def params():
  p = Params()
  keys = (PARAM_ASSIST, PARAM_POSITION, PARAM_REQUEST, PARAM_STATUS, "LastGPSPosition")
  for k in keys:
    p.remove(k)
  p.put(PARAM_POSITION, {"longitude": LON, "latitude": LAT}, block=True)
  yield p
  for k in keys:
    p.remove(k)
def put_on_server(www, roads):
  import hashlib
  host = f"https://{map_download.HOST}"
  index = {"features": [region("big", "Country", 5, f"{host}/big-latest.osm.pbf"),
                        region("us/small", "Small State", 1, f"{host}/small-latest.osm.pbf", ["US-XX"]),
                        {"geometry": None, "properties": {"id": "x", "name": "x"}}]}
  (www / "index-v1.json").write_text(json.dumps(index))
  content = extract(roads)
  (www / "small-261224.osm.pbf").write_bytes(content)
  (www / "small-261224.osm.pbf.md5").write_text(hashlib.md5(content).hexdigest() + "  small-261224.osm.pbf\n")
  return content
ROADS = [road([(0, 0), (0, 1000)], mph=45), *[road([(k, 0), (k, 900)], name=str(k)) for k in range(2000, 2300)]]


class TestSpeedLimitMap(OpenpilotTestCase):
  def test_maxspeed_tags(self):
    for tag, mph in {b"35 mph": 35, b"35mph": 35, b"55.0 mph": 55, b"none": 0, b"signals": 0, b"": 0, b"45 mph;55 mph": 0, b"RO:urban": 0, b"200 mph": 0,
                     b"0 mph": 0, b"-30 mph": 0, b"55": 0}.items():
      assert round(parse_maxspeed(tag, True) / MPH_TO_MS) == mph, tag
    assert near(parse_maxspeed(b"50", False), 50 / 3.6)  # km/h outside the US
    assert near(parse_maxspeed(b"50 km/h", True), 50 / 3.6)
    assert parse_maxspeed(None, False) == 0

  def test_reads_only_roads_and_their_tags(self, tmp_path):
    roads = [road([(0, 0), (0, 100), (50, 200)], mph=45, name="A"), ({"building": "yes"}, [at(5, 5), at(6, 6), at(5, 5)]),
             road([(0, 0), (100, 0)], "footway"), road([(0, 100), (100, 100)], maxspeed__forward="30 mph", maxspeed__backward="40 mph", oneway="-1"),
             road([(0, 0), (9, 9)], "motorway"), road([(0, 0), (9, 9)], "pedestrian", area="yes"), *[road([(k, 0), (k, 9)]) for k in range(200)]]
    path = tmp_path / "x.osm.pbf"
    path.write_bytes(extract(roads))
    with Extract(str(path)) as e:
      r = e.roads(needs_unit=True)
    assert len(r.kind) == 203
    assert (r.forward[:3] / MPH_TO_MS).round().tolist() == [45, 30, 0] and (r.backward[:3] / MPH_TO_MS).round().tolist() == [45, 40, 0]
    assert r.oneway[:3].tolist() == [0, -1, 1] and r.road[0] != 0 and r.road[1] == 0
    assert [(lon / 1e7, lat / 1e7) for lon, lat in zip(r.longitude[:3], r.latitude[:3], strict=True)] == [at(0, 0), at(0, 100), at(50, 200)]

  def test_damaged_extracts_are_refused(self, tmp_path):
    whole = extract([road([(0, k), (100, k)], mph=30, name=str(k)) for k in range(300)])
    path = tmp_path / "x.osm.pbf"
    rng = np.random.default_rng(0)
    bad = [whole[:-20], whole[:5], b"", b"<html>not found</html>" * 50, extract([road([(0, 0), (9, 9)])], features=())]
    for _ in range(60):  # single wrong bytes
      broken = bytearray(whole)
      broken[rng.integers(len(broken))] ^= int(rng.integers(1, 255))
      bad.append(bytes(broken))
    refused = 0
    for content in bad:
      path.write_bytes(content)
      try:
        with Extract(str(path)) as e:
          e.roads(True)
      except map_download.CANT_READ:
        refused += 1
    assert refused >= 5 + 55  # a byte in a block's own size field changes nothing

  def test_limit_up_and_down_a_road(self, tmp_path):
    d = Drive([make_map(tmp_path, [road([(0, 0), (0, 1000)], mph=45, name="Main"), road([(0, 1000), (0, 2000)], mph=30, name="Main"),
                                   road([(0, 2000), (0, 3000)], name="Main"), road([(0, 3000), (0, 4000)], mph=55, name="Main")])])
    seen = d.along((0, 0), (0, 4000), side=3, noise=2.0)
    assert seen[0] is None and seen[8:96] == [45] * 88 and seen[106:196] == [30] * 90 and seen[206:296] == [None] * 90 and set(seen[306:]) == {55}
    assert d.limit.status == Status.known

  def test_a_road_that_is_crossed_doesn_t_count(self, tmp_path):
    d = Drive([make_map(tmp_path, [road([(0, 0), (0, 2000)], mph=45, name="Main"), road([(-500, 1000), (500, 1000)], mph=25, name="Cross")])])
    assert set(d.along((0, 0), (0, 2000), noise=3.0)[8:]) == {45}
    # and turning into it does, within a few seconds
    d.along((0, 0), (0, 1000))
    seen = d.along((0, 1000), (500, 1000), speed=10)
    assert seen[0] == 45 and seen.index(25) <= 2 * NEW_ROAD_S + 1 and set(seen[8:]) == {25}

  def test_two_directions(self, tmp_path):
    d = Drive([make_map(tmp_path, [road([(0, 0), (0, 1000)], maxspeed__forward="30 mph", maxspeed__backward="40 mph")])])
    assert d.along((0, 0), (0, 1000))[-1] == 30
    d.lost(20)
    assert d.along((0, 1000), (0, 0))[-1] == 40

  def test_frontage_road_next_to_the_highway(self, tmp_path):
    highway, frontage = road([(0, 0), (0, 6000)], "motorway", mph=65, ref="US 1"), road([(18, 0), (18, 6000)], "tertiary", mph=35, name="Frontage")
    m = make_map(tmp_path, [highway, frontage])
    for seed in range(5):
      d = Drive([m])
      assert set(d.along((0, 0), (0, 6000), side=5, noise=3.0, seed=seed, speed=30)) <= {None, 65}
      d = Drive([m])
      assert set(d.along((18, 0), (18, 6000), side=2, noise=3.0, seed=seed)) <= {None, 35}
    # right between them there is no telling
    assert set(Drive([m]).along((9, 0), (9, 3000))) == {None}

  def test_ramp_without_a_limit_doesn_t_speed_the_car_up(self, tmp_path):
    m = make_map(tmp_path, [road([(0, 0), (0, 3000)], "motorway", mph=65, ref="US 1"),
                            road([(0, 1000), (30, 1300), (120, 1700)], "motorway_link", oneway="yes"),
                            road([(120, 1700), (1200, 1700)], "residential")])
    d = Drive([m])
    assert d.along((0, 0), (0, 1000), speed=30)[-1] == 65
    ramp = d.along((0, 1000), (30, 1300)) + d.along((30, 1300), (120, 1700))
    assert set(ramp) == {65}
    assert d.along((120, 1700), (1200, 1700), speed=10)[-1] is None and d.limit.status == Status.noLimit
    assert RAMP_S == 60.0

  def test_stopped_lost_and_off_the_map(self, tmp_path):
    d = Drive([make_map(tmp_path, [road([(0, 0), (0, 1000)], mph=45)])])
    assert d.along((0, 0), (0, 500))[-1] == 45
    assert [d.fix(0, 500, bearing, speed=0.2) for bearing in range(0, 3600, 7)] == [45] * 515  # a long light: the direction is noise
    assert d.lost(KEEP_S - 1) == 45 and d.lost(3) is None and d.limit.status == Status.noGps
    assert d.along((0, 500), (0, 900))[-1] == 45
    assert d.along((400, 0), (400, 500))[-1] is None and d.limit.status == Status.noRoad  # a car park
    assert d.along((0, 0), (0, 500), accuracy=60.0)[-1] is None                          # poor GPS
    assert d.along((200000, 0), (200000, 500))[-1] is None and d.limit.status == Status.noMap
    empty = Drive([])
    assert empty.fix(0, 0, 0) is None and empty.limit.status == Status.noMap

  def test_long_straight_roads_and_two_maps(self, tmp_path):
    # points 30 km apart, the car in the middle, on the second of two maps that overlap
    other = make_map(tmp_path, [road([(50000, 0), (50000, 1000)], mph=20)], name="other")
    m = make_map(tmp_path, [road([(0, 0), (0, 30000)], mph=70)])
    assert Drive([other, m]).along((0, 14000), (0, 15000), speed=30)[-1] == 70

  def test_inside(self):
    ring = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    hole = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]
    assert inside([[ring, hole]], 2, 2) and not inside([[ring, hole]], 5, 5) and not inside([[ring]], 11, 5) and not inside([], 1, 1)

  def test_download_the_state_and_use_it(self, server, params, tmp_path):
    put_on_server(server, ROADS)
    folder = str(tmp_path / "maps")
    os.makedirs(folder)
    d = MapDownload(params, folder)
    d.update("none")
    assert d.status == {"state": "waiting", "phone": False}
    d.update("phone")
    assert d.status == {"state": "waiting", "phone": True} and not Server.requests  # not over a phone unless asked
    d.update("wifi")
    assert [m["name"] for m in installed(folder).values()] == ["Small State"]
    assert sorted(os.listdir(folder)) == ["index.json", "us_small"]
    d.update("wifi")
    time.sleep(0.05)
    assert params.get(PARAM_STATUS)["state"] == "ready" and params.get(PARAM_STATUS)["name"] == "Small State"
    (path, meta), = installed(folder).items()
    assert Drive([RoadMap(path, meta)]).along((0, 0), (0, 500))[-1] == 45
    n = len(Server.requests)
    d.update("wifi")
    assert len(Server.requests) == n  # nothing more to get

  def test_a_tap_allows_the_phone(self, server, params, tmp_path):
    put_on_server(server, ROADS)
    params.put_bool(PARAM_REQUEST, True, block=True)
    d = MapDownload(params, str(tmp_path))
    d.update("phone")
    assert installed(str(tmp_path)) and not params.get_bool(PARAM_REQUEST)

  def test_goes_on_after_a_broken_connection(self, server, params, tmp_path):
    content = put_on_server(server, ROADS)
    folder = tmp_path / "maps"
    folder.mkdir()
    d = MapDownload(params, str(folder))
    d.index()
    Server.break_after = 3000
    with raises(requests.RequestException):
      d.download(d.region_for((LON, LAT)))
    # as when the car is switched on halfway: a new process goes on
    path = folder / "download.osm.pbf"
    path.write_bytes(content[:3000])
    have = path.stat().st_size
    MapDownload(params, str(folder)).update("wifi")
    assert ("GET", "/small-261224.osm.pbf", f"bytes={have}-") in Server.requests
    assert installed(str(folder)) and not path.exists()

  def test_damaged_download_and_no_map_here(self, server, params):
    put_on_server(server, ROADS)
    (server / "small-261224.osm.pbf.md5").write_text("0" * 32 + "  x\n")
    d = MapDownload(params, str(server))
    with raises(Problem, match="damaged"):
      d.update("wifi")
    assert not installed(str(server))
    params.put(PARAM_POSITION, {"longitude": 100.0, "latitude": 0.0}, block=True)
    with raises(Problem, match="no map"):
      d.update("wifi")
    params.remove(PARAM_POSITION)
    d.update("wifi")
    assert d.status == {"state": "noPosition"}

  def test_only_the_map_server_is_asked(self):
    for url in ("http://download.geofabrik.de/x", "https://example.com/x", "https://download.geofabrik.de.example.com/x"):
      with raises(Problem):
        map_download.ask(url)

  def test_smallest_region_wins(self):
    index = {"features": [region("big", "Country", 5, "a"), region("us/small", "Small State", 1, "b"), region("mid", "Middle", 2, "c")]}
    assert find_region(index, LON, LAT)["id"] == "us/small" and find_region(index, LON, LAT)["in_us"]
    assert find_region(index, LON + 1.5, LAT)["id"] == "mid" and not find_region(index, LON + 1.5, LAT)["in_us"]
    assert find_region(index, 0, 0) is None

  def test_an_interrupted_swap_leaves_no_half_map(self, tmp_path):
    m = make_map(tmp_path, [road([(0, 0), (0, 1000)], mph=45)])
    assert m is not None
    os.makedirs(tmp_path / "half.new")
    (tmp_path / "half").mkdir()
    assert [os.path.basename(p) for p in installed(str(tmp_path))] == ["test"]
    with raises(BadExtract):
      (tmp_path / "y.osm.pbf").write_bytes(b"")
      Extract(str(tmp_path / "y.osm.pbf"))
