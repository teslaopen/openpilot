"""Corner steering: the wheel is asked for more or less when the motion sensor says that the car turns wrong."""
import math
import unittest

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.realtime import DT_CTRL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.corner_steering import MAX_CHANGE, PER_SECOND, CornerSteering, read_corner_steering
from openpilot.selfdrive.controls.tests.test_preap_gears import SM, _controls
from opendbc.car.structs import car
from opendbc.car.tesla.preap.nap_params import NAPParamKeys

V = 20.0


class Drive:
  """A car that turns `turns` times what its wheel says. The wheel follows the request, the car follows the wheel, both a little late."""
  def __init__(self, turns=1.0, on=True, offset=0.0, v=V):
    self.c, self.turns, self.offset, self.v = CornerSteering(), turns, offset, v
    self.c.on = on
    self.wheel = self.real = 0.0
    self.n = 0

  def run(self, seconds, lat_accel=0.0, sensor=True, turns=None, yaw=None):
    want, asked = lat_accel / self.v ** 2, []
    for _ in range(round(seconds / DT_CTRL)):
      self.n += 1
      feel = self.real * self.v if yaw is None else yaw
      asked.append(self.c.update(self.n % 5 == 0, sensor, feel, self.wheel + self.offset, self.v, want))
      self.wheel += (asked[-1] - self.wheel) * DT_CTRL / 0.1
      self.real += (self.wheel * (self.turns if turns is None else turns) - self.real) * DT_CTRL / 0.1
    return asked

  def bends(self, n=6, lat_accel=2.0):
    for i in range(n):
      self.run(3)
      self.run(6, lat_accel * (-1) ** i)
    return self


class TestCornerSteering(unittest.TestCase):
  def test_makes_up_for_the_car(self):
    for turns in (0.88, 0.93, 1.0, 1.07, 1.15):
      d = Drive(turns).bends()
      d.run(6, 2.0)
      self.assertAlmostEqual(d.real * V ** 2, 2.0, delta=0.05, msg=str(turns))
      self.assertAlmostEqual(d.c.turns, turns, delta=0.02)

  def test_most_of_it_after_two_corners(self):
    d = Drive(1.10).bends(2)
    assert d.c.turns > 1.07

  def test_a_right_car_is_left_alone(self):
    d = Drive(1.0).bends()
    self.assertAlmostEqual(d.c.scale, 1.0, delta=0.005)

  def test_off_changes_nothing_but_measures(self):
    d = Drive(1.10, on=False).bends()
    assert set(d.run(5, 2.0)) == {2.0 / V ** 2} and d.c.scale == 1.0
    self.assertAlmostEqual(d.c.turns, 1.10, delta=0.02)

  def test_never_more_than_15_percent_and_slowly(self):
    for turns in (0.7, 1.3):
      d = Drive(turns).bends(12)
      for x in d.run(5, 2.0):
        assert abs(x * V ** 2 / 2.0 - 1.0) <= MAX_CHANGE + 1e-6
      d.c.on = False
      before = d.c.scale
      d.run(1.0, 2.0)
      assert abs(d.c.scale - before) <= PER_SECOND + 1e-6
      d.run(10, 2.0)
      assert d.c.scale == 1.0

  def test_wheel_offset_is_not_the_ratio(self):
    for offset in (-0.001, 0.001):  # 0.4 m/s^2 at this speed, more than a wheel that is a degree off
      self.assertAlmostEqual(Drive(1.0, offset=offset).bends().c.turns, 1.0, delta=0.02)

  def test_a_sliding_car_teaches_nothing(self):
    d = Drive(1.0).bends()
    d.run(5, 2.0, turns=0.4)
    self.assertAlmostEqual(d.c.turns, 1.0, delta=0.05)

  def test_without_the_sensor_it_fades_away(self):
    d = Drive(1.10).bends()
    assert d.c.scale < 0.93
    d.run(8, 2.0, sensor=False)
    assert d.c.scale == 1.0

  def test_nonsense_from_the_sensor(self):
    d = Drive(1.0).bends()
    for bad in (math.nan, math.inf, -math.inf):
      assert all(math.isfinite(x) for x in d.run(2, 2.0, yaw=bad))
    assert math.isfinite(d.c.turns) and d.c.scale == 1.0 or abs(d.c.scale - 1.0) < 0.01

  def test_not_when_slow(self):
    d = Drive(1.15).bends()
    d.v = 4.0
    assert set(d.run(1, 2.0)) == {2.0 / 16.0}
    learned = d.c.turns
    d.run(20, 2.0, turns=0.8)
    assert d.c.turns == learned


