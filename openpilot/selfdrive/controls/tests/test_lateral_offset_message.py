"""Lane position with the message that the car's own model process sends, not a stand-in for it."""
from types import SimpleNamespace

import openpilot.cereal.messaging as messaging
from openpilot.cereal import log
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.lateral_offset import LateralOffsetCorrector, inputs_from_model

X = [0.0, 10.0, 30.0, 60.0]


def model_message(state=log.LaneChangeState.off, edge_std=0.1):
  msg = messaging.new_message('modelV2')
  model = msg.modelV2
  model.laneLines = [{'x': X, 'y': [y] * 4} for y in (-5.4, -1.8, 1.8, 5.4)]
  model.laneLineProbs = [0.9] * 4
  model.laneLineStds = [0.1] * 4
  model.roadEdges = [{'x': X, 'y': [y] * 4} for y in (-2.2, 2.2)]
  model.roadEdgeStds = [edge_std] * 2
  model.position = {'x': X, 'y': [0.0] * 4}
  model.meta.desirePrediction = [0.0] * 8
  model.meta.laneChangeState = state
  return msg.as_reader().modelV2


def car(pressed=False):
  return SimpleNamespace(vEgo=20.0, leftBlinker=False, rightBlinker=False, steeringPressed=pressed)


class TestLateralOffsetMessage(OpenpilotTestCase):
  def test_the_setting_moves_the_car(self):
    corrector = LateralOffsetCorrector(centering_at_zero=False)
    inputs = inputs_from_model(model_message(), car(), 20, True)
    self.assertIsNotNone(inputs)
    for _ in range(1500):
      out = corrector.update(inputs)
    self.assertGreater(out.delta_curvature, 0.0)

  def test_waits_in_a_lane_change(self):
    self.assertFalse(inputs_from_model(model_message(), car(), 20, True).lane_change_active)
    self.assertTrue(inputs_from_model(model_message(log.LaneChangeState.laneChangeStarting), car(), 20, True).lane_change_active)

  def test_hands_on_the_wheel_end_it_at_once(self):
    corrector = LateralOffsetCorrector(centering_at_zero=False)
    for _ in range(1500):
      corrector.update(inputs_from_model(model_message(), car(), 20, True))
    out = corrector.update(inputs_from_model(model_message(), car(pressed=True), 20, True))
    self.assertEqual(out.delta_curvature, 0.0)
