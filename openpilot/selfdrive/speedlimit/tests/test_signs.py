"""Stop signs and traffic lights: from an extract into the file and onto the device, and what they do to the car's speed."""
import json
import os

import numpy as np
import pytest

from openpilot.selfdrive.speedlimit import make_tiles
from openpilot.selfdrive.speedlimit.hold import Driver
from openpilot.selfdrive.speedlimit.osm_pbf import AGAINST, ALONG, LIGHT, STOP, Extract, Signs
from openpilot.selfdrive.speedlimit.road_ahead import NOT_THIS_ONE_S, SIGN_PAST, SLOWEST
from openpilot.selfdrive.speedlimit.speedlimitd import signs_ahead
from openpilot.selfdrive.speedlimit.tests import test_tiles
from openpilot.selfdrive.speedlimit.tests.make_extract import extract
from openpilot.selfdrive.speedlimit.tests.test_speed_limit_map import LAT, LON, Drive, at, road
from openpilot.selfdrive.speedlimit.tests.test_tiles import HERE, Server, put_tiles
from openpilot.selfdrive.speedlimit.tile_download import AROUND_PHONE, Damaged, TileDownload
from openpilot.selfdrive.speedlimit.tile_map import TileMap
from openpilot.selfdrive.speedlimit.tiles import (SIGNS_TILE, BadTile, file_name, join_signs, pack, pack_signs, read_index, split, split_signs,
                                                  tile_hash, tiles_in, unpack_signs)

www = test_tiles.www
STOPS = {"highway": "stop"}
LIGHTS = {"highway": "traffic_signals"}


def read(tmp_path, roads, signs, **kw):
  path = tmp_path / "x.osm.pbf"
  path.write_bytes(extract(roads, signs={at(*p): tags for p, tags in signs.items()}, **kw))
  with Extract(str(path)) as e:
    return e.roads(needs_unit=True, signs=True), e.signs


def codes(tmp_path, roads, signs, **kw):
  """{(east, north): code}"""
  _, found = read(tmp_path, roads, signs, **kw)
  where = {(round(at(*p)[1] * 1e7), round(at(*p)[0] * 1e7)): p for p in signs}
  return {where[y, x]: c for y, x, c in zip(found.latitude.tolist(), found.longitude.tolist(), found.code.tolist(), strict=True)}


# a road north through a crossing with one that goes east
CROSSING = [road([(0, -300), (0, -12), (0, 0), (0, 12), (0, 300)], mph=45, name="N"), road([(-300, 0), (-12, 0), (0, 0), (12, 0), (300, 0)], mph=35, name="E")]


def test_which_way_a_sign_is_for(tmp_path):
  signs = {(0, -12): STOPS | {"direction": "forward"}, (0, 12): STOPS | {"direction": "backward", "stop": "all"},
           (-12, 0): LIGHTS | {"traffic_signals:direction": "forward"}, (12, 0): LIGHTS}
  assert codes(tmp_path, CROSSING, signs) == {(0, -12): STOP | ALONG, (0, 12): STOP | AGAINST, (-12, 0): LIGHT | ALONG, (12, 0): LIGHT | ALONG | AGAINST}


def test_a_stop_sign_without_a_direction_is_for_the_nearest_crossing(tmp_path):
  signs = {(0, -12): STOPS, (0, 12): STOPS | {"direction": "both"}, (12, 0): STOPS | {"direction": "270"}}
  assert codes(tmp_path, CROSSING, signs) == {(0, -12): STOP | ALONG, (0, 12): STOP | AGAINST, (12, 0): STOP | AGAINST}
  # nothing near, or a crossing on both sides: nobody can tell
  assert codes(tmp_path, [road([(0, 0), (0, 200), (0, 400)])], {(0, 200): STOPS}) == {}
  both = CROSSING + [road([(-300, 24), (0, 24), (300, 24)])]
  both[0] = road([(0, -300), (0, 0), (0, 12), (0, 24), (0, 300)])
  assert codes(tmp_path, both, {(0, 12): STOPS}) == {}


