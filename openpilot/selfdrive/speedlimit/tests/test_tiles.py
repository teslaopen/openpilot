"""The small tiles: from extracts to the one file, over a poor connection to the device, and to the limit of the road."""
import functools
import http.server
import itertools
import json
import os
import re
import sys
import tempfile
import threading
from dataclasses import replace
from pathlib import Path
from unittest import mock
import numpy as np
import requests
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.speedlimit import PARAM_ASSIST, PARAM_POSITION, PARAM_REQUEST, PARAM_STATUS, make_tiles, tile_download
from openpilot.selfdrive.speedlimit.map_download import DriveStarted, Later, MapDownload
from openpilot.selfdrive.speedlimit.matcher import Status
from openpilot.selfdrive.speedlimit.osm_pbf import MPH_TO_MS, Extract, read_numbers, write_numbers
from openpilot.selfdrive.speedlimit.road_map import road_pieces
from openpilot.selfdrive.speedlimit.tests import helpers, test_speed_limit_map as whole
from openpilot.selfdrive.speedlimit.tests.helpers import near, raises
from openpilot.selfdrive.speedlimit.tests.make_extract import extract
from openpilot.selfdrive.speedlimit.tests.test_speed_limit_map import LAT, LON, Drive, make_map, road
from openpilot.selfdrive.speedlimit.tile_download import AROUND_PHONE, AROUND_WIFI, Damaged, NotThere, PhoneLimit, TileDownload
from openpilot.selfdrive.speedlimit.tile_map import TileMap
from openpilot.selfdrive.speedlimit.tiles import BadTile, file_name, join, pack, split, tile_at, tile_hash, tiles_in, unpack
tmp_path = helpers.tmp_path  # the tests ask for it by name
HERE = (LON, LAT)     # the corner of four tiles
EAST, NORTH = 21_300, 27_800  # m, one tile
def read(tmp_path, roads, **kw):
  path = tmp_path / "x.osm.pbf"
  path.write_bytes(extract(roads, **kw))
  with Extract(str(path)) as e:
    return e.roads(needs_unit=True)
def random_roads(seed, n=250, reach=15_000):
  """A tangle over the corner of four tiles."""
  rng = np.random.default_rng(seed)
  roads = []
  for _ in range(n):
    start, step = rng.uniform(-reach, reach, 2), rng.normal(size=2) * rng.choice([30, 300, 3000])
    points = [tuple(start + i * step + rng.normal(size=2) * 20) for i in range(rng.integers(2, 12))]
    tags = {"mph": int(rng.integers(3, 17)) * 5} if rng.random() < 0.6 else {}
    roads.append(road(points, rng.choice(["motorway", "primary", "residential", "motorway_link"]), **tags, name=f"R{rng.integers(60)}",
                      **({"oneway": "yes"} if rng.random() < 0.3 else {}), **({"maxspeed__backward": "20 mph"} if rng.random() < 0.1 else {})))
  return roads
def put_tiles(folder, parts, day="20261201"):
  os.makedirs(folder, exist_ok=True)
  for place, part in parts.items():
    packed = pack(part)
    with open(os.path.join(folder, file_name(place, tile_hash(packed).hex(), day)), "wb") as f:
      f.write(packed)
  own = tile_at(*HERE)
  for y in range(own[0] - 4, own[0] + 5):
    for x in range(own[1] - 4, own[1] + 5):
      if (y, x) not in parts:
        open(os.path.join(folder, file_name((y, x), "none", day)), "w").close()
# *** the file and its download ***
class Server(http.server.SimpleHTTPRequestHandler):
  """GitHub's release files: parts of a file, and a connection that breaks."""
  asked: list = []
  break_after: int | None = None
  whole_file = False
  wrong_byte = False
  down = False

  def log_message(self, *_):
    pass

  def do_GET(self):
    Server.asked.append((self.path[1:], self.headers.get("Range")))
    path = self.directory + self.path
    if Server.down:
      self.send_error(503)
      return
    if not os.path.isfile(path):
      self.send_error(404)
      return
    with open(path, "rb") as f:
      content = f.read()
    start, end = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers["Range"]).groups())
    if Server.whole_file:
      self.send_response(200)
      part = content
    else:
      part = content[start:end + 1]
      self.send_response(206)
      self.send_header("Content-Range", f"bytes {start}-{start + len(part) - 1}/{len(content)}")
    self.send_header("Content-Length", str(len(part)))
    self.end_headers()
    if Server.wrong_byte and start:
      part = part[:-1] + bytes([part[-1] ^ 1])
    self.wfile.write(part if Server.break_after is None or not start else part[:Server.break_after])

  @classmethod
  def sent(cls):
    asked, cls.asked = cls.asked, []
    return asked
