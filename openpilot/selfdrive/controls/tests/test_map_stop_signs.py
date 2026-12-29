"""Stop signs on the map: the car is slow when it gets there, with cruise alone, and a sign that isn't there costs only that.

The real map code, planner and StalkACC with a simple car on a made-up road. Not a real car."""
import os
import shutil
import tempfile
import time
from types import SimpleNamespace

import numpy as np

from opendbc.car.tesla.preap.stalk_acc import DECEL_SET, StalkACC
from openpilot.cereal import messaging
from openpilot.common.params import Params
from openpilot.common.realtime import DT_MDL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.lib.model_stop import FIRST_SIGN_TIME, ModelStop
from openpilot.selfdrive.controls.lib.slower_reason import Reason
from openpilot.selfdrive.controls.tests.test_stalk_following_calm import MPH, T, inputs, model_and_radar, preap_params
from openpilot.selfdrive.speedlimit.hold import Driver
from openpilot.selfdrive.speedlimit.matcher import SpeedLimit
from openpilot.selfdrive.speedlimit.osm_pbf import Extract
from openpilot.selfdrive.speedlimit.speedlimitd import signs_ahead
from openpilot.selfdrive.speedlimit.tests.make_extract import extract
from openpilot.selfdrive.speedlimit.tests.test_speed_limit_map import at, road
from openpilot.selfdrive.speedlimit.tests.test_tiles import put_tiles
from openpilot.selfdrive.speedlimit.tile_map import TileMap
from openpilot.selfdrive.speedlimit.tiles import SIGNS_TILE, file_name, pack_signs, split, split_signs, tile_hash

SIGNS = "NAPMapStopSigns"
SIGN = -12.0  # m north of the crossing
ROADS = [road([(0, -3000), (0, SIGN), (0, 0), (0, 3000)], name="N"), road([(-300, 0), (0, 0), (300, 0)], name="E")]


class Messages(dict):
  def __init__(self, values, limit, age):
    super().__init__(values | {'speedLimitMap': limit})
    self.recv_time, self.valid = {'speedLimitMap': time.monotonic() - age}, {'speedLimitMap': True}


