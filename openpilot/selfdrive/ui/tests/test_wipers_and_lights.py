"""The wiper and high beam switches: off by default, on both screens."""
import time
import unittest

import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import NAPParamKeys
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings.nap import NAPLayout
from openpilot.selfdrive.ui.mici.layouts.settings.nap import NAPLayoutMici
from openpilot.system.ui.lib.application import MousePos, gui_app

KEYS = (NAPParamKeys.AUTO_WIPERS, NAPParamKeys.AUTO_BEAMS)


def wait_for(key, on):
  deadline = time.monotonic() + 5  # some of these writes are not blocking
  while Params().get_bool(key) != on and time.monotonic() < deadline:
    time.sleep(0.01)
  return Params().get_bool(key) == on


class TestWipersAndLights(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_3x(self):
    layout = NAPLayout()
    for key in KEYS:
      action = layout._toggle_map[key].action_item
      assert not action.get_state() and not Params().get_bool(key)
      action.toggle._callback(True)
      assert wait_for(key, True)
    layout._reset_all_to_defaults()
    assert all(wait_for(key, False) for key in KEYS)

  def test_comma_4(self):
    layout = NAPLayoutMici()
    for key in KEYS:
      button = next(b for b in layout._scroller._items if getattr(b, "param", None) == key)
      assert not button._checked
      for on in (True, False):
        button._handle_mouse_release(MousePos(0, 0))
        assert wait_for(key, on)


if __name__ == "__main__":
  unittest.main()
