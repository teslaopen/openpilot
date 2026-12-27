"""Slower before the sign and before a curve: made-up roads, the real map reader, planner and StalkACC, on a simple car. Not a real car."""
from types import SimpleNamespace

import numpy as np
import pytest

from opendbc.car.tesla.preap.stalk_acc import DECEL_SET, StalkACC
from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.tests.test_speed_limit_following import ASSIST, OFFSET, Messages
from openpilot.selfdrive.controls.tests.test_stalk_following_calm import MPH, T, inputs, model_and_radar, preap_params
from openpilot.selfdrive.speedlimit import PARAM_CURVES, PARAM_CURVE_STRENGTH
from openpilot.selfdrive.speedlimit.hold import Driver, Hold
from openpilot.selfdrive.speedlimit.matcher import SpeedLimit
from openpilot.selfdrive.speedlimit.road_ahead import CURVE_G, TIGHTEST, curve_faster
from openpilot.selfdrive.speedlimit.speedlimitd import slowed
from openpilot.selfdrive.speedlimit.tests.test_speed_limit_map import at, make_map, road

GPS_LATE = 0.3  # s


def arc(radius, degrees, step=15.0, straight=1500.0):
  """A straight road north, a curve to the right, and a straight road on."""
  n = max(2, round(radius * np.radians(degrees) / step))
  a = np.radians(np.linspace(0, degrees, n + 1))
  curve = np.stack([radius * (1 - np.cos(a)), straight + radius * np.sin(a)], axis=1)
  end = curve[-1] + 1500 * np.array([np.sin(a[-1]), np.cos(a[-1])])
  return np.vstack([[0, 0], curve, end])


def drive(tmp_path, roads, way, seconds, v0, maximum=75.0, offset=0, stiffness=0.3, curves=False, lost=(0, 0),
          lag=0.7, most=0.65, reads_more=0.0, radius=None, faster=0, strength=1):
  """Along the points of way, in m. Per 0.01 s: m along it, mph, set speed, request in m/s^2, and what the message says.
  reads_more: mph that the car's own speedometer, which its cruise goes by, reads above the wheels.
  radius: of the one bend, from 1500 m on and 80 degrees long, for what the camera model sees of it. faster: percent, the driver's extra for curves."""
  way = np.asarray(way, dtype=float)
  far = np.r_[0, np.cumsum(np.hypot(*np.diff(way, axis=0).T))]
  with OpenpilotPrefix():
    params = Params()
    params.put_bool(ASSIST, True, block=True)
    params.put(OFFSET, offset, block=True)
    params.put_bool(PARAM_CURVES, curves, block=True)
    params.put(PARAM_CURVE_STRENGTH, strength, block=True)
    planner, acc, hold = LongitudinalPlanner(preap_params(), init_v=v0 * MPH), StalkACC(), Hold()
    limit = SpeedLimit([make_map(tmp_path, roads)])
    v, a, s, set_speed, by, why, out = v0 * MPH, 0.0, 0.0, float(round(v0 + reads_more)), 0.0, {}, []
    trouble = []
    for i in range(round(seconds * 100)):
      if i % 50 == 0:
        x, y = (float(np.interp(s - GPS_LATE * v, far, way[:, k])) for k in (0, 1))
        k = min(int(np.searchsorted(far, s - GPS_LATE * v, side='right')) - 1, len(way) - 2) if s > GPS_LATE * v else 0
        lon, lat = at(x, y)
        fix = SimpleNamespace(longitude=lon, latitude=lat, bearingDeg=float(np.degrees(np.arctan2(*(way[k + 1] - way[k])))), speed=v,
                              horizontalAccuracy=2.0, verticalAccuracy=0.0)
        limit.update(100 + i / 100, None if lost[0] <= s < lost[1] else fix, v, CURVE_G[strength] if curves else None, curve_faster(faster, CURVE_G[strength]))
        _, speed = hold.update(limit.status, limit.limit, True, offset * MPH, Driver(v, False, maximum * MPH))
        by, why = slowed(speed, offset * MPH, maximum * MPH, limit)
      if i % 5 == 0:
        model, radar = model_and_radar(v, 0, 0, present=False)
        if radius is not None:
          model.orientationRate.z = [float(v / radius * (1500 <= s + v * t < 1500 + radius * np.radians(80))) for t in T]
        planner.update(Messages(inputs(model, radar, v, a, v_max=maximum * MPH), by))
      button = acc.update(frame=i, active=True, accel=float(planner.output_a_target), v_ego_units=v / MPH, set_speed_units=set_speed,
                          max_speed_units=maximum, speed_units="MPH", di_cruise_state="ENABLED", gas_pressed=False, brake_pressed=False, a_ego=a)
      if button is not None:
        set_speed += -1 if button == DECEL_SET else 1
      if acc.brake_now or acc.brake_soon or acc.cancel_request:
        trouble.append(i)
      full = -min(50e3 / (2200 * max(v, 1.0)), 1.6) - 0.1
      a += (float(np.clip(stiffness * (set_speed - reads_more - v / MPH), max(-1.2, full), most)) - a) * 0.01 / lag
      v = max(v + a * 0.01, 0.0)
      s += v * 0.01
      out.append((s, v / MPH, set_speed, float(planner.output_a_target), why.get('aheadSpeed', 0) / MPH))
    assert not trouble  # no brake alarm, and cruise stays on, for a mere sign
    return np.array(out).T


