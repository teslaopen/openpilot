"""Which way the road goes on, and what a curve in it asks for. The roads are made up."""
import numpy as np
import pytest

from openpilot.common.constants import CV
from openpilot.selfdrive.speedlimit.matcher import SpeedLimit
from openpilot.selfdrive.speedlimit.road_ahead import CURVE_G, SLOWEST, TIGHTEST, RoadAhead, curve_faster, curves, follow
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


def bend(radius, degrees=80, step=12, after=()):
  """Points in m: a straight, a bend and what comes after it, as (radius, degrees), and a straight."""
  at, course, points = np.array([0.0, 400.0]), 0.0, [(0.0, 0.0), (0.0, 400.0)]
  for r, d in ((radius, degrees), *after):
    n = max(2, round(r * np.radians(d) / step))
    for _ in range(n):
      course += np.radians(d) / n
      at = at + 2 * r * np.sin(np.radians(d) / n / 2) * np.array([np.sin(course - np.radians(d) / n / 2), np.cos(course - np.radians(d) / n / 2)])
      points.append(tuple(at))
  return np.array([*points, at + 500 * np.array([np.sin(course), np.cos(course)])])


def slowest(points, faster=1.0):
  return min(v for _, v, _ in curves(points, np.full(len(points), CURVE_G[1]), faster))


def test_the_drivers_extra_speed_is_the_same_share_everywhere():
  for radius in (40, 70, 150):
    points = bend(radius)
    for percent in (0, 5, 10, 20):
      assert slowest(points, curve_faster(percent, CURVE_G[1])) == pytest.approx(slowest(points) * (1 + percent / 100))


def test_the_extra_speed_ends_where_steering_can_t_follow():
  for curve_g in CURVE_G:
    push = [curve_g * curve_faster(percent, curve_g) ** 2 for percent in range(0, 35, 5)]
    assert push[0] == curve_g and push == sorted(push) and push[-1] <= TIGHTEST + 1e-6
  assert curve_faster(20, CURVE_G[1]) == pytest.approx(1.2) and curve_faster(30, CURVE_G[2]) == pytest.approx(1.3)  # and up to there it counts in full
  assert curve_faster(-10, 2.5) == 1.0 and curve_faster(500, 1.0) == 1.3


def test_no_extra_speed_in_a_hairpin():
  assert slowest(bend(12, 170, step=6), 1.3) == SLOWEST  # cruise can go no slower


def test_the_gentle_way_out_of_a_corner_doesn_t_count_as_the_corner():
  points = bend(30, 90, step=10, after=((400, 25),))
  found = curves(points, np.full(len(points), CURVE_G[1]))
  corner_ends = 400 + 30 * np.radians(90)
  assert min(v for d, v, _ in found if d < corner_ends + 1) < 10.5
  assert all(v > 18 for d, v, _ in found if d > corner_ends + 40)


def test_lets_go_as_the_bend_ends_but_only_of_a_car_that_slowed_down(tmp_path):
  way = [tuple(p) for p in bend(50, 80)]
  end = 400 + 50 * np.radians(80)
  road_map = make_map(tmp_path, [road(way, mph=55, name="A")])
  far = np.r_[0, np.cumsum(np.hypot(*np.diff(way, axis=0).T))]
  for v, lets_go in ((11.0, True), (15.0, False)):
    d = Drive([road_map])
    ahead: RoadAhead = d.limit.ahead
    held = {}
    for at in np.arange(200, end + 60, v / 2):
      k = min(int(np.searchsorted(far, at, side='right')) - 1, len(way) - 2)
      step = np.subtract(way[k + 1], way[k])
      lon_lat = np.add(way[k], step * (at - far[k]) / np.hypot(*step))
      update = d.limit.update
      d.limit.update = lambda now, fix, go=update, v=v: go(now, fix, v, CURVE_G[1])
      d.fix(*lon_lat, float(np.degrees(np.arctan2(*step))), speed=v)
      d.limit.update = update
      held[at - end] = any(a.curve for a in ahead.ahead)
    assert all(h for x, h in held.items() if -200 < x < -25) and not any(h for x, h in held.items() if x > 15)
    assert any(not h for x, h in held.items() if -16 < x < -2) == lets_go
