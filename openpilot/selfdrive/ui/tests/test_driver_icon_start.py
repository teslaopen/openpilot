"""The driving screen draws the face icon before the cabin camera has sent anything. That must not stop the screen."""
from unittest import mock

import raylib_nb as rl

from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.mici.onroad.driver_state import DriverStateRenderer as SmallIcon
from openpilot.selfdrive.ui.onroad.driver_state import DriverStateRenderer as LargeIcon
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app


class TestDriverIconStart(OpenpilotTestCase):
  def test_no_cabin_camera_data_yet(self):
    if not rl.is_window_ready():
      gui_app.init_window("test")
    assert not ui_state.sm.seen["driverStateV2"] and len(ui_state.sm["driverStateV2"].leftDriverData.faceOrientation) == 0
    texture = rl.load_texture_from_image(rl.gen_image_color(8, 8, rl.WHITE))
    with mock.patch.object(gui_app, "texture", lambda *_, **__: texture):  # the pictures are not needed here
      icons = [LargeIcon(tap_to_toggle=True), SmallIcon(background=False, tap_to_toggle=True)]
    for monitoring in (True, False):
      with mock.patch.object(ui_state, "driver_monitoring_enabled", monitoring):
        for icon in icons:
          for _ in range(3):
            icon.render(rl.Rectangle(0, 0, 600, 400))