class TestMapStopSigns(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    cls.folders = {}
    for name, tags in (("stop", {"highway": "stop", "direction": "forward"}), ("light", {"highway": "traffic_signals"}), ("nothing", {})):
      folder = cls.folders[name] = tempfile.mkdtemp()
      path = os.path.join(folder, "x.osm.pbf")
      with open(path, "wb") as f:
        f.write(extract(ROADS, signs={at(0, SIGN): tags}))
      with Extract(path) as e:
        put_tiles(folder, split(e.roads(needs_unit=True, signs=True)))
        for place, part in split_signs(e.signs).items():
          packed = pack_signs(part)
          with open(os.path.join(folder, file_name(place, tile_hash(packed).hex(), "20261201", SIGNS_TILE)), "wb") as f:
            f.write(packed)

  @classmethod
  def tearDownClass(cls):
    for folder in cls.folders.values():
      shutil.rmtree(folder)
    super().tearDownClass()

  def _drive(self, what="stop", v0=45.0, seconds=140, start=-1000.0, on=True, stiffness=0.3, sees_at=None, gas=lambda y: False, age=0.0):
    """sees_at: m before the sign where the camera sees it. Arrays of place (m), speed, set speed (mph) and what is said."""
    params = Params()
    params.put_bool(SIGNS, on, block=True)
    params.put_bool("NAPWhySlower", True, block=True)
    planner, acc = LongitudinalPlanner(preap_params(), init_v=v0 * MPH), StalkACC()
    limit, rng = SpeedLimit([], TileMap(self.folders[what])), np.random.default_rng(0)
    y, v, a, set_speed, cruise, switch, out = start, v0 * MPH, 0.0, v0, True, None, []
    msg = messaging.new_message('speedLimitMap').speedLimitMap
    self.alarms, self.cancels, self.reasons = [], [], set()
    for i in range(round(seconds * 100)):
      pressed = gas(y)
      if i % 50 == 0:
        lon, lat = at(rng.normal() * 2, y + rng.normal() * 3)
        fix = SimpleNamespace(longitude=lon, latitude=lat, bearingDeg=0.0, speed=v, horizontalAccuracy=3.0, verticalAccuracy=0.0)
        limit.update(i / 100, fix, v, signs=on)
        msg = messaging.new_message('speedLimitMap').speedLimitMap
        for k, value in signs_ahead(limit, Driver(v_ego=v, gas=pressed, maximum=v0 * MPH, stalk=None)).items():
          setattr(msg, k, value)
      if i % 5 == 0:
        model, radar = model_and_radar(v, 0, 0, present=False)
        if sees_at is not None and 0 < SIGN - y < sees_at:
          stop = max(SIGN - y, 0.5)
          model.velocity.x = np.maximum(v - v * v / (2 * stop) * T, 0).tolist()
          model.action.desiredAcceleration = float(-v * v / (2 * stop))
        values = inputs(model, radar, v, a, v_max=v0 * MPH)
        values["carState"].gasPressed = pressed
        planner.update(Messages(values, msg, age))
        self.reasons.add(planner.slower.reason)
      button = acc.update(frame=i, active=True, accel=float(planner.output_a_target), v_ego_units=v / MPH,
                          set_speed_units=set_speed, max_speed_units=v0, speed_units="MPH",
                          di_cruise_state="ENABLED" if cruise else "STANDBY", gas_pressed=pressed, brake_pressed=False, a_ego=a)
      if button is not None:
        set_speed = max(18.0, set_speed + (-1 if button == DECEL_SET else 1))
      if acc.brake_now or acc.brake_soon:
        self.alarms.append(y)
      if acc.cancel_request:
        self.cancels.append(y)
        switch = (i + 15, False)
      if acc.resume_request:
        switch = (i + 20, True)
      if switch and i == switch[0]:
        cruise, set_speed = switch[1], float(round(v / MPH))
      full = -min(50e3 / (2200 * max(v, 1.0)), 1.6) - 0.1
      target = 1.0 if pressed else float(np.clip(stiffness * (set_speed - v / MPH), max(-1.2, full), 0.65)) if cruise else full
      a += (target - a) * 0.01 / 0.7
      v = max(v + a * 0.01, 0.0)
      y += v * 0.01
      out.append((y, v / MPH, set_speed, planner.say_map_stop))
    return np.array(out).T

  def test_slow_at_the_sign_and_back_up_behind_it(self):
    for v0 in (30.0, 45.0, 60.0):
      for stiffness in (0.1, 0.3, 0.5):
        with self.subTest(v0=v0, stiffness=stiffness):
          y, v, _, said = self._drive(v0=v0, stiffness=stiffness)
          at_sign = v[np.searchsorted(y, SIGN)]
          assert 17 < at_sign < (21 if stiffness > 0.1 else 30), at_sign  # a car whose cruise answers softly is still slowing
          assert y[np.flatnonzero(v < v0 - 2)[0]] > SIGN - 9.5 * v0  # and not from too far away: from 45 mph less than 430 m before
          assert abs(v[-1] - v0) < 2                      # a sign that isn't there costs a slow moment, and never cruise
          assert not self.alarms and not self.cancels
          assert Reason.stop in self.reasons and Reason.limit not in self.reasons
          where = y[said > 0]
          assert SIGN - 80 < where.min() < SIGN - 30 and where.max() < SIGN + 15
          assert np.count_nonzero(np.diff(said) > 0) == 1

  def test_the_camera_goes_first(self):
    y, v, _, said = self._drive(sees_at=70.0)
    assert not said[y > SIGN - 60].any()                  # it slows for what it sees, and has its own words and alarm
    assert v.min() < 5 and self.cancels

  def test_off_or_nothing_on_the_map_is_as_before(self):
    for kw in ({"on": False}, {"what": "nothing"}, {"what": "light"}, {"age": 3.0}):  # the last: speedlimitd is silent
      with self.subTest(**kw):
        y, v, set_speed, said = self._drive(seconds=60, **kw)
        assert set_speed.min() == 45 and not said.any() and y[-1] > 100

  def test_a_foot_on_the_accelerator_goes_over_it(self):
    y, v, _, said = self._drive(gas=lambda y: SIGN - 110 < y < SIGN - 30, v0=40.0)
    assert v[np.searchsorted(y, SIGN - 110)] < 32 and v[np.searchsorted(y, SIGN)] > 31 and not said.any()

  def test_a_light_makes_the_first_sign_of_a_stop_last(self):
    """It slows nothing by itself: the camera has to see a reason, for as long as the car slows."""
    for light in (False, True):
      stop = ModelStop(DT_MDL)
      seen = [stop.update_first_sign(True, light) for _ in range(round(2 * FIRST_SIGN_TIME / DT_MDL))]
      assert seen[-1] == light and seen[round(FIRST_SIGN_TIME / 2 / DT_MDL)]
      gone = [stop.update_first_sign(False, light) for _ in range(round(2 / DT_MDL))]
      assert not gone[-1] and not any(ModelStop(DT_MDL).update_first_sign(False, light) for _ in range(50))
