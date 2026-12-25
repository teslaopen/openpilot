from unittest import mock

import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import NAPParamKeys as K
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM
from openpilot.selfdrive.ui.layouts.settings.nap import CreditsBlock, NAPLayout, SectionHeader
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import CHANGED, REST, TABS, is_changed, row_title
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

PAGE = rl.Rectangle(550, 25, 1560, 1030)


class TestTabs(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def setUp(self):
    super().setUp()
    self.params, self.page = Params(), NAPLayout()
    self.tabs = self.page._tabs
    self.tabs.set_rect(PAGE)
    self.tabs.show()

  def tap(self, name):
    r = next(r for n, _, r in self.tabs._keys_rects() if n == name)
    pos = MousePos(r.x + 30, r.y + 30)
    self.tabs._handle_mouse_press(pos)
    self.tabs._handle_mouse_release(pos)

  def test_every_row_is_under_one_tab(self):
    rows = [item for item in self.page._all_items if not isinstance(item, SectionHeader)]
    sorted_rows = [item for tab in self.tabs._rows.values() for item in tab]
    assert len(sorted_rows) == len(rows) and {id(x) for x in sorted_rows} == {id(x) for x in rows}

  def test_a_new_row_needs_a_place(self):
    known = {title for titles in TABS.values() for title in titles}
    shown = {row_title(item) for item in self.page._all_items if not isinstance(item, SectionHeader | CreditsBlock)}
    assert shown == known, "give it a tab in nap_tabs.py"
    assert isinstance(self.tabs._rows[REST][-1], CreditsBlock)

  def test_changed(self):
    assert not self.tabs._changed
    self.params.put_bool(K.QUICK_CONTROLS, True, block=True)
    self.params.put_bool(K.STEERING_STAYS_ON, False, block=True)
    self.params.put(PARAM_FOLLOW_DISTANCE, 1, block=True)
    self.params.put(PARAM_LANE_OFFSET_CM, 0, block=True)
    self.tap(CHANGED)
    assert {row_title(item) for item in self.tabs._changed} == {"Quick controls on the driving screen", "Steering stays on", "Following gap"}
    assert self.tabs._scroller._items == self.tabs._changed
    self.params.put_bool(K.QUICK_CONTROLS, False, block=True)  # back to what it was
    self.tap("Speed")
    assert len(self.tabs._changed) == 2 and not is_changed(self.params, None)

  def test_taps(self):
    for name in (*TABS, CHANGED):
      self.tap(name)
      assert self.tabs._chosen == name
    first, last = self.tabs._keys_rects()[0][2], self.tabs._keys_rects()[-1][2]
    self.tabs._handle_mouse_press(MousePos(first.x + 30, first.y + 30))
    self.tabs._handle_mouse_release(MousePos(last.x - 40, last.y + 30))  # slid off
    assert self.tabs._chosen == CHANGED
    assert first.x == PAGE.x and abs(last.x + last.width - PAGE.x - PAGE.width) < 0.1 and self.tabs._size >= 34

  def test_only_with_the_new_look(self):
    with mock.patch.object(ui_state, "new_look", True), mock.patch.object(self.tabs, "render") as tabs, \
         mock.patch.object(self.page._scroller, "render") as long_page:
      self.page._render(PAGE)
      assert tabs.called and not long_page.called
      ui_state.new_look = False
      tabs.reset_mock()
      self.page._render(PAGE)
      assert long_page.called and not tabs.called
    valid = self.page._scroller.scroll_panel.is_touch_valid
    assert all(item._touch_valid_callback == valid for item in self.page._all_items)