def mph_at(run, place):
  return float(np.interp(place, run[0], run[1]))


STRAIGHT_ON = [(0, 0), (0, 5000)]


def zones(before, after):
  return [road([(0, 0), (0, 2500)], mph=before, name="A"), road([(0, 2500), (0, 5000)], mph=after, name="A")]


@pytest.mark.parametrize("before,after,stiffness", [(55, 25, 0.2), (55, 25, 0.5), (75, 45, 0.3), (45, 35, 0.3), (35, 20, 0.3)])
def test_at_the_sign_the_car_has_the_new_limit(tmp_path, before, after, stiffness):
  run = drive(tmp_path, zones(before, after), STRAIGHT_ON, int(2500 / (before * MPH)) + 45, before, stiffness=stiffness)
  assert mph_at(run, 1400) == pytest.approx(before, abs=1.5)  # not from far away
  assert after - 2 <= mph_at(run, 2500) <= after + 1.5
  past = run[1][run[0] > 2550]
  assert after - 2.5 <= past.min() and past.max() <= after + 1.5
  assert run[3].min() >= -0.51  # as gentle as any other limit


def test_the_offset_counts_ahead_too(tmp_path):
  run = drive(tmp_path, zones(55, 25), STRAIGHT_ON, 120, 60, offset=5)
  assert mph_at(run, 1500) == pytest.approx(60, abs=1.5) and mph_at(run, 2500) == pytest.approx(30, abs=1.5)


def test_without_gps_on_the_way_down_it_goes_on_slowing(tmp_path):
  run = drive(tmp_path, zones(55, 25), STRAIGHT_ON, 110, 55, lost=(2150, 2400))
  assert mph_at(run, 2500) <= 27.5
  down = run[1][(run[0] > 2150) & (run[0] < 2500)]
  assert np.all(np.diff(down) < 0.02)  # and never back up on the way


def test_a_higher_limit_waits_for_its_sign(tmp_path):
  run = drive(tmp_path, zones(35, 55), STRAIGHT_ON, 180, 35)
  assert run[1][(run[0] > 1000) & (run[0] < 2500)].max() < 36.5 and run[1][-1] > 53


def test_roads_the_car_passes_don_t_slow_it(tmp_path):
  roads = [road([(0, 0), (0, 3000)], mph=55, name="A"), road([(-500, 1500), (0, 1500), (500, 1500)], mph=25, name="B"),
           road([(0, 2000), (300, 2300)], mph=25, name="C")]
  run = drive(tmp_path, roads, [(0, 0), (0, 3000)], 100, 55)
  assert run[1].min() > 53 and run[4].max() == 0


def test_where_the_way_forks_the_higher_limit_until_it_is_clear(tmp_path):
  roads = [road([(0, 0), (0, 2000)], mph=55, name="A"), road([(0, 2000), (1000, 2000)], mph=25, name="B"), road([(0, 2000), (-1000, 2000)], mph=35, name="C")]
  run = drive(tmp_path, roads, [(0, 0), (0, 2000), (1000, 2000)], 130, 55)
  assert mph_at(run, 2000) == pytest.approx(35, abs=2) and mph_at(run, 2350) == pytest.approx(25, abs=2)