def test_a_sign_on_the_crossing_itself(tmp_path):
  assert codes(tmp_path, CROSSING, {(0, 0): STOPS | {"stop": "all"}}) == {(0, 0): STOP | ALONG | AGAINST}
  for tags in ({}, {"stop": "minor"}, {"direction": "forward"}):  # for which of the two roads?
    assert codes(tmp_path, CROSSING, {(0, 0): STOPS | tags}) == {}
  assert codes(tmp_path, CROSSING, {(0, 0): LIGHTS | {"traffic_signals:direction": "forward"}}) == {(0, 0): LIGHT | ALONG | AGAINST}


def test_what_is_no_sign_for_cars(tmp_path):
  signs = {(0, -12): LIGHTS | {"traffic_signals": "ramp_meter"}, (0, 12): {"highway": "crossing", "note": "stop"}, (5, 5): STOPS | {"direction": "forward"},
           (12, 0): {"note": "highway", "name": "stop"}, (-12, 0): {"stop": "highway", "x": "stop"}}
  assert codes(tmp_path, CROSSING, signs) == {}
  # many points with other tags, in several blocks
  posts = {(0, -300 + k): {"barrier": "bollard", "name": f"n{k}"} for k in range(1, 100)}
  assert codes(tmp_path, CROSSING, posts | {(0, -12): STOPS | {"direction": "forward"}}, per_block=20) == {(0, -12): STOP | ALONG}


def test_pack_and_unpack():
  rng = np.random.default_rng(1)
  places = np.unique(rng.integers(0, 9 * 10**6, (3000, 2)) + (round(LAT * 1e7) - 4 * 10**6, round(LON * 1e7) - 4 * 10**6), axis=0)
  signs = Signs(places[:, 0], places[:, 1], rng.choice([STOP | ALONG, STOP | AGAINST, LIGHT | ALONG | AGAINST], len(places)).astype(np.uint8))
  parts = split_signs(signs)
  assert len(parts) > 3 and sum(len(p.code) for p in parts.values()) == len(places)
  for part in parts.values():
    packed = pack_signs(part)
    assert unpack_signs(packed) == dict(zip(zip(part.latitude.tolist(), part.longitude.tolist(), strict=True), part.code.tolist(), strict=True))
    for bad in (packed[:-9], packed[:20] + b"x" + packed[21:], b"", pack(roads_of_a_tile())):
      with pytest.raises(BadTile):
        unpack_signs(bad)
  assert split_signs(Signs(*(np.empty(0, np.int64) for _ in range(3)))) == {}


def roads_of_a_tile():
  from openpilot.selfdrive.speedlimit.osm_pbf import Roads
  one = np.ones(1)
  return Roads(one * 10, one * 10, np.zeros(1, np.int8), np.ones(1, np.uint8), np.ones(1, np.int32), np.array([0, 2]), np.array([10, 20]), np.array([10, 20]))


def test_two_states_that_do_not_agree():
  def signs(*rows):
    return Signs(*(np.array(c, dtype=np.int64) for c in zip(*rows, strict=True)))
  both = join_signs([signs((10, 10, STOP | ALONG), (20, 20, STOP | ALONG)), signs((10, 10, STOP | ALONG), (20, 20, STOP | AGAINST), (30, 30, LIGHT | ALONG))])
  assert list(zip(*(x.tolist() for x in (both.latitude, both.longitude, both.code)), strict=True)) == [(10, 10, STOP | ALONG), (30, 30, LIGHT | ALONG)]


# *** the one file ***

def make_file(tmp_path, monkeypatch, signs, name="out"):
  extracts, out = tmp_path / (name + "_x"), tmp_path / name
  extracts.mkdir()
  (extracts / "here.osm.pbf").write_bytes(extract(CROSSING, signs={at(*p): t for p, t in signs.items()}))
  monkeypatch.setattr("sys.argv", ["make_tiles.py", str(out), "--extracts", str(extracts)])
  make_tiles.main()
  return out, json.loads((out / "speed-limits.json").read_text())


FOUR = {(0, -12): STOPS | {"direction": "forward"}, (0, 12): STOPS | {"direction": "backward"}, (-12, 0): LIGHTS, (12, 0): LIGHTS}