class Rewrite(requests.Session):
  """A comma's requests go to the server in the test, which says it is GitHub's."""
  port = 0
  other = "https://release-assets.githubusercontent.com/"
  front: list = []  # what github.com itself was asked
  expired = False

  def get(self, url, **kw):
    straight = url.startswith(self.other)
    assert (straight or url.startswith(tile_download.BASE_URL)) and kw["headers"]["User-Agent"] == "openpilot-speed-limit-map" and kw["timeout"]
    name = url.removeprefix(self.other).removeprefix(tile_download.BASE_URL)
    if not straight:
      self.front.append(name)
    response = super().get(f"http://127.0.0.1:{self.port}/{name}", **kw)
    response.url = self.other + name
    if straight and Rewrite.expired:
      response.status_code = 403
    return response
def www(tmp_path, monkeypatch):
  www = tmp_path / "www"
  www.mkdir()
  Server.asked, Server.break_after, Server.whole_file, Server.wrong_byte, Server.down = [], None, False, False, False
  httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Server, directory=str(www)))
  threading.Thread(target=httpd.serve_forever, daemon=True).start()
  Rewrite.port, Rewrite.front, Rewrite.expired = httpd.server_port, [], False
  monkeypatch.setattr(tile_download.requests, "Session", Rewrite)
  yield www
  httpd.shutdown()
@functools.cache
def country():
  """A road north and a road east through 25 tiles each way."""
  lines = [road([(k * 5000 + 40, 100), ((k + 1) * 5000, 100)], mph=45, name=f"E{k}") for k in range(-60, 60)]
  lines += [road([(150, k * 5000 + 40), (150, (k + 1) * 5000)], mph=30, name=f"N{k}") for k in range(-70, 70)]
  with tempfile.TemporaryDirectory() as folder:
    return split(read(Path(folder), lines))
def publish(www, parts, day="20261201"):
  tiles = [(place, pack(part)) for place, part in parts.items()]
  note = make_tiles.write_file(tiles, str(www), f"speed-limits-us-{day}.map")
  (www / "speed-limits.json").write_text(json.dumps(note | {"credit": make_tiles.CREDIT}))
  return note
def place_of(tiles_from_here):
  own = tile_at(*HERE)
  return own[0] + tiles_from_here[0], own[1] + tiles_from_here[1]
def params():
  p = Params()
  keys = (PARAM_ASSIST, PARAM_POSITION, PARAM_REQUEST, PARAM_STATUS, "LastGPSPosition")
  for k in keys:
    p.remove(k)
  p.put(PARAM_POSITION, {"longitude": LON, "latitude": LAT}, block=True)
  yield p
  for k in keys:
    p.remove(k)
# *** the monthly job ***