@pytest.mark.parametrize("radius", [50, 110])
def test_slow_enough_for_a_corner_and_then_on(tmp_path, radius):
  way = arc(radius, 80)
  run = drive(tmp_path, [road([tuple(p) for p in way], mph=55, name="A")], way, 120, 55, curves=True)
  end = 1500 + radius * np.radians(80)
  inside = run[1][(run[0] > 1500) & (run[0] < end)]
  right = np.sqrt(CURVE_G[1] * radius) / MPH
  assert right - 5 <= inside.min() and inside.max() <= right + 1.5
  assert np.interp(end - 20, run[0], run[4]) > 0  # to its end, not only while much of it is left
  assert mph_at(run, 900) == pytest.approx(55, abs=1.5) and run[1][-1] > 53
  assert run[3].min() >= -0.51


def corner(tmp_path, radius, **kw):
  """(the run, m where the corner ends)"""
  way = arc(radius, 80)
  run = drive(tmp_path, [road([tuple(p) for p in way], mph=55, name="A")], way, 120, 55, curves=True, radius=radius, **kw)
  return run, 1500 + radius * np.radians(80)


@pytest.mark.parametrize("radius,back_at_45", [(50, 16), (110, 6.5)])
def test_back_to_speed_as_soon_as_the_corner_ends(tmp_path, radius, back_at_45):
  run, end = corner(tmp_path, radius)
  i = int(np.searchsorted(run[0], end))
  assert run[4][i + 50] == 0  # half a second after its end nothing holds the car back
  assert np.argmax(run[1][i:] >= 45) / 100 < back_at_45  # 17.2 and 7.2 s before 2026-12-27


@pytest.mark.parametrize("stiffness,lag", [(0.3, 0.7), (0.8, 0.3), (1.2, 0.3)])
def test_not_too_fast_at_the_end_of_the_corner(tmp_path, stiffness, lag):
  run, end = corner(tmp_path, 50, stiffness=stiffness, lag=lag, most=1.2)
  inside = run[1][(run[0] > 1500) & (run[0] < end)] * MPH
  assert inside.max() ** 2 / 50 < 2.8  # also for a car that pulls sooner and harder than ours was seen to


@pytest.mark.parametrize("radius", [50, 110])
def test_the_extra_speed_for_corners(tmp_path, radius):
  end = 1500 + radius * np.radians(80)
  fastest = [np.where((run[0] > 1500) & (run[0] < end), run[1], 0).max() for run, _ in (corner(tmp_path, radius, faster=f) for f in (0, 10, 30))]
  assert fastest[1] == pytest.approx(1.1 * fastest[0], rel=0.05)
  assert (fastest[2] * MPH) ** 2 / radius < TIGHTEST  # the most there is, and the camera slows the car as before


def test_corners_only_with_curve_speed_on(tmp_path):
  way = arc(50, 80)
  run = drive(tmp_path, [road([tuple(p) for p in way], mph=55, name="A")], way, 60, 55)
  assert run[1].min() > 53 and run[4].max() == 0


@pytest.mark.parametrize("reads_more", [0, 1, 2])
@pytest.mark.parametrize("stiffness, lag", [(0.3, 0.7), (0.5, 0.3), (0.8, 0.3), (1.2, 0.3), (1.2, 0.7)])
def test_no_surging_just_under_the_limit(tmp_path, stiffness, lag, reads_more):
  # A video of 2026-12-25: 58 mph at a limit of 60, 0.8 m/s^2 up for a second and then as quickly back. A car that answers one
  # tap that hard was told to slow down again before it had reached the limit: up and down, every 5 s.
  run = drive(tmp_path, zones(60, 60), STRAIGHT_ON, 90, 55, maximum=65, stiffness=stiffness, lag=lag, most=1.2, reads_more=reads_more)
  late = run[:, -6000:]
  assert (np.diff(late[2]) != 0).sum() <= 1  # it goes up to the limit and stays there
  assert 58.4 < late[1].min() and late[1].max() < 61.3
  assert run[1].max() < 62.5  # a stiff cruise passes the limit once, by about what one or two taps do


def test_a_lower_maximum_stays_the_maximum(tmp_path):
  run = drive(tmp_path, zones(55, 45), STRAIGHT_ON, 100, 40, maximum=40)
  assert run[1].max() < 41 and run[2].max() <= 40
