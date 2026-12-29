"""Corner steering in the settings of both commas: off as installed, on only after its warning is accepted, off with one tap."""
import unittest
from unittest import mock

import raylib_nb as rl

from openpilot.common.kept_settings import ASK_AGAIN, PUT_BACK
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings import developer as developer_3x
from openpilot.selfdrive.ui.lib.settings_backup import NEVER_BACKUP, WARNED_KEYS
from openpilot.selfdrive.ui.lib.settings_map import BY_NAME, DEVELOPER, GROUP_OF, search
from openpilot.selfdrive.ui.mici.layouts.settings import nap as nap_4
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app
from openpilot.system.ui.widgets import DialogResult

KEY = "NAPCornerSteering"


class TestCornerSteeringSetting(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def setUp(self):
    super().setUp()
    self.params = Params()
    patch = mock.patch.object(ui_state, "params", self.params)
    patch.start()
    self.addCleanup(patch.stop)

  def on(self) -> bool:
    return self.params.get_bool(KEY)

  def test_place(self):
    assert GROUP_OF["Corner steering"].name == DEVELOPER and BY_NAME["Corner steering"].asks
    for word in ("understeer", "oversteer", "corner"):
      assert "Corner steering" in [s.name for s in search(word)]

  def test_a_copy_never_switches_it_on(self):
    assert KEY in NEVER_BACKUP and KEY in WARNED_KEYS and KEY in ASK_AGAIN and KEY not in PUT_BACK

  def test_3x(self):
    page, shown = developer_3x.DeveloperLayout(), []
    with mock.patch.object(gui_app, "push_widget", shown.append):
      assert not self.on()
      for answer, after in ((DialogResult.CANCEL, False), (DialogResult.CONFIRM, True)):
        page._on_corner_steering(True)
        assert not self.on()
        shown[-1]._callback(answer)
        assert self.on() == after == page._corner_steering_toggle.action_item.get_state()
      page._on_corner_steering(False)
      assert not self.on() and len(shown) == 2

  def test_4(self):
    row, shown = nap_4.CornerSteeringControl(), []
    with mock.patch.object(gui_app, "push_widget", shown.append):
      row._handle_mouse_release(MousePos(1, 1))
      assert len(shown) == 1 and not self.on()
      row._accept()
      assert self.on()
      row._handle_mouse_release(MousePos(1, 1))
      assert not self.on() and len(shown) == 1


if __name__ == "__main__":
  unittest.main()
