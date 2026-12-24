"""Lane changes on the signal alone, and turns steered by the car, go on only after their warning is accepted."""
import time
import unittest
from unittest import mock

import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import DEFAULTS, NAPParamKeys
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings.nap import NAPLayout
from openpilot.selfdrive.ui.layouts.settings.nap_content import LANE_CHANGE_WARNING, LANE_CHANGE_WARNING_WHY, TURN_WARNING, TURN_WARNING_WHY
from openpilot.selfdrive.ui.mici.layouts.settings.nap import LaneChangeControl, LaneChangeDelayButton, RedWarning, TurnControl
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.driving_feel import HoldStepperAction
from openpilot.system.ui.lib.application import MousePos, gui_app
from openpilot.system.ui.widgets import DialogResult

KEY, TURN_KEY = NAPParamKeys.SIGNAL_LANE_CHANGE, NAPParamKeys.TURN_STEERING


class TestLaneChangeWarning(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_off_by_default(self):
    for key in (KEY, TURN_KEY):
      assert Params().get(key, return_default=True) in (None, False) and DEFAULTS[key] is False

  def test_comma_4(self):
    params, tap = Params(), MousePos(0, 0)
    for cls, key, text, why in ((LaneChangeControl, KEY, LANE_CHANGE_WARNING, LANE_CHANGE_WARNING_WHY),
                                (TurnControl, TURN_KEY, TURN_WARNING, TURN_WARNING_WHY)):
      with self.subTest(key), mock.patch.object(gui_app, "push_widget") as push:
        control = cls()
        control._handle_mouse_release(tap)
        warning = push.call_args.args[0]
        assert isinstance(warning, RedWarning) and (warning._warning.text, warning._why.text) == (text, why)
        assert warning._warning.get_content_height(gui_app.width - 40) <= 82  # all of it fits above the slider
        assert warning._why.get_content_height(gui_app.width - 40) <= 28
        assert not control._checked and not params.get_bool(key)  # shown, not accepted

        warning._slider._on_confirm()
        assert not params.get_bool(key)  # only once the page has closed
        warning._dismiss_callback()
        assert control._checked and params.get_bool(key)

        control._handle_mouse_release(tap)  # off is one tap
        assert not control._checked and not params.get_bool(key) and push.call_count == 1

  def test_3x(self):
    params, layout = Params(), NAPLayout()
    for key, toggle in ((KEY, layout._on_lane_change_toggle), (TURN_KEY, layout._on_turn_toggle)):
      action = layout._toggle_map[key].action_item
      with self.subTest(key), mock.patch.object(gui_app, "push_widget") as push, mock.patch.object(gui_app, "pop_widget"):
        for result, on in ((DialogResult.CANCEL, False), (DialogResult.CONFIRM, True)):
          action.set_state(True)
          toggle(True)
          assert not action.get_state() and not params.get_bool(key)
          push.call_args.args[0]._callback(result)
          assert action.get_state() == on == params.get_bool(key)
        toggle(False)
        assert not params.get_bool(key) and push.call_count == 2

        params.put_bool(key, True, block=True)
        layout._reset_all_to_defaults()
        deadline = time.monotonic() + 5  # these writes are not blocking
        while params.get_bool(key) and time.monotonic() < deadline:
          time.sleep(0.01)
        assert not params.get_bool(key)

  def test_delay_on_both_screens(self):
    delay, params = NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY, Params()
    with mock.patch.object(ui_state, "params", params):  # made before the test's own params folder
      button = LaneChangeDelayButton()
      options, idx = button._get_options()
      assert options == [t / 10 for t in range(51)] and options[idx] == 1.5 and button.value == "1.5 s"
      for seconds in options:
        button._set_delay(seconds)
        button.refresh()
        assert params.get(delay) == round(seconds * 10) and button.value == f"{seconds:.1f} s"

    layout = NAPLayout()
    layout._refresh_driving_feel()
    stepper = layout._lane_change_delay_stepper
    assert stepper.get_value() == 50

  def test_holding_an_arrow_keeps_stepping(self):
    values = []
    stepper = HoldStepperAction(value=15, min_value=0, max_value=50, step=1, label_fn=str, callback=values.append)
    stepper.set_rect(rl.Rectangle(0, 0, stepper.rect.width, 170))
    right = MousePos(stepper.rect.width - 60, 85)
    pressed = mock.patch.object(HoldStepperAction, "is_pressed", new_callable=mock.PropertyMock, return_value=True)
    with mock.patch("openpilot.selfdrive.ui.widgets.driving_feel.time.monotonic") as now, pressed:
      now.return_value = 0.0
      stepper._handle_mouse_press(right)
      stepper._handle_mouse_release(right)
      assert values == [16]  # a tap is one step
      stepper._handle_mouse_press(right)
      for ms in range(0, 6000, 20):
        now.return_value = ms / 1000
        stepper._update_state()
        if ms == 480:
          assert values == [16]
      assert values == list(range(16, 51))
      stepper._handle_mouse_release(right)
      assert values[-1] == 50


if __name__ == "__main__":
  unittest.main()
