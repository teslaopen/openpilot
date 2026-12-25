import unittest
from unittest import mock

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui import ui_state as module
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM, night_dim_factor
from openpilot.selfdrive.ui.ui_state import Device, ui_state

Size = log.SelfdriveState.AlertSize


class FakeSM(dict):
  def __init__(self, size=Size.none, alive=True):
    super().__init__(selfdriveState=log.SelfdriveState.new_message(alertSize=size))
    self.alive = {"selfdriveState": alive}


class TestScreenDim(OpenpilotTestCase):
  def brightness(self, setting, light, frames=6000, device=None, started=True, **sm):
    device = device or Device()
    with mock.patch.object(ui_state, "night_dim", setting), mock.patch.object(ui_state, "light_sensor", light), \
         mock.patch.object(ui_state, "started", started), mock.patch.object(ui_state, "sm", FakeSM(**sm)), \
         mock.patch.object(module.gui_app, "set_dim"), mock.patch.object(device, "_brightness_event"):
      for _ in range(frames):
        device._update_brightness()
    return device._brightness_filter.x

  def test_off_by_default(self):
    assert Params().get("NAPScreenNightDim", return_default=True) == 0
    for light in (-1.0, 0.0, 50.0, 95.0, 99.0, 100.0):
      assert night_dim_factor(0, light) == night_dim_factor(7, light) == night_dim_factor(None, light) == 1.0

  def test_only_in_the_dark(self):
    for setting in (1, 2):
      for light in (-1.0, 98.0, 99.0, 100.0):
        assert self.brightness(setting, light) == self.brightness(0, light)
      for light in (5.0, 90.0):  # an unlit road, a lit street
        self.assertAlmostEqual(self.brightness(setting, light), self.brightness(0, light) * NIGHT_DIM[setting], delta=0.1)
      assert self.brightness(setting, 5.0, started=False) == self.brightness(0, 5.0, started=False)

  def test_alerts_are_bright_at_once(self):
    normal = self.brightness(0, 5.0)
    for sm in ({"size": Size.small}, {"size": Size.mid}, {"size": Size.full}, {"alive": False}):
      device = Device()
      assert self.brightness(2, 5.0, device=device) < normal / 2
      assert self.brightness(2, 5.0, frames=1, device=device, **sm) >= normal - 0.1


if __name__ == "__main__":
  unittest.main()
