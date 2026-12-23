"""Lane changes go on only after the crash warning is accepted, on both screens."""
import time
import unittest
from unittest import mock

import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import NAPParamKeys
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings.nap import NAPLayout
from openpilot.selfdrive.ui.layouts.settings.nap_content import LANE_CHANGE_WARNING
from openpilot.selfdrive.ui.mici.layouts.settings.nap import LaneChangeControl, LaneChangeWarning
from openpilot.system.ui.lib.application import MousePos, gui_app
from openpilot.system.ui.widgets import DialogResult

KEY = NAPParamKeys.SIGNAL_LANE_CHANGE


class TestLaneChangeWarning(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_comma_4(self):
    params, tap = Params(), MousePos(0, 0)
    with mock.patch.object(gui_app, "push_widget") as push:
      control = LaneChangeControl()
      control._handle_mouse_release(tap)
      warning = push.call_args.args[0]
      assert isinstance(warning, LaneChangeWarning) and warning._warning.text == LANE_CHANGE_WARNING
      assert warning._warning.get_content_height(gui_app.width - 40) <= 82  # all of it fits above the slider
      assert not control._checked and not params.get_bool(KEY)  # shown, not accepted

      warning._slider._on_confirm()
      assert not params.get_bool(KEY)  # only once the page has closed
      warning._dismiss_callback()
      assert control._checked and params.get_bool(KEY)

      control._handle_mouse_release(tap)  # off is one tap
      assert not control._checked and not params.get_bool(KEY) and push.call_count == 1

  def test_3x(self):
    params, layout = Params(), NAPLayout()
    action = layout._lane_change_item.action_item
    with mock.patch.object(gui_app, "push_widget") as push, mock.patch.object(gui_app, "pop_widget"):
      for result, on in ((DialogResult.CANCEL, False), (DialogResult.CONFIRM, True)):
        action.set_state(True)
        layout._on_lane_change_toggle(True)
        assert not action.get_state() and not params.get_bool(KEY)
        push.call_args.args[0]._callback(result)
        assert action.get_state() == on == params.get_bool(KEY)
      layout._on_lane_change_toggle(False)
      assert not params.get_bool(KEY) and push.call_count == 2

      params.put_bool(KEY, True, block=True)
      layout._reset_all_to_defaults()
      deadline = time.monotonic() + 5  # these writes are not blocking
      while params.get_bool(KEY) and time.monotonic() < deadline:
        time.sleep(0.01)
      assert not params.get_bool(KEY)


if __name__ == "__main__":
  unittest.main()
