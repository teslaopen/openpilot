"""The lane position control in the corner of the 3X driving screen."""
import unittest
from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from openpilot.cereal import log, messaging
from openpilot.common.options import MAVERICK
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.onroad.lane_position import LanePositionControl
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

AlertSize = log.SelfdriveState.AlertSize


class FakeParams:
  def __init__(self, value):
    self.value, self.writes = value, []

  def get(self, key, return_default=False):
    assert key == "DrivingLaneOffsetCm"
    return self.value

  def put(self, key, value):
    assert key == "DrivingLaneOffsetCm" and type(value) is int
    self.writes.append(value)


class TestLanePosition(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def control(self, saved=0, fingerprint=MAVERICK, alert_size=AlertSize.none):
    ss = messaging.new_message("selfdriveState").selfdriveState
    ss.alertSize = alert_size
    params = FakeParams(saved)
    for name, value in (("CP", SimpleNamespace(carFingerprint=fingerprint)), ("params", params), ("sm", {"selfdriveState": ss})):
      patch = mock.patch.object(ui_state, name, value)
      patch.start()
      self.addCleanup(patch.stop)
    control = LanePositionControl()
    control.set_rect(control.place(rl.Rectangle(30, 30, 2100, 1020)))
    control.show_event()
    return control, params

  def tap(self, control, where, release=None):
    r = control._rect
    at = {'left': r.x + 60, 'bar': r.x + r.width / 2, 'right': r.x + r.width - 60}
    control._handle_mouse_press(MousePos(at[where], r.y + 60))
    control._handle_mouse_release(MousePos(at[release or where], r.y + 60))

  def test_arrows_step_and_right_is_positive(self):
    control, params = self.control()
    for where in ('right', 'right', 'left', 'left', 'left'):
      self.tap(control, where)
    self.assertEqual(params.writes, [10, 20, 10, 0, -10])

  def test_stops_at_the_limits(self):
    for where, limit in (('right', 60), ('left', -60)):
      control, params = self.control()
      for _ in range(9):
        self.tap(control, where)
      self.assertEqual((params.writes[-1], len(params.writes)), (limit, 6))

  def test_bar_centres(self):
    control, params = self.control(saved=-40)
    self.tap(control, 'bar')
    self.tap(control, 'bar')
    self.assertEqual(params.writes, [0])

  def test_sliding_off_is_not_a_tap(self):
    control, params = self.control(saved=20)
    self.tap(control, 'right', release='left')
    self.tap(control, 'left', release='bar')
    self.assertEqual(params.writes, [])

  def test_road_view_leaves_its_touches_alone(self):
    control, _ = self.control()
    r = control._rect
    self.assertTrue(control.owns_touch(MousePos(r.x + 60, r.y + 60)))
    self.assertTrue(control.owns_touch(MousePos(r.x - 20, r.y + r.height + 20)))  # near miss
    self.assertFalse(control.owns_touch(MousePos(r.x - 200, r.y + 60)))

  def test_hidden_when_it_would_do_nothing(self):
    for kwargs in ({'fingerprint': 'TESLA_MODEL_3'}, {'alert_size': AlertSize.full}):
      control, _ = self.control(**kwargs)
      self.assertFalse(control.is_visible)
      self.assertFalse(control.owns_touch(MousePos(control._rect.x + 60, control._rect.y + 60)))

  def test_bad_saved_value(self):
    for saved, shown in ((None, 0), (37, 40), (999, 60)):
      self.assertEqual(self.control(saved=saved)[0]._offset_cm, shown)

  def test_says_when_it_can_apply(self):
    control, _ = self.control(saved=20)
    sm = {name: getattr(messaging.new_message(name), name) for name in ("carState", "carControl", "controlsState", "modelV2")}
    sm["carState"].vEgo, sm["carControl"].latActive, sm["modelV2"].laneLineProbs = 25., True, [.9] * 4
    with mock.patch.object(ui_state, "sm", sm):
      assert control._is_applying()
      sm["carState"].leftBlinker = True
      assert not control._is_applying()
      sm["carState"].leftBlinker, sm["controlsState"].laneOffsetUnavailable = False, True
      assert not control._is_applying()


if __name__ == "__main__":
  unittest.main()