def test_software_from_before_them_reads_the_same_file(tmp_path, monkeypatch):
  out, note = make_file(tmp_path, monkeypatch, FOUR)
  old_out, old = make_file(tmp_path, monkeypatch, {}, "old")
  assert "signs" not in old and note["signs"]["stop_signs"] == 2 and note["signs"]["traffic_lights"] == 2
  # the roads are the same to the last byte, and at the same place
  whole, before = (out / note["file"]).read_bytes(), (old_out / old["file"]).read_bytes()
  assert whole[:len(before)] == before and note["signs"]["index_start"] == len(before)
  assert {k: v for k, v in note.items() if k not in ("signs", "size")} == {k: v for k, v in old.items() if k != "size"}
  assert read_index(whole[:note["index_size"]]) == read_index(before[:old["index_size"]])
  with pytest.raises(RuntimeError):  # a map without them isn't put in the place of one that has them
    make_tiles.check_against(note, old)
  make_tiles.check_against(old, note)


def publish(www, out):
  for name in os.listdir(www):
    os.remove(www / name)
  for name in os.listdir(out):
    (www / name).write_bytes((out / name).read_bytes())


def test_the_comma_gets_them_where_they_are_wanted(www, tmp_path, monkeypatch):
  publish(www, make_file(tmp_path, monkeypatch, {}, "old")[0])
  d = TileDownload(str(tmp_path / "t"))
  d.update(HERE, phone=True, signs=True)  # the map from before: no signs, no fault
  assert tiles_in(d.folder, SIGNS_TILE) == {} and len(tiles_in(d.folder)) == (2 * AROUND_PHONE + 1) ** 2
  Server.sent()
  d.update(HERE, phone=True, signs=True)
  assert Server.sent() == []  # asked for a newer one just now
  publish(www, make_file(tmp_path, monkeypatch, FOUR)[0])
  d = TileDownload(d.folder)
  d.update(HERE, phone=True)
  assert Server.sent() == [] and tiles_in(d.folder, SIGNS_TILE) == {}  # not wanted
  d.update(HERE, phone=True, signs=True)  # wanted: looks for a map that has them at once
  found = tiles_in(d.folder, SIGNS_TILE)
  assert len(found) == (2 * AROUND_PHONE + 1) ** 2 and sum(t.hash != "none" for t in found.values()) == 3
  assert len(tiles_in(d.folder)) == (2 * AROUND_PHONE + 1) ** 2
  Server.sent()
  TileDownload(d.folder).update(HERE, phone=True, signs=True)
  assert Server.sent() == []
  tiles = TileMap(d.folder)
  y, x = (round(v * 1e7) for v in reversed(at(0, -12)))
  assert tiles.sign_at((round(y, -1), round(x, -1))) == STOP | ALONG and tiles.sign_at((round(y, -1) + 10, round(x, -1))) == 0


def test_damaged_signs_leave_the_limits_alone(www, tmp_path, monkeypatch):
  publish(www, make_file(tmp_path, monkeypatch, FOUR)[0])
  d = TileDownload(str(tmp_path / "t"))
  d.update(HERE, phone=True)
  Server.wrong_byte = True
  with pytest.raises(Damaged):
    d.update(HERE, phone=True, signs=True)
  assert d.has(HERE) and not any(t.hash != "none" for t in tiles_in(d.folder, SIGNS_TILE).values())
  for signs in ({"format": 99}, {"format": 1, "index_start": -5, "index_size": 10, "index_sha256": "0" * 64}, 7, None):
    assert TileDownload._signs_note({"signs": signs}) is None


# *** on the road ***

def world(tmp_path, roads, signs):
  folder = str(tmp_path / "t")
  r, s = read(tmp_path, roads, signs)
  put_tiles(folder, split(r))
  for place, part in split_signs(s).items():
    packed = pack_signs(part)
    with open(os.path.join(folder, file_name(place, tile_hash(packed).hex(), "20261201", SIGNS_TILE)), "wb") as f:
      f.write(packed)
  return folder


