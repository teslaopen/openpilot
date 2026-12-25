from unittest import mock

import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import NAPParamKeys as K
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import CHANGED, REST, TABS
from openpilot.selfdrive.ui.mici.layouts import offroad_alerts
from openpilot.selfdrive.ui.mici.layouts.offroad_alerts import MiciOffroadAlerts
from openpilot.selfdrive.ui.mici.layouts.settings import software
from openpilot.selfdrive.ui.mici.layouts.settings.nap import NAPLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.nap_groups import OTHER, key_of, title_of
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

# In the rest group on purpose: no setting behind them, or none on the 3X
NO_KEY = {"speed limit map", "driving model files", "save settings copy", "put settings back", "save steering copy", "update steering",
          "undo steering", "extra cameras", "show settings as a code"}


class TestGroups(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def setUp(self):
    super().setUp()
    self.params = Params()

  def group_switch(self, page):
    return next(b for b in page._scroller.items if getattr(b, "param", None) == K.NEW_LOOK)

  def test_off_is_one_long_row(self):
    page = NAPLayoutMici()
    assert page._scroller.items == [*page._first, *page._buttons, *page._last]

  def test_every_button_has_a_place(self):
    page = NAPLayoutMici()
    known = {key for tab in TABS.values() for key in tab.values() if key}
    for button in page._buttons:
      assert key_of(button) in known or title_of(button) in OTHER or (key_of(button) is None and title_of(button) in NO_KEY), title_of(button)
    grouped = [b for name in TABS for b in page._in_group(name)]
    assert len(grouped) == len(page._buttons) and set(map(id, grouped)) == set(map(id, page._buttons))
    assert [title_of(b) for b in page._in_group("Speed")][:3] == ["follow the car in front", "following gap", "top speed"]
    assert "speed limit map" in [title_of(b) for b in page._in_group("Speed")]
    assert "extra cameras" in [title_of(b) for b in page._in_group(REST)]

  def test_on_and_off_again(self):
    page = NAPLayoutMici()
    long_row = list(page._scroller.items)
    self.group_switch(page)._handle_mouse_release(MousePos(0, 0))
    page._update_state()
    assert self.params.get_bool(K.NEW_LOOK) and len(page._scroller.items) == 2 + len(TABS) + 1 + 1
    assert title_of(page._scroller.items[-1]) == "emergency disable"  # never inside a group
    with mock.patch.object(gui_app, "push_widget") as push:
      page._group_buttons["Speed"]._click_callback()
    assert push.call_args[0][0]._scroller.items == page._in_group("Speed")
    self.group_switch(page)._handle_mouse_release(MousePos(0, 0))
    page._update_state()
    assert page._scroller.items == long_row

  def test_a_button_listens_to_the_row_it_is_in(self):
    page = NAPLayoutMici()
    self.group_switch(page)._handle_mouse_release(MousePos(0, 0))
    page._update_state()
    with mock.patch.object(gui_app, "push_widget") as push:
      page._group_buttons["Speed"]._click_callback()
    row = push.call_args[0][0]._scroller
    button = row.items[0]
    with mock.patch.object(page._scroller.scroll_panel, "is_touch_valid", return_value=False), \
         mock.patch.object(row.scroll_panel, "is_touch_valid", return_value=True):
      assert button._touch_valid()
    with mock.patch.object(row.scroll_panel, "is_touch_valid", return_value=False):
      assert not button._touch_valid()

  def test_changed_counts(self):
    self.params.put_bool(K.NEW_LOOK, True, block=True)
    page = NAPLayoutMici()
    before = len(page._in_group(CHANGED))
    self.params.put_bool(K.WHY_SLOWER, True, block=True)
    page.show_event()
    assert len(page._in_group(CHANGED)) == before + 1
    assert page._group_buttons[CHANGED].value == ("1 setting" if before == 0 else f"{before + 1} settings")


class TestUpdateAsksFirst(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_home_screen(self):
    alerts = MiciOffroadAlerts()
    item = next(i for i in alerts.alert_items if i.alert_data.key == "UpdateAvailable")
    with mock.patch.object(offroad_alerts.HARDWARE, "reboot") as reboot, mock.patch.object(gui_app, "push_widget") as push:
      item._click_callback()
      assert not reboot.called
      confirm = push.call_args[0][0]._confirm_callback
      for parked in (False, True):
        with mock.patch.object(type(ui_state), "is_offroad", return_value=parked):
          confirm()
        assert reboot.called == parked

  def test_software_page(self):
    button = software.InstallUpdateButton()
    with mock.patch.object(ui_state, "params", Params()), mock.patch.object(gui_app, "push_widget") as push, \
         mock.patch.object(type(ui_state), "is_offroad", return_value=True), mock.patch.object(software.threading, "Thread") as thread:
      button._handle_mouse_release(MousePos(0, 0))
      assert push.called and not thread.called
      push.call_args[0][0]._confirm_callback()
      assert thread.called
