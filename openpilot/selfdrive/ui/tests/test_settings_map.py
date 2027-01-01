"""The new menus (ui/lib/settings_map.py): every row of both commas has a place, reads well there, and goes back when they are off."""
import unittest
from unittest import mock

import raylib_nb as rl

from opendbc.car.structs import car
from openpilot.common.options import MAVERICK, DEFAULTS, OptionKeys as K
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings import menu as menu_3x
from openpilot.selfdrive.ui.layouts.settings.menu import SettingsMenu
from openpilot.selfdrive.ui.layouts.settings.settings import PanelType, SettingsLayout
from openpilot.selfdrive.ui.lib.settings_map import BY_NAME, GROUPS, MENU, MOST_USED_NAMES, SETTINGS, search
from openpilot.selfdrive.ui.mici.layouts.settings import menu as menu_4
from openpilot.selfdrive.ui.mici.layouts.settings.settings import SettingsLayout as SettingsLayoutMici
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigMultiToggle, BigToggle
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, MousePos, gui_app
from openpilot.system.ui.lib.multilang import multilang
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets.list_view import ListItem

SCREEN_3X = rl.Rectangle(0, 0, 2160, 1080)


class TestMap(unittest.TestCase):
  def test_names_are_said_once(self):
    assert len(BY_NAME) == len(SETTINGS)
    for side in ("big", "small"):
      titles = [getattr(s, side) for s in SETTINGS if getattr(s, side)]
      assert len(set(titles)) == len(titles)
    assert all(s.big or s.small for s in SETTINGS)
    assert all(s.needs in BY_NAME for s in SETTINGS if s.needs)

  def test_two_levels_and_few_groups(self):
    assert len(MENU) == 8 and 4 <= len(MOST_USED_NAMES) <= 10
    assert all(len(part.settings) <= 10 for group in GROUPS for part in group.parts)
    # what one switch rules comes in the same part, after it
    for group in GROUPS:
      for part in group.parts:
        names = [s.name for s in part.settings]
        for s in part.settings:
          assert not s.needs or names.index(s.needs) < names.index(s.name), s.name

  def test_the_lines_are_short_and_plain(self):
    for s in SETTINGS:
      assert len(s.line) <= 72, s.name
      assert not set("\u2013\u2014!") & set(s.name + s.line), s.name

  def test_search(self):
    for words, first in (("gap", "Following gap"), ("following", "Following gap"), ("night", "Screen at night"), ("wifi", "Wi-Fi and network"),
                         ("reboot", "Restart or power off"), ("language", "Language"), ("wi-fi", "Wi-Fi and network")):
      if first in BY_NAME:  # an option may be left out
        assert search(words)[0].name == first, words
    assert search("") == [] and search("zebra") == []
    assert all(s in search(s.name) for s in SETTINGS)


