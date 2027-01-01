import unittest
from unittest import mock

import raylib_nb as rl

from opendbc.car.structs import car
from openpilot.common.options import MAVERICK
from openpilot.common.options import OptionKeys as K
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.cereal import log
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_ACCEL_PROFILE, PARAM_FOLLOW_DISTANCE
from openpilot.selfdrive.ui.lib import quick_controls
from openpilot.selfdrive.ui.lib.quick_controls import QuickControls
from openpilot.selfdrive.ui.mici.onroad import quick_pages
from openpilot.selfdrive.ui.onroad import quick_controls as panel_module
from openpilot.selfdrive.ui.onroad.quick_controls import MORE, QuickControlsPanel, pages
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

Size = log.SelfdriveState.AlertSize
CONTENT = rl.Rectangle(30, 30, 2100, 1020)


class Settings:
  """Params that are written at once."""
  def __init__(self):
    self.params = Params()

  def get(self, key, **kw):
    return self.params.get(key, **kw)

  def put(self, key, value):
    self.params.put(key, value, block=True)

  def put_bool(self, key, value):
    self.params.put_bool(key, value, block=True)


class TestQuickControls(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def setUp(self):
    super().setUp()
    self.params, self.asked = Settings(), []
    names = ("night_dim", "screen_colors", "theme")
    names += ("speed_limit_offset", "speed_limit_assist")
    ui_state.has_longitudinal_control = True
    self.addCleanup(setattr, ui_state, "has_longitudinal_control", False)
    for name in names:
      patch = mock.patch.object(ui_state, name, getattr(ui_state, name))
      patch.start()
      self.addCleanup(patch.stop)

  def controls(self) -> QuickControls:
    return QuickControls(self.params, lambda *a: self.asked.append(a))

  def test_screen_colors(self):
    controls = self.controls()
    item = self.item(controls, "SCREEN\nCOLORS")
    for word, saved in (("Bright", 1), ("Calm", 0)):
      item.tap()
      assert item.value() == word and ui_state.screen_colors == saved == self.params.get("NAPScreenColors")

  def item(self, controls, label):
    return next(item for item in controls.items if item.label.startswith(label))

  def test_constructing_writes_nothing(self):
    keys = ("put", "put_bool")
    with mock.patch.multiple(self.params, **{k: mock.Mock() for k in keys}):
      self.controls()
      assert not any(getattr(self.params, k).called for k in keys)

  def test_steppers(self):
    c = self.controls()
    follow = self.item(c, "FOLLOWING")
    assert follow.value() == "1.45 s"
    seen = []
    while follow.can_step(-1):
      follow.step(-1)
      seen.append((self.params.get(PARAM_FOLLOW_DISTANCE), follow.value()))
    assert seen == [(4, "1.25 s"), (3, "1.10 s"), (2, "0.90 s"), (1, "0.70 s")]

    up = self.item(c, "SPEEDING UP")
    assert up.value() == "Standard"
    up.step(1)
    assert up.value() == "Brisk" and not up.can_step(1) and self.params.get(PARAM_ACCEL_PROFILE) == 2

    offset = self.item(c, "LIMIT OFFSET")
    for saved, less, more in ((0, -5, 5), (7, 5, 10), (-3, -5, 0), (15, 10, None), (-10, None, -5)):
      for way, new in ((-1, less), (1, more)):
        self.params.put(K.SPEED_LIMIT_OFFSET, saved)
        c.settings._read.clear()
        assert offset.can_step(way) == (new is not None), (saved, way)
        if new is not None:
          offset.step(way)
          assert self.params.get(K.SPEED_LIMIT_OFFSET) == new == ui_state.speed_limit_offset

  def test_warnings_come_first(self):
    c = self.controls()
    warned = (
      ("LANE CHANGE", K.SIGNAL_LANE_CHANGE),
    )
    for label, key in warned:
      with self.subTest(label):
        item = self.item(c, label)
        if item.on():
          item.tap()  # off is one tap
        assert not item.on() and not self.asked
        item.tap()
        warning, why, accept = self.asked.pop()
        assert warning and why and not item.on() and not self.params.get(key)
        accept()
        assert item.on() and self.params.get(key)

  def test_only_what_counts(self):
    """With the truck's own cruise the gap and speeding up would do nothing."""
    ui_state.has_longitudinal_control = False
    c = self.controls()
    assert not {"FOLLOWING", "SPEEDING UP", "LIMIT OFFSET"} & {item.label for item in c.items}
    ui_state.has_longitudinal_control = True
    assert {"FOLLOWING", "SPEEDING UP"} <= {item.label for item in c.items}

  def test_comma_4_pages(self):
    ui_state.has_longitudinal_control = False
    with mock.patch.object(ui_state, "params", self.params):
      quick = quick_pages.QuickPages()

    def shown():
      return [item.label for page in quick.pages[::-1] for row in page.rows for item in row]
    assert shown()[0] == "LANE POSITION" and "FOLLOWING" not in shown()
    assert sorted(shown()) == sorted(["LANE POSITION", *(item.label for item in quick.controls.items)])
    ui_state.has_longitudinal_control = True
    quick.set_shown(True)
    quick.look_what_counts()
    assert "FOLLOWING" not in shown()  # not under the driver's finger
    quick.set_shown(False)
    quick.look_what_counts()
    assert sorted(shown()) == sorted(["LANE POSITION", *(item.label for item in quick.controls.items)]) and "FOLLOWING" in shown()
    quick.set_shown(True)
    assert all(page.is_visible == bool(page.rows) for page in quick.pages)

  def test_every_item_is_on_a_page(self):
    items = self.controls().items
    for rows in (1, 2, 3):
      shown = [item for page in pages(items, rows) for row in page for item in row]
      assert [i for i in shown if i is not MORE].__len__() == len(items) and all(any(i is s for s in shown) for i in items)
      assert all(len(page) <= rows and page[-1][-1] is MORE for page in pages(items, rows))

  def panel(self) -> QuickControlsPanel:
    with mock.patch.object(ui_state, "params", self.params):
      return QuickControlsPanel()

  def test_where_it_is(self):
    panel = self.panel()
    for navigation, rows in ((None, 3), (rl.Rectangle(1630, 235, 440, 90), 2), (rl.Rectangle(1630, 235, 440, 350), 1)):
      rect = panel.place(CONTENT, navigation)
      panel.set_rect(rect)
      assert panel._rows == rows and rect.y + rect.height <= CONTENT.y + panel_module.BOTTOM
      for page in range(len(panel._pages[rows])):
        panel._page = page
        rects = [r for _, r in panel._cells()]
        for i, a in enumerate(rects):
          assert rl.check_collision_point_rec(rl.Vector2(a.x + 1, a.y + 1), rect) and a.x + a.width <= rect.x + rect.width + 0.01
          assert not any(rl.check_collision_recs(a, b) for b in rects[i + 1:])

  def test_taps(self):
    panel = self.panel()
    panel.set_rect(panel.place(CONTENT, None))
    follow = next(r for item, r in panel._cells() if item.label == "FOLLOWING")
    y = follow.y + 80
    less, middle, more = MousePos(follow.x + 60, y), MousePos(follow.x + 220, y), MousePos(follow.x + 380, y)

    def value():
      return self.params.get(PARAM_FOLLOW_DISTANCE, return_default=True)

    for down, up, expected in ((middle, middle, 5), (less, more, 5), (less, middle, 5), (less, less, 4), (more, more, 5)):
      panel._handle_mouse_press(down)
      panel._handle_mouse_release(up)
      assert value() == expected
    more_key = next(r for item, r in panel._cells() if item is MORE)
    pos = MousePos(more_key.x + 50, more_key.y + 50)
    count = len(panel._pages[panel._rows])
    for page in (*range(1, count), 0):
      panel._handle_mouse_press(pos)
      panel._handle_mouse_release(pos)
      assert panel._page == page

  def test_only_when_switched_on_and_not_under_an_alert(self):
    CP = car.CarParams.new_message(carFingerprint=MAVERICK)
    for on, size, kind, shown in ((False, Size.none, "", False), (True, Size.none, "", True), (True, Size.small, "x/warning", True),
                                  (True, Size.mid, "x/warning", False), (True, Size.full, "x/warning", False)):
      sm = {"selfdriveState": log.SelfdriveState.new_message(alertSize=size, alertType=kind)}
      with mock.patch.object(ui_state, "quick_controls", on), mock.patch.object(ui_state, "CP", CP), mock.patch.object(ui_state, "sm", sm):
        assert QuickControlsPanel._should_show() == shown, (on, size, kind)

  def test_reads_are_cached(self):
    c = self.controls()
    with mock.patch.object(self.params, "get", wraps=self.params.get) as get, mock.patch.object(quick_controls.time, "monotonic", return_value=1e9):
      for _ in range(100):
        assert c.follow == 5
      assert get.call_count == 1


if __name__ == "__main__":
  unittest.main()