class TestTiles(OpenpilotTestCase):
  def test_numbers(self):
    values = np.array([0, 1, 127, 128, 16383, 16384, 2**31, 2**35 - 1, 2**62], dtype=np.int64)
    assert read_numbers(write_numbers(values)).tolist() == values.tolist() and write_numbers(np.empty(0, np.int64)) == b""

  def test_a_tile_has_the_same_roads(self, tmp_path):
    roads = read(tmp_path, random_roads(1))
    parts = split(roads)
    assert len(parts) >= 4

    def lines(r):
      pieces, way = road_pieces(r)
      return sorted((*((p.astype(int) + 5) // 10), round(float(r.forward[w]), 1), round(float(r.backward[w]), 1), int(r.oneway[w]),
                     int(r.kind[w]), int(r.road[w]))
                    for p, w in zip(pieces, way, strict=True))
    assert (roads.road != 0).all()  # those without a name are in the test below
    back = [line for part in parts.values() for line in lines(unpack(pack(part)))]
    before = lines(roads)
    assert len(back) == len(before)
    assert sorted(back) == before
    one = next(iter(parts.values()))
    assert pack(one) == pack(one)  # the same roads give the same tile: then a comma has nothing to fetch

  def test_damaged_tiles_are_refused(self, tmp_path):
    packed = pack(next(iter(split(read(tmp_path, random_roads(2))).values())))
    rng = np.random.default_rng(0)
    bad = [b"", packed[:-5], packed[:50], packed + b"x", b"<html>" * 40]
    for _ in range(300):
      broken = bytearray(packed)
      broken[rng.integers(len(broken))] ^= int(rng.integers(1, 255))
      bad.append(bytes(broken))
    for content in bad:
      with raises(BadTile):
        unpack(content)

  def test_a_drive_over_the_corner_of_four_tiles_is_as_with_the_whole_map(self, tmp_path):
    for seed in range(2):
      lines = random_roads(seed)
      one = make_map(tmp_path, lines, name=f"whole{seed}")
      put_tiles(tmp_path / f"tiles{seed}", split(read(tmp_path, lines)))
      a, b = Drive([one]), Drive([])
      b.limit = type(b.limit)([], TileMap(str(tmp_path / f"tiles{seed}")))
      rng = np.random.default_rng(seed)
      known = different = 0
      for _ in range(20):
        points = lines[rng.integers(len(lines))][1]
        metres = [((lon - LON) / whole.M_LON, (lat - LAT) / whole.M_LAT) for lon, lat in points]
        for p, q in itertools.pairwise(metres):
          if np.hypot(p[0] - q[0], p[1] - q[1]) < 30:
            continue
          seen_a, seen_b = a.along(p, q, speed=25), b.along(p, q, speed=25)
          known += sum(x is not None for x in seen_a)
          different += sum(x != y for x, y in zip(seen_a, seen_b, strict=True))
      assert known > 200 and different <= 0.002 * known, (known, different)

  def test_a_road_without_a_name_goes_on_over_the_edge(self, tmp_path):
    # a ramp or highway with no name, and a side road that starts close to it just after the edge
    lines = [road([(-3000, 100), (3000, 100)], "motorway", mph=65), road([(-60, 88), (3000, 88)], "tertiary", mph=30, name="Side"),
             road([(500, 500), (900, 500)], mph=30)]
    parts = split(read(tmp_path, lines))
    assert min(part.road.min() for part in parts.values()) == 0  # the one inside a tile has none
    put_tiles(tmp_path / "t", parts)
    one = make_map(tmp_path, lines)
    for side in (6, 7, 8):  # to the right, so nearer to the other road
      a, b = Drive([one]), Drive([])
      b.limit = type(b.limit)([], TileMap(str(tmp_path / "t")))
      seen = b.along((-2000, 100), (2000, 100), side=side, speed=30)
      assert seen == a.along((-2000, 100), (2000, 100), side=side, speed=30) and set(seen[8:]) == {65}

  def test_next_to_a_tile_that_is_not_there_the_map_ends(self, tmp_path):
    lines = [road([(-5000, 100), (5000, 100)], mph=45, name="Main")]
    folder = tmp_path / "tiles"
    put_tiles(folder, split(read(tmp_path, lines)))
    d = Drive([])
    tiles = TileMap(str(folder))
    d.limit = type(d.limit)([], tiles)
    assert d.along((1500, 100), (3000, 100))[-1] == 45 and d.along((-3000, 100), (-1500, 100))[-1] == 45
    west = tile_at(LON - 0.1, LAT + 0.01)
    os.remove(folder / tiles.tiles[west].name)
    assert d.along((5000, 100), (1500, 100))[-1] == 45
    assert d.along((900, 100), (-3000, 100), speed=30)[-1] is None and d.limit.status == Status.noMap
    # and once it comes, in the same drive, it counts
    put_tiles(folder, split(read(tmp_path, lines)))
    assert d.along((-3000, 100), (-1500, 100))[-1] == 45

  def test_a_damaged_tile_on_the_device_is_thrown_away(self, tmp_path):
    put_tiles(tmp_path / "t", split(read(tmp_path, [road([(100, 100), (5000, 100)], mph=45)])))
    tiles = TileMap(str(tmp_path / "t"))
    name = tiles.tiles[tile_at(LON + 0.02, LAT + 0.02)].name
    (tmp_path / "t" / name).write_bytes(b"")  # as after the power went
    assert tiles.near(LON + 0.02, LAT + 0.02) is None and not (tmp_path / "t" / name).exists()
    assert tile_at(LON + 0.02, LAT + 0.02) not in tiles_in(str(tmp_path / "t"))

  def test_a_road_over_a_border_is_kept_once(self, tmp_path):
    both = [road([(100, 100), (400, 100)], mph=30, name="Border")]
    east = [road([(100, 500), (400, 500)], mph=40, name="E")]
    a = split(read(tmp_path, both, ways_from=7))
    b = split(read(tmp_path, both + east, ways_from=7))
    (place, part), = a.items()
    joined = join([part, b[place]])
    assert sorted((joined.forward / MPH_TO_MS).round().tolist()) == [30, 40] and joined.way.tolist() == [7, 8]
    back = unpack(pack(joined))
    assert back.offsets.tolist() == [0, 2, 4] and near(back.latitude[2] - back.latitude[0], 400 * whole.M_LAT * 1e7, off=20)

  def test_over_the_phone_only_what_is_around(self, www, country, tmp_path):
    publish(www, country)
    d = TileDownload(str(tmp_path / "t"))
    d.update(HERE, phone=True)
    have = {p for p, t in tiles_in(d.folder).items() if t.hash != "none"}
    own = tile_at(*HERE)
    assert have == {p for p in country if max(abs(p[0] - own[0]), abs(p[1] - own[1])) <= AROUND_PHONE}
    assert len(tiles_in(d.folder)) == (2 * AROUND_PHONE + 1) ** 2  # those without roads are noted
    size = sum(len(pack(country[p])) for p in have)
    assert size < d._used()["bytes"] < size + 5000 + os.path.getsize(tmp_path / "t" / "index")
    assert len(Server.sent()) < 20
    d.update(HERE, phone=True)
    TileDownload(d.folder).update(HERE, phone=True)
    assert Server.sent() == []  # nothing more to ask, also after a restart
    # one tile further on, only the new edge
    d.update((LON + 0.25, LAT), phone=True)
    new = {p for p, t in tiles_in(d.folder).items() if t.hash != "none"} - have
    assert new == {p for p in country if p[1] == own[1] + 3 and abs(p[0] - own[0]) <= 2} and len(Server.sent()) == len(new) == 1
    # on Wi-Fi a wider ring
    d.update(HERE, phone=False)
    assert len(tiles_in(d.folder)) == (2 * AROUND_WIFI + 1) ** 2

  def test_asks_github_itself_only_a_few_times(self, www, country, tmp_path):
    """It refused after about 40 requests in a row."""
    publish(www, country)
    d = TileDownload(str(tmp_path / "t"))
    d.update(HERE, phone=False)
    assert len(Server.sent()) > 10 and len(Rewrite.front) == 2  # the note and the file
    Rewrite.expired = True
    d.update((LON + 3.25, LAT), phone=False)  # the link is too old: asked anew, and nothing is lost
    assert len(tiles_in(d.folder)) == 26 * 13 and len(Rewrite.front) > 2

  def test_a_drive_on_downloaded_tiles(self, www, country, tmp_path):
    publish(www, country)
    tiles = TileMap(str(tmp_path / "t"))
    d = Drive([])
    d.limit = type(d.limit)([], tiles)
    assert d.along((500, 100), (1500, 100))[-1] is None and d.limit.status == Status.noMap
    TileDownload(tiles.folder).update(HERE, phone=True)
    assert d.along((1500, 100), (2500, 100))[-1] == 45  # while speedlimitd runs
    assert d.along((EAST - 1500, 100), (EAST + 1500, 100), speed=30)[4:] == [45] * (len(range(0, 3000, 15)) - 4)

  def test_a_connection_that_breaks_costs_only_the_last_part(self, www, country, tmp_path, monkeypatch):
    publish(www, country)
    monkeypatch.setattr(tile_download, "CHUNK", 16)  # these tiles are small
    d = TileDownload(str(tmp_path / "t"))
    Server.break_after = max(len(pack(part)) for part in country.values()) + 20  # bytes into each part with tiles
    tries = 0
    while True:
      before = len(tiles_in(d.folder))
      try:
        d.update(HERE, phone=True)
        break
      except requests.RequestException:
        tries += 1
      assert len(tiles_in(d.folder)) > before and tries < 30  # further each time
    assert tries > 0 and len(tiles_in(d.folder)) == 25 and not [n for n in os.listdir(d.folder) if n.endswith(".new")]
    for name in os.listdir(d.folder):
      if name.endswith(".tile") and "none" not in name:
        unpack((tmp_path / "t" / name).read_bytes())

  def test_wrong_answers_are_not_kept(self, www, country, tmp_path):
    publish(www, country)
    d = TileDownload(str(tmp_path / "t"))
    Server.wrong_byte = True
    with raises(Damaged):
      d.update(HERE, phone=False)
    for t in tiles_in(d.folder).values():
      if t.hash != "none":
        unpack((tmp_path / "t" / t.name).read_bytes())
    Server.wrong_byte, Server.whole_file = False, True  # all 600 MB in place of a part: closed at once
    with raises(Damaged):
      TileDownload(str(tmp_path / "u")).update(HERE, phone=False)
    Server.whole_file = False
    (www / "speed-limits.json").write_text("<html>")
    with raises(Damaged):
      TileDownload(str(tmp_path / "v")).update(HERE, phone=False)

  def test_a_newer_map(self, www, country, tmp_path):
    publish(www, country)
    d = TileDownload(str(tmp_path / "t"))
    d.update(HERE, phone=False)
    changed = tile_at(LON + 0.01, LAT + 0.01)
    newer = country | {changed: replace(country[changed], forward=country[changed].forward + 1)}

    def look_again(day, phone):
      for name in os.listdir(www):
        os.remove(www / name)
      publish(www, newer, day)
      os.utime(tmp_path / "t" / "speed-limits.json", (0, 0))
      Server.sent()
      d.update(HERE, phone=phone)
      return len([name for name, part in Server.sent() if name.endswith('.map') and not part.startswith('bytes=0-')])  # tiles
    assert look_again("20261215", phone=True) == 0 and tiles_in(d.folder)[changed].day == "20261201"  # too soon for the phone's data
    assert look_again("20261216", phone=False) == 1  # on Wi-Fi the one that changed
    assert {t.day for t in tiles_in(d.folder).values()} == {"20261216"} and len(tiles_in(d.folder)) == 169
    assert len([n for n in os.listdir(d.folder) if n.endswith(".tile")]) == 169
    newer[changed] = country[changed]
    assert look_again("20270301", phone=True) == 1  # and over the phone once it is old
    # the file is gone before the comma has looked for a newer one
    d = TileDownload(d.folder)
    for name in os.listdir(www):
      os.remove(www / name)
    publish(www, country, "20270401")
    d.update((LON + 3, LAT), phone=True)
    assert d.has((LON + 3, LAT)) == "20270401"

  def test_the_phones_data_has_an_end(self, www, country, tmp_path, monkeypatch):
    publish(www, country)
    monkeypatch.setattr(tile_download, "PHONE_MONTH", 300)
    d = TileDownload(str(tmp_path / "t"))
    with raises(PhoneLimit):
      d.update(HERE, phone=True)
    Server.sent()
    with raises(PhoneLimit):
      TileDownload(d.folder).update((LON + 2, LAT), phone=True)
    assert d._used()["bytes"] < 5000 + os.path.getsize(tmp_path / "t" / "index") and Server.sent() == []
    d.update(HERE, phone=True, asked=True)
    assert len(tiles_in(d.folder)) == 25

  def test_the_whole_state_is_the_way_back(self, www, country, params, tmp_path, monkeypatch):
    states = []
    monkeypatch.setattr(MapDownload, "region_for", lambda self, position: states.append(position) or {"id": "x", "name": "X"})
    monkeypatch.setattr(MapDownload, "download", lambda self, region: self.say("downloading", name="X", size=1, percent=0) or "x")
    monkeypatch.setattr(MapDownload, "pack", lambda *_: None)
    d = MapDownload(params, str(tmp_path / "maps"))
    os.makedirs(d.folder)
    d.update("none")
    assert d.status == {"state": "waiting", "phone": False}
    d.update("phone")  # nothing on the server yet
    assert d.status == {"state": "waiting", "phone": True} and not states and len(Server.sent()) == 1
    d.update("phone")
    assert Server.sent() == []  # asked again only hours later
    d.driving = lambda: True
    d.update("wifi")
    assert d.status == {"state": "parked"} and not states  # not in a drive
    d.driving = lambda: False
    d.update("wifi")
    assert states == [HERE]
    # the car is switched on in the middle of it
    calls = iter([False, True, True])
    d.driving = lambda: next(calls)
    with raises(DriveStarted):
      d.update("wifi")
    # outside of the small maps
    d.driving = lambda: False
    publish(www, country)
    params.put(PARAM_POSITION, {"longitude": 10.0, "latitude": 50.0}, block=True)
    d = MapDownload(params, d.folder)
    d.update("wifi")
    assert states[-1] == (10.0, 50.0) and len(states) == 3

  def test_tiles_by_themselves_in_a_drive(self, www, country, params, tmp_path, monkeypatch):
    monkeypatch.setattr(MapDownload, "region_for", mock.Mock(side_effect=AssertionError("asked for a whole state")))
    publish(www, country)
    d = MapDownload(params, str(tmp_path))
    d.driving = lambda: True
    d.update("phone")
    assert d.status["state"] == "ready" and d.status["name"] == "This area"
    d.update("none")
    assert d.status["state"] == "ready"
    # no connection for a while, further on
    Server.down = True
    params.put(PARAM_POSITION, {"longitude": LON + 1, "latitude": LAT}, block=True)
    for _ in range(6):
      with raises(Later):
        d.update("phone")
    Server.down = False
    d.update("phone")
    assert d.tiles.has((LON + 1, LAT)) and d.tile_failures == 0
    # a tap gets it anew
    params.put_bool(PARAM_REQUEST, True, block=True)
    d.update("phone")
    assert not params.get_bool(PARAM_REQUEST)

  def test_after_some_tries_parked_on_wifi_a_whole_state(self, www, params, tmp_path, monkeypatch):
    states = []
    monkeypatch.setattr(MapDownload, "region_for", lambda self, position: states.append(position) or {"id": "x", "name": "X"})
    monkeypatch.setattr(MapDownload, "download", lambda *_: "x")
    monkeypatch.setattr(MapDownload, "pack", lambda *_: None)
    Server.down = True
    d = MapDownload(params, str(tmp_path))
    for _ in range(3):
      with raises(Later):
        d.update("wifi")
    assert not states
    assert d.wait_s > 5
    # over a phone never by itself, not even after a tap: this is a fault, not a place without small maps
    params.put_bool(PARAM_REQUEST, True, block=True)
    with raises(Later):
      d.update("phone")
    assert not states
    d.update("wifi")
    assert states == [HERE] and d.wait_s == 300
    # with a state's map on the comma that one is used, and the small ones are tried again after a while
    monkeypatch.setattr(MapDownload, "installed_for", lambda *_: {"name": "Ohio", "made": 5})
    d.update("wifi")
    assert states == [HERE] and d.status == {"state": "ready", "name": "Ohio", "made": 5} and d.wait_s == 300

  def test_newer_software_needed(self, www, country, tmp_path):
    note = publish(www, country)
    (www / "speed-limits.json").write_text(json.dumps(note | {"format": 2}))
    with raises(NotThere):
      TileDownload(str(tmp_path / "t")).update(HERE, phone=False)

  def test_makes_the_file_from_states(self, tmp_path, monkeypatch):
    extracts, out = tmp_path / "extracts", tmp_path / "out"
    extracts.mkdir()
    shared = [road([(-3000, 100), (3000, 100)], mph=45, name="Shared")]
    (extracts / "west.osm.pbf").write_bytes(extract(shared + [road([(-3000, 900), (-100, 900)], mph=25, name="W")], ways_from=100))
    (extracts / "east.osm.pbf").write_bytes(extract(shared + [road([(100, 900), (3000, 900)], mph=35, name="E")], ways_from=100))
    monkeypatch.setattr(sys, "argv", ["make_tiles.py", str(out), "--extracts", str(extracts)])
    make_tiles.main()
    note = json.loads((out / "speed-limits.json").read_text())
    assert set(os.listdir(out)) == {"speed-limits.json", note["file"]} and note["tiles"] == 2 and "OpenStreetMap" in note["credit"]
    assert note["roads"] == note["roads_with_limit"] == 4
    with raises(RuntimeError):
      make_tiles.check_against(note | {"roads": 5}, note)
    make_tiles.check_against(note, note)

  def test_states_in_the_index(self):
    def feature(name, pbf=True):
      return {"properties": {"id": name, "urls": {"pbf": f"https://download.geofabrik.de/{name}-latest.osm.pbf"} if pbf else {}}}
    index = {"features": [feature("us/ohio"), feature("us/california"), feature("us/california/socal"), feature("us"), feature("us-west"), feature("germany"),
                          feature("us/none", pbf=False)]}
    assert list(make_tiles.us_states(index)) == ["ohio", "california"]