class WithScreen(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def setUp(self):
    super().setUp()
    self.params = Params()
    # with openpilot's speed control, which this truck never has, so that every row shows
    CP = car.CarParams.new_message(carFingerprint=MAVERICK, brand="ford", openpilotLongitudinalControl=True, alphaLongitudinalAvailable=True)
    self.params.put("CarParamsPersistent", CP.to_bytes(), block=True)
    for key in self.params.all_keys():
      if (default := self.params.get_default_value(key)) is not None:
        self.params.put(key, default, block=True)
    patch = mock.patch.object(ui_state, "params", self.params)
    patch.start()
    self.addCleanup(patch.stop)
    self.use(True)

  def use(self, new_menus: bool):
    self.params.put_bool(K.NEW_MENUS, new_menus, block=True)
    ui_state.update_params()
    assert ui_state.new_menus == new_menus


class TestComma3X(WithScreen):
  def setUp(self):
    super().setUp()
    self.use(True)
    self.page = SettingsLayout()
    self.menu: SettingsMenu = self.page._menu
    self.page.show_event()
    self.page.render(SCREEN_3X)

  def test_every_row_has_a_place(self):
    assert [row.item.title for row in self.menu._unsorted] == [], "give it a place in settings_map.py"
    assert {s.name for s in SETTINGS if s.big} ^ set(self.menu._rows) == set()

  def test_every_row_can_be_reached_and_is_drawn(self):
    seen = set()
    for group in MENU:
      self.menu._choose(group.name)
      self.menu.render(SCREEN_3X)
      seen |= {id(row.item) for row in self.menu.rows}
      end = self.menu._content_height
      for offset in range(0, int(end), 700):
        self.menu._scroll.set_offset(-offset)
        self.menu.render(SCREEN_3X)
    assert seen == {id(row.item) for row in self.menu._rows.values()}

  def test_the_texts_fit(self):
    """No name on two lines, and neither it nor the line under it runs into the control or off the card."""
    menu, ends = self.menu, []

    def name(row, x, right, y, waits):
      word, asks = menu._marks(row)
      marks = (menu._text_width(word, menu_3x.MARK_SIZE, FontWeight.SEMI_BOLD) + 44 if word else 0) + (58 if asks else 0)
      ends.append((row.name, x + menu._text_width(row.name, menu_3x.NAME_SMALLEST) + marks, right))

    def text(words, x, y, size, color, weight=FontWeight.MEDIUM):
      if ends and size == menu_3x.LINE_SIZE:
        ends.append((words, x + menu._text_width(words, size, weight), SCREEN_3X.width - 30))

    menu._choose("Speed")
    with mock.patch.object(menu, "_draw_name", name), mock.patch.object(menu, "_text", text):
      for group in MENU:
        menu._choose(group.name)
        menu.render(SCREEN_3X)
        for offset in range(0, int(menu._content_height), 400):
          menu._scroll.set_offset(-offset)
          menu.render(SCREEN_3X)
    drawn = [row for row in menu._rows.values() if isinstance(row.item, ListItem) and row.item.is_visible and not menu._is_wide(row)]
    assert {row.name for row in drawn} <= {words for words, _, _ in ends}
    assert [words for words, end, right in ends if end > right] == []

  def test_a_row_without_a_place_is_not_lost(self):
    row = self.menu._rows.pop("Following gap")
    self.menu._unsorted.append(menu_3x.Row(row.item, row.owner, None))
    self.menu._choose("Developer")
    self.menu.render(SCREEN_3X)
    assert row.item in [r.item for r in self.menu.rows]

  def test_other_languages(self):
    before = dict(multilang._translations)
    self.addCleanup(setattr, multilang, "_translations", before)
    multilang._translations = dict.fromkeys(("Following gap", "Device", "Language", "Speed"), "xx")
    menu = SettingsLayout()._menu
    assert menu._unsorted == [] and len(menu._rows) == len(self.menu._rows)

  def test_the_other_pages_still_lead_somewhere(self):
    for panel in PanelType:
      self.page.set_current_panel(panel)
      self.page.render(SCREEN_3X)
      assert self.menu.rows or self.menu._page

  def test_off_brings_the_old_pages_back(self):
    self.use(False)
    self.page.render(SCREEN_3X)
    with mock.patch.object(self.menu, "render") as render:
      for panel in PanelType:
        self.page.set_current_panel(panel)
        self.page.render(SCREEN_3X)
      assert not render.called
    for panel in (PanelType.OPTIONS, PanelType.TOGGLES, PanelType.DEVICE):
      scroller = self.page._panels[panel].instance._scroller
      assert all(item._touch_valid_callback == scroller.scroll_panel.is_touch_valid for item in scroller._items), panel

  def test_warnings_stay_with_their_rows(self):
    """The rows are the old ones, so that switching something on asks what it always asked."""
    options = self.page._panels[PanelType.OPTIONS].instance
    behind_a_warning = [s for s in SETTINGS if s.key in DEFAULTS and s.key.startswith("MAV")]
    for setting in behind_a_warning:
      row = self.menu._rows[setting.name]
      assert setting.asks and row.item in options._scroller._items
      with mock.patch.object(gui_app, "push_widget") as push:
        row.item.action_item.toggle._callback(True)
      assert push.called and not self.params.get_bool(setting.key) and not row.item.action_item.get_state()


class TestComma4(WithScreen):
  def setUp(self):
    super().setUp()
    self.use(False)
    self.page = SettingsLayoutMici()
    self.old = {page: list(page._scroller.items) for page in self.page._old_pages}
    self.texts = [(b, b.text, b.value, b.title) for items in self.old.values() for b in items if isinstance(b, BigButton)]
    self.home = list(self.page._scroller.items)
    self.menu = self.page._menu
    self.use(True)
    self.page._lay_out()

  def open(self, name):
    with mock.patch.object(gui_app, "push_widget") as push:
      self.menu.groups[name]._click_callback()
    return push.call_args[0][0]

  def test_every_button_has_a_place(self):
    assert [menu_4.title_of(b) for b in self.menu._unsorted] == [], "give it a place in settings_map.py"
    assert {s.name for s in SETTINGS if s.small} ^ set(self.menu._buttons) == set()

  def test_every_button_can_be_reached(self):
    seen = {id(item) for group in MENU for item in self.open(group.name)._scroller.items}
    left_out = [b for items in self.old.values() for b in items if id(b) not in seen]
    assert [menu_4.title_of(b) for b in left_out] == []

  @unittest.skipIf(gui_app.big_ui(), "letters are larger there than on a comma 4")
  def test_the_names_fit(self):
    font = gui_app.font(FontWeight.BOLD)
    for name, button in self.menu._buttons.items():
      if not isinstance(button, BigButton):
        continue
      size, width = button.menu_font_size, button._title_width_hint()
      lines = button.text.split("\n") if button.menu_font_size else []
      for i, line in enumerate(lines):
        beside = isinstance(button, BigMultiToggle) or (isinstance(button, BigToggle) and (i == 0 and len(lines) > 2))
        assert measure_text_cached(font, line, size).x <= (menu_4.BESIDE_PILL if beside else width), f"{name}: {line}"
      height = button._label.get_content_height(width) + (40 if button.value.strip() else 0)
      assert height <= button.rect.height - 2 * button.LABEL_VERTICAL_PADDING + 8, name

  def test_drawn(self):
    for group in MENU:
      page = self.open(group.name)
      page.set_rect(rl.Rectangle(0, 0, 536, 240))
      for item in page._scroller.items:
        item.render(rl.Rectangle(20, 30, item.rect.width, item.rect.height))

  def test_off_brings_everything_back(self):
    self.open("Speed")
    self.use(False)
    self.page._lay_out()
    assert self.page._scroller.items == self.home
    for page, items in self.old.items():
      assert page._scroller.items == items
      with mock.patch.object(page._scroller.scroll_panel, "is_touch_valid", return_value=False):
        assert not any(item._touch_valid() for item in items)
    for button, text, value, title in self.texts:
      assert (button.text, button.value, button.title) == (text, value, title)
      assert button.menu_font_size is None and button.menu_marks is None

  def test_the_switch_is_in_both(self):
    switch = self.menu.button("New menus")
    assert switch in self.open("Screen")._scroller.items and switch in self.old[self.page._old_pages[0]]
    switch._handle_mouse_release(MousePos(0, 0))
    assert self.params.get(K.NEW_MENUS) is False
    ui_state.update_params()
    assert not ui_state.new_menus

  def test_changed(self):
    self.menu.count()
    assert self.menu.changed.value == "0 settings" and not self.menu.changed.enabled
    self.params.put_bool("AlwaysOnDM", True, block=True)
    self.menu.count()
    assert self.menu.changed.value == "1 setting" and self.menu.changed_buttons() == [self.menu.button("Always-on driver monitoring")]

  def test_pairing_opens_its_page(self):
    with mock.patch.object(gui_app, "push_widget") as push:
      self.page.show_pairing()
    settings, page = (c[0][0] for c in push.call_args_list)
    assert settings is self.page and self.menu.button("Pair with comma connect") in page._scroller.items

  def test_same_marks(self):
    for name, button in self.menu._buttons.items():
      if isinstance(button, BigButton) and BY_NAME[name].asks:
        assert button.menu_marks is not None, name


if __name__ == "__main__":
  unittest.main()
