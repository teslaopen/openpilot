import unittest
from unittest import mock

import raylib_nb as rl

from opendbc.car.structs import car
from opendbc.car.tesla.preap.nap_params import NAPParamKeys
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.cereal import log
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, PARAM_SHORT_GAP_ACCEPTED
from openpilot.selfdrive.ui.layouts.settings.nap_content import SHORT_GAP_WARNING, SHORT_GAP_WARNING_WHY
from openpilot.selfdrive.ui.lib import quick_controls
from openpilot.selfdrive.ui.lib.live_tune import LiveTune
from openpilot.selfdrive.ui.lib.quick_controls import PARAM_TRAFFIC_BEFORE, SPEED_UP, QuickControls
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

  def remove(self, key):
    self.params.remove(key)


class TestQuickControls(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def setUp(self):
    super().setUp()
    self.params, self.asked, self.face = Settings(), [], []
    for name in ("speed_limit_offset", "night_dim", "screen_colors", "theme", "driver_monitoring_enabled"):
      patch = mock.patch.object(ui_state, name, getattr(ui_state, name))
      patch.start()
      self.addCleanup(patch.stop)

  def controls(self) -> QuickControls:
    return QuickControls(self.params, LiveTune(self.params), lambda: self.face.append(1), lambda *a: self.asked.append(a))

  def test_screen_colors(self):
    controls = self.controls()
    item = self.item(controls, "SCREEN\nCOLORS")
    for word, saved in (("Bright", 1), ("Calm", 0)):
      item.tap()
      assert item.value() == word and ui_state.screen_colors == saved == self.params.get("NAPScreenColors")

  def item(self, controls, label):
    return next(item for item in controls.items if item.label.startswith(label))

  def test_constructing_writes_nothing(self):
    keys = ("put", "put_bool", "remove")
    with mock.patch.multiple(self.params, **{k: mock.Mock() for k in keys}):
      self.controls()
      assert not any(getattr(self.params, k).called for k in keys)

  def test_steppers(self):
    c = self.controls()
    follow = self.item(c, "FOLLOWING")
    assert follow.value() == "3.0 s"
    seen = []
    for _ in range(4):
      follow.step(-1)
      seen.append((self.params.get(PARAM_FOLLOW_DISTANCE), follow.value()))
    assert seen == [(4, "2.8 s"), (3, "2.5 s"), (2, "2.2 s"), (1, "2.0 s")]

    up = self.item(c, "SPEEDING UP")
    assert up.value() == "Standard"
    up.step(1)
    assert up.value() == "Quick" and not up.can_step(1) and c.tune.saved == SPEED_UP[2][1]
    self.params.put(NAPParamKeys.CRUISE_TUNE, {"up_strength": 0.7, "gain_down": 0.22})
    c = self.controls()
    up = self.item(c, "SPEEDING UP")
    assert up.value() == "Own"
    up.step(-1)
    assert up.value() == "Standard" and c.tune.saved == {"gain_down": 0.22}  # the slowing values stay

    offset = self.item(c, "LIMIT OFFSET")
    for saved, less, more in ((0, -5, 5), (7, 5, 10), (-3, -5, 0), (15, 10, None), (-10, None, -5)):
      for way, new in ((-1, less), (1, more)):
        self.params.put(NAPParamKeys.SPEED_LIMIT_OFFSET, saved)
        c.settings._read.clear()
        assert offset.can_step(way) == (new is not None), (saved, way)
        if new is not None:
          offset.step(way)
          assert self.params.get(NAPParamKeys.SPEED_LIMIT_OFFSET) == new == ui_state.speed_limit_offset

  def test_under_two_seconds_the_warning_comes_first(self):
    self.params.put(PARAM_FOLLOW_DISTANCE, 1)
    c = self.controls()
    follow = self.item(c, "FOLLOWING")
    for _ in range(2):  # shown, not accepted
      follow.step(-1)
      assert follow.value() == "2.0 s" and self.params.get(PARAM_FOLLOW_DISTANCE) == 1
    warning, why, accept = self.asked[-1]
    assert (warning, why) == (SHORT_GAP_WARNING, SHORT_GAP_WARNING_WHY) and len(self.asked) == 2
    accept()
    seen = [follow.value()]
    while follow.can_step(-1):
      follow.step(-1)
      seen.append(follow.value())
    assert seen == ["1.8 s", "1.5 s", "1.2 s", "1.0 s", "0.7 s"] and len(self.asked) == 2  # asked once

    c.set_traffic(True)  # never longer than chosen, and never under 2 s by itself
    assert c.traffic and follow.value() == "0.7 s"
    c.set_traffic(False)
    assert follow.value() == "0.7 s"
    self.params.put(PARAM_FOLLOW_DISTANCE, 5)
    c = self.controls()
    c.set_traffic(True)
    assert self.item(c, "FOLLOWING").value() == "2.0 s"
    c.set_traffic(False)

    self.params.put(PARAM_FOLLOW_DISTANCE, -4)
    self.params.put_bool(PARAM_SHORT_GAP_ACCEPTED, False)
    assert self.item(self.controls(), "FOLLOWING").value() == "2.0 s"

  def test_warnings_come_first(self):
    c = self.controls()
    for label, key in (("LANE CHANGE", NAPParamKeys.SIGNAL_LANE_CHANGE), ("PAUSE", NAPParamKeys.SIGNAL_PAUSE), ("STEER WHILE", NAPParamKeys.STEERING_STAYS_ON)):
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

  def test_driver_monitoring_is_the_face_icon(self):
    c = self.controls()
    item = self.item(c, "DRIVER")
    item.tap()
    assert self.face == [1]
    for on in (True, False):
      ui_state.driver_monitoring_enabled = on
      assert item.on() == on != item.alarming()

  def test_traffic(self):
    self.params.put(PARAM_FOLLOW_DISTANCE, 6)
    self.params.put(NAPParamKeys.CRUISE_TUNE, {"up_strength": 0.7, "gain_down": 0.22})

    def on():
      c = self.controls()
      c.set_traffic(True)
      assert c.traffic and self.params.get(PARAM_FOLLOW_DISTANCE) == 1 and c.tune.saved == {"gain_down": 0.22, **SPEED_UP[2][1]}
      return c

    def is_back(c):
      return not c.traffic and self.params.get(PARAM_FOLLOW_DISTANCE) == 6 and self.params.get(PARAM_TRAFFIC_BEFORE) is None and \
             self.params.get(NAPParamKeys.CRUISE_TUNE) == {"up_strength": 0.7, "gain_down": 0.22}

    c = on()
    c.set_traffic(False)
    assert is_back(c)
    on()
    assert is_back(self.controls())  # after a restart
    c = on()
    self.item(c, "FOLLOWING").step(1)  # changed by hand: off, and that stays
    assert not c.traffic and self.params.get(PARAM_FOLLOW_DISTANCE) == 2
    c = self.controls()
    assert not c.traffic and self.params.get(PARAM_FOLLOW_DISTANCE) == 2 and self.params.get(PARAM_TRAFFIC_BEFORE) is None

  def test_every_item_is_on_a_page(self):
    items = self.controls().items
    for rows in (1, 2, 3):
      shown = [item for page in pages(items, rows) for row in page for item in row]
      assert [i for i in shown if i is not MORE].__len__() == len(items) and all(any(i is s for s in shown) for i in items)
      assert all(len(page) <= rows and page[-1][-1] is MORE for page in pages(items, rows))

  def panel(self) -> QuickControlsPanel:
    with mock.patch.object(ui_state, "params", self.params):
      return QuickControlsPanel(LiveTune(self.params), lambda: self.face.append(1))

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
    for page in (1, 2, 0):
      panel._handle_mouse_press(pos)
      panel._handle_mouse_release(pos)
      assert panel._page == page

  def test_only_when_switched_on_and_not_under_an_alert(self):
    CP = car.CarParams.new_message(carFingerprint="TESLA_MODEL_S_PREAP")
    for on, size, kind, shown in ((False, Size.none, "", False), (True, Size.none, "", True), (True, Size.small, "x/warning", True),
                                  (True, Size.mid, "x/warning", False), (True, Size.full, "x/warning", False), (True, Size.small, "preapBrakeNow/warning", False)):
      sm = {"selfdriveState": log.SelfdriveState.new_message(alertSize=size, alertType=kind)}
      with mock.patch.object(ui_state, "quick_controls", on), mock.patch.object(ui_state, "CP", CP), mock.patch.object(ui_state, "sm", sm):
        assert QuickControlsPanel._should_show() == shown, (on, size, kind)

  def test_reads_are_cached(self):
    c = self.controls()
    with mock.patch.object(self.params, "get", wraps=self.params.get) as get, mock.patch.object(quick_controls.time, "monotonic", return_value=1e9):
      for _ in range(100):
        assert c.follow == 5
      assert get.call_count == 2  # the gap, and whether the warning about short ones was accepted


if __name__ == "__main__":
  unittest.main()