class SignDrive(Drive):
  """The messages of a drive, half a second apart."""
  def __init__(self, folder, v=20.0, gas=lambda y: False, maximum=0.0, signs=True):
    super().__init__([])
    self.limit = type(self.limit)([], TileMap(folder))
    update = self.limit.update
    self.said = []

    def step(now, fix):
      update(now, fix, v, signs=signs)
      self.said.append(signs_ahead(self.limit, Driver(v_ego=v, gas=gas(len(self.said) * v / 2), maximum=maximum, stalk=None)))
    self.limit.update = step


def drive(folder, start=(0, -1500), end=(0, 300), v=20.0, **kw):
  d = SignDrive(folder, v, **kw)
  d.along(start, end, speed=v)
  return np.array([(k * v / 2, *(s[n] for n in ("stopSpeed", "stopDistance", "lightDistance"))) for k, s in enumerate(d.said)]).T


LONG = [road([(0, -2000), (0, -12), (0, 0), (0, 12), (0, 2000)], mph=45, name="N"), road([(-300, 0), (-12, 0), (0, 0), (12, 0), (300, 0)], mph=35, name="E")]


def test_slows_for_the_sign_and_goes_on_behind_it(tmp_path):
  folder = world(tmp_path, LONG, FOUR)
  way, speed, to_stop, to_light = drive(folder)
  sign = 1500 - 12
  known = way > 60  # sure of the road
  before, behind = known & (way < sign - 5), way > sign + SIGN_PAST + 10
  assert np.all(abs(to_stop[before] - (sign - way[before])) < 12)
  assert speed[behind].max() == 0 == to_stop[behind].max()   # and not for the sign of those who come the other way
  assert np.all(np.diff(speed[before]) <= 0.01) and speed[before][-1] == pytest.approx(SLOWEST) and speed.max() < 45
  assert speed[np.searchsorted(way, sign - 100)] < 12.0      # near it, the car is slow already
  assert to_light.max() == 0                                 # the lights are the other road's
  assert drive(folder, signs=False)[1:].max() == 0
  assert drive(folder, maximum=12.0)[1][: int(1000 / 10)].max() == 0  # nothing to say while the driver's own speed is less


def test_a_light_only_says_where_it_is(tmp_path):
  _, speed, to_stop, to_light = drive(world(tmp_path, LONG, FOUR), start=(-290, 0), end=(290, 0), v=12.0)
  assert speed.max() == 0 == to_stop.max() and 240 < to_light.max() < 300


def test_the_accelerator_goes_over_a_sign_that_is_not_there(tmp_path):
  folder = world(tmp_path, LONG, FOUR)
  way, speed, *_ = drive(folder, gas=lambda x: 1300 < x < 1300 + 20 * (NOT_THIS_ONE_S + 1))
  assert speed[(way > 1200) & (way < 1290)].min() > 0 and speed[way > 1345].max() == 0
  way, speed, *_ = drive(folder, gas=lambda x: 300 < x < 500)  # far away it is for something else
  assert speed[(way > 1200) & (way < 1480)].min() > 0


def test_never_on_a_freeway(tmp_path):
  roads = [road(points, kind, name=tags["name"]) for (tags, _), points, kind in
           zip(LONG, ([(0, -2000), (0, -12), (0, 0), (0, 12), (0, 2000)], [(-300, 0), (0, 0), (300, 0)]), ("motorway", "residential"), strict=True)]
  assert drive(world(tmp_path, roads, FOUR))[1:].max() == 0


def test_not_where_the_road_may_turn_off(tmp_path):
  """Two ways on, and the sign is after the fork."""
  fork = [road([(0, -2000), (0, 0)], mph=45, name="A"), road([(0, 0), (100, 200), (100, 400), (100, 412), (100, 700)], mph=45, name="B"),
          road([(0, 0), (-100, 200), (-100, 700)], mph=45, name="C"), road([(-300, 412), (100, 412), (400, 412)], name="D")]
  _, speed, *_ = drive(world(tmp_path, fork, {(100, 400): STOPS | {"direction": "forward"}}), end=(0, -20))
  assert speed.max() == 0
