from types import SimpleNamespace

from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.realtime import DT_CTRL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.signal_pause import SignalPause, read_pause_speed
from openpilot.selfdrive.controls.lib.turn_helper import RESUME_TIME
from openpilot.selfdrive.controls.tests.test_preap_gears import SM, _controls
from opendbc.car.structs import car
from opendbc.car.tesla.preap.nap_params import NAPParamKeys

FLASH = 0.35  # s on, s off


class Corner:
  def __init__(self, max_mph=20):
    self.pause = SignalPause()
    self.pause.max_speed = max_mph * CV.MPH_TO_MS
    self.t = 0.0

  def run(self, seconds, signal=None, mph=10.0, engaged=True, lane_changing=False, pressed=False, curvature=0.0):
    states = set()
    for _ in range(round(seconds / DT_CTRL)):
      lit = self.t % (2 * FLASH) < FLASH
      CS = SimpleNamespace(leftBlinker=lit and signal in ("left", "hazard"), rightBlinker=lit and signal in ("right", "hazard"),
                           vEgo=mph * CV.MPH_TO_MS, steeringPressed=pressed)
      states.add(self.pause.update(engaged, lane_changing, CS, curvature))
      self.t += DT_CTRL
    return states


class TestSignalPause(OpenpilotTestCase):
  def test_off_by_default(self):
    params = Params()
    assert read_pause_speed(params) == 0.0
    assert Corner(max_mph=0).run(5, "left") == {False}
    params.put_bool(NAPParamKeys.SIGNAL_PAUSE, True, block=True)
    self.assertAlmostEqual(read_pause_speed(params), 20 * CV.MPH_TO_MS)
    params.put(NAPParamKeys.SIGNAL_PAUSE_SPEED, 45, block=True)
    self.assertAlmostEqual(read_pause_speed(params), 20 * CV.MPH_TO_MS)
    params.put(NAPParamKeys.SIGNAL_PAUSE_SPEED, 10, block=True)
    self.assertAlmostEqual(read_pause_speed(params), 10 * CV.MPH_TO_MS)
    params.put_bool(NAPParamKeys.TURN_STEERING, True, block=True)  # the signal means something else then
    assert read_pause_speed(params) == 0.0

  def test_a_corner(self):
    for side in ("left", "right"):
      c = Corner()
      assert c.run(3) == {False}
      c.run(2 * FLASH, side)
      assert c.run(5, side) == {True}                                      # through the dark part of each flash
      assert c.run(4, pressed=True, curvature=0.1) == {True}               # the lever sprang back, still turning
      assert c.run(4, curvature=0.1) == {True}                             # let go, not straight yet
      assert c.run(RESUME_TIME - 0.05) == {True}
      assert c.run(0.1) == {True, False} and c.run(5) == {False}

  def test_only_when_slow(self):
    c = Corner()
    assert c.run(3, "left", mph=21) == {False}
    c.run(1, "left", mph=19)
    assert c.run(3, "left", mph=21) == {True}
    assert c.run(3, "left", mph=23) == {True, False} and c.run(3, "left", mph=21) == {False}

  def test_not_for_hazards_or_in_a_lane_change(self):
    assert Corner().run(5, "hazard") == {False}
    c = Corner()
    assert c.run(3, "left", lane_changing=True) == {False}
    assert c.run(3, "left", engaged=False) == {False}

  def test_disengaging_ends_it(self):
    c = Corner()
    c.run(3, "left")
    assert c.run(0.1, "left", engaged=False) == {False}

  def test_switched_off_during_a_corner(self):
    c = Corner()
    c.run(3, "left", curvature=0.1)
    c.pause.max_speed = 0.0
    assert c.run(3, "left", curvature=0.1) == {True}
    assert c.run(3, "left") == {True, False} and c.run(3, "left") == {False}

  def test_controlsd(self):
    for on in (False, True):
      params = Params()
      params.put_bool(NAPParamKeys.SIGNAL_PAUSE, on, block=True)
      controls = _controls()
      controls.params = params
      controls.sm = SM(list(controls.sm.data) if hasattr(controls.sm, 'data') else list(controls.sm))
      sm = controls.sm
      sm['selfdriveState'] = log.SelfdriveState.new_message(enabled=True, active=True)
      sm['vehicleParameters'] = log.VehicleParameters.new_message(stiffnessFactor=1.0, steerRatio=15.0)

      def step(wheel, left, controls=controls, sm=sm):
        sm['carState'] = car.CarState.new_message(gearShifter='drive', vEgo=5.0, steeringAngleDeg=wheel, leftBlinker=left)
        sm['modelV2'] = log.ModelDataV2.new_message()
        sm['modelV2'].action.desiredCurvature = -0.1
        return controls.state_control()[0]

      with self.subTest(on=on):
        CC = step(90.0, True)
        assert CC.latActive == (not on) and CC.preapSignalPaused == on and CC.enabled
        if on:
          assert abs(step(90.0, True).actuators.steeringAngleDeg - 90.0) < 1.0  # follows the wheel meanwhile
          for _ in range(round((RESUME_TIME + 1) / DT_CTRL)):
            CC = step(0.0, False)
          assert CC.latActive and not CC.preapSignalPaused


if __name__ == "__main__":
  import unittest
  unittest.main()