class TestInControlsd(OpenpilotTestCase):
  def test_off_by_default(self):
    params = Params()
    assert not read_corner_steering(params)
    params.put_bool(NAPParamKeys.CORNER_STEERING, True, block=True)
    assert read_corner_steering(params)

  def drive(self, on: bool, calibrated: bool = True, broken: bool = False, turns: float = 1.10):
    params = Params()
    params.put_bool(NAPParamKeys.CORNER_STEERING, on, block=True)
    controls = _controls()
    controls.params = params
    controls.sm = sm = SM(list(controls.sm.data))
    sm.updated = dict.fromkeys(sm, False)
    sm.valid['deviceMotion'] = True
    sm['selfdriveState'] = log.SelfdriveState.new_message(enabled=True, active=True)
    sm['vehicleParameters'] = log.VehicleParameters.new_message(stiffnessFactor=1.0, steerRatio=15.0)
    calib = log.ExtrinsicsCalibration.new_message(rpyCalib=[0.0, 0.0, 0.0], calStatus='calibrated' if calibrated else 'uncalibrated')
    controls.pose_calibrator.feed_extrinsics_calibration(calib)
    if broken:
      controls.corner_steering.update = lambda *a: 1 / 0
    from openpilot.selfdrive.locationd.helpers import Pose
    wheel, angles = 0.0, []
    for n in range(4500):
      sm['carState'] = car.CarState.new_message(gearShifter='drive', vEgo=V, steeringAngleDeg=wheel)
      sm['modelV2'] = log.ModelDataV2.new_message()
      sm['modelV2'].action.desiredCurvature = (2.0 if (n // 600) % 2 else -2.0) / V ** 2
      sm.updated['deviceMotion'] = n % 5 == 0
      if n % 5 == 0:
        dm = log.DeviceMotion.new_message(sensorsOK=True)
        dm.angularVelocityDevice.valid = True
        dm.angularVelocityDevice.z = controls.curvature * V * turns  # to the right is positive, as the wanted curvature
        sm['deviceMotion'] = dm
        controls.calibrated_pose = controls.pose_calibrator.build_calibrated_pose(Pose.from_device_motion(dm))
      CC, _ = controls.state_control()
      wheel += (CC.actuators.steeringAngleDeg - wheel) * DT_CTRL / 0.1
      angles.append(CC.actuators.steeringAngleDeg)
    return angles[-1], controls

  def test_the_wheel_is_asked_for_less(self):
    plain, off = self.drive(False)
    less, on = self.drive(True)
    self.assertAlmostEqual(less / plain, 1 / 1.10, delta=0.02)
    assert abs(off.corner_steering.turns - 1.10) < 0.02 and off.corner_steering.scale == 1.0
    self.assertAlmostEqual(on.desired_curvature, off.desired_curvature)  # what is wanted and logged stays the same
    assert self.drive(True, turns=1.0)[0] / plain > 0.99

  def test_not_without_calibration_and_never_in_the_way(self):
    plain, _ = self.drive(False)
    assert self.drive(True, calibrated=False)[0] == plain
    after, controls = self.drive(True, broken=True)
    assert after == plain and controls.corner_steering is None  # said once, off for this drive


if __name__ == "__main__":
  unittest.main()
