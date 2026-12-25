"""Which way the road goes on, and what a curve in it asks for. The roads are made up."""
import numpy as np
import pytest

from openpilot.common.constants import CV
from openpilot.selfdrive.speedlimit.matcher import SpeedLimit
from openpilot.selfdrive.speedlimit.road_ahead import CURVE_G, SLOWEST, follow
from openpilot.selfdrive.speedlimit.tests.test_speed_limit_map import Drive, make_map, road


def ahead(tmp_path, roads, start=(0, 0), end=(0, 300), curve_g=None, v=25.0):
  """What is ahead at the end of a short drive: [(mph, meters from here, is a curve)]."""
  d = Drive([make_map(tmp_path, roads)])
  update = d.limit.update
  d.limit.update = lambda now, fix: update(now, fix, v, curve_g)
  d.along(start, end, speed=v)
  here = d.limit.here
  assert here is not None and isinstance(d.limit, SpeedLimit)
  return d.limit, here


def corners(limit):
  return [a.speed for a in limit.ahead.ahead if a.curve]


def limits(tmp_path, roads, **kw):
  limit, here = ahead(tmp_path, roads, **kw)
  pieces, choices = follow(here.piece, limit.maps_at(here), 1600)
  passed = [round(p.limit * CV.MS_TO_MPH) for p in pieces]  # a long way is in several pieces
  return [mph for i, mph in enumerate(passed) if i == 0 or mph != passed[i - 1]], sorted(round(c.limit * CV.MS_TO_MPH) for c in choices)


def test_follows_its_name_around_a_bend_and_past_crossings(tmp_path):
  roads = [road([(0, 0), (0, 500)], mph=55, name="A"), road([(0, 500), (300, 800)], mph=45, name="A"), road([(0, 500), (0, 900)], mph=25, name="B"),
           road([(-300, 500), (0, 500)], mph=25, name="C")]
  assert limits(tmp_path, roads)[0] == [55, 45]


def test_stops_where_its_name_turns_off_and_another_road_goes_straight_on(tmp_path):
  roads = [road([(0, 0), (0, 500)], mph=55, name="A"), road([(0, 500), (500, 500)], mph=25, name="A"), road([(0, 500), (0, 900)], mph=45, name="B")]
  assert limits(tmp_path, roads) == ([55], [25, 45])


def test_never_into_a_oneway_road_from_its_end(tmp_path):
  roads = [road([(0, 0), (0, 500)], mph=55, name="A"), road([(0, 900), (0, 500)], mph=25, name="B", oneway="yes"),
           road([(0, 500), (400, 700)], mph=45, name="C")]
  assert limits(tmp_path, roads)[0] == [55, 45]


@pytest.mark.parametrize("radius", [40, 90, 200])
def test_speed_for_a_curve(tmp_path, radius):
  a = np.radians(np.linspace(0, 90, 13))
  way = [(0, 0), *zip(radius * (1 - np.cos(a)), 900 + radius * np.sin(a), strict=True), (radius + 1500, 900 + radius)]
  speeds = []
  for curve_g in CURVE_G:
    limit, _ = ahead(tmp_path, [road(way, mph=65, name="A")], curve_g=curve_g)
    slowest = min(corners(limit))
    speeds.append(slowest)
    assert max(SLOWEST, np.sqrt(curve_g * radius) * 0.9) <= slowest <= max(SLOWEST, np.sqrt(curve_g * radius) * 1.2)
  assert speeds == sorted(speeds, reverse=True)


def test_a_road_drawn_by_hand_is_not_a_curve(tmp_path):
  rng = np.random.default_rng(1)
  way = [(float(rng.normal() * 0.8), y) for y in range(0, 2500, 40)]
  limit, _ = ahead(tmp_path, [road(way, mph=55, name="A")], curve_g=CURVE_G[2])
  assert not corners(limit)
  # nor is a lane that begins to the side
  limit, _ = ahead(tmp_path, [road([(0, 0), (0, 800), (4, 830), (4, 2500)], mph=55, name="A")], curve_g=CURVE_G[2])
  assert not corners(limit)
