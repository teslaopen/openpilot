import threading
import time

import openpilot.cereal.messaging as messaging
from opendbc.car import gen_empty_fingerprint
from opendbc.car.car_helpers import interfaces
from opendbc.car.ford.values import CAR
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.controlsd import Controls

V_EGO = 25.
STEER_ANGLE = -8.  # deg, right hand curve


class FakeSubMaster:
  def __init__(self, services):
    self.data = {s: getattr(messaging.new_message(s, 0 if s == 'onroadEvents' else None), s) for s in services}
    self.seen = dict.fromkeys(services, True)
    self.valid = dict.fromkeys(services, True) | {'lateralManeuverPlan': False}
    self.updated = dict.fromkeys(services, False)

  def __getitem__(self, s):
    return self.data[s]

  def all_checks(self, services=None):
    return True


class TestControlsd(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    fingerprint = gen_empty_fingerprint()
    fingerprint[2][0x3d6] = 16
    CP = interfaces[CAR.FORD_MAVERICK_MK1_5].get_params(CAR.FORD_MAVERICK_MK1_5, fingerprint, [], False, False, False)
    Params().put("CarParams", CP.to_bytes(), block=True)
    self.controls = Controls()

    sm = self.controls.sm = FakeSubMaster(self.controls.sm.services)
    sm['carState'].vEgo = V_EGO
    sm['carState'].steeringAngleDeg = STEER_ANGLE
    sm['selfdriveState'].enabled = True
    sm['selfdriveState'].active = True
    sm['vehicleParameters'].steerRatio = CP.steerRatio
    sm['vehicleParameters'].stiffnessFactor = 1.
    # what the driving model asks for: hold the curve the car is in
    self.controls.VM.update_params(1., CP.steerRatio)
    sm['modelV2'].action.desiredCurvature = -self.controls.VM.calc_curvature(STEER_ANGLE * 3.14159265 / 180, V_EGO, 0.)

  def test_slow_settings_read_does_not_stall_steering(self):
    release = threading.Event()

    class SlowParams:
      def get(self, *args, **kwargs):
        release.wait(5)
        return 0

    self.controls.params = SlowParams()
    evt = threading.Event()
    t = threading.Thread(target=self.controls.params_thread, args=(evt, ))
    t.start()
    try:
      start = time.monotonic()
      for _ in range(150):  # more than one settings read interval
        CC, _ = self.controls.state_control()
      assert time.monotonic() - start < 2.
      assert CC.latActive
    finally:
      evt.set()
      release.set()
      t.join()

  def test_lane_offset_setting(self):
    self.controls.params.put("DrivingLaneOffsetCm", 20, block=True)
    self.controls.read_lane_offset()
    assert self.controls.lane_offset_cm == 20
    assert not self.controls._lane_offset_param_failed

    # an unreadable setting turns the preference off and says so, and recovers
    params, self.controls.params = self.controls.params, None
    self.controls.read_lane_offset()
    assert self.controls.lane_offset_cm == 0
    assert self.controls._lane_offset_param_failed
    self.controls.params = params
    self.controls.read_lane_offset()
    assert self.controls.lane_offset_cm == 20
    assert not self.controls._lane_offset_param_failed

  def test_restart_while_engaged_in_a_curve(self):
    # the process has just been restarted: openpilot is still engaged and nothing has arrived yet
    sm = self.controls.sm
    sm.seen.update(dict.fromkeys(('vehicleParameters', 'modelV2'), False))
    for _ in range(5):
      CC, _ = self.controls.state_control()
      assert not CC.latActive

    # once the inputs are here it holds the curve instead of unwinding the wheel towards straight
    sm.seen.update(dict.fromkeys(('vehicleParameters', 'modelV2'), True))
    for _ in range(50):
      CC, _ = self.controls.state_control()
      assert CC.latActive
      self.assertAlmostEqual(CC.actuators.steeringAngleDeg, STEER_ANGLE, delta=0.1)
