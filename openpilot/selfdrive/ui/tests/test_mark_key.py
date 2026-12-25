from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl
from openpilot.cereal import log, messaging
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.onroad.mark_key import MarkKey
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

AlertSize = log.SelfdriveState.AlertSize
ROAD = rl.Rectangle(30, 30, 2100, 1020)


class TestMarkKey(OpenpilotTestCase):
  def setup_method(self):
    gui_app.init_window("mark key", fps=60)
    self.marks = []
    self.key = MarkKey()
    self.sm = {'selfdriveState': messaging.new_message('selfdriveState').selfdriveState}
    self.patches = [mock.patch.object(ui_state, "sm", self.sm), mock.patch.object(ui_state, "mark_key", True)]
    for p in self.patches:
      p.start()

  def teardown_method(self):
    for p in self.patches:
      p.stop()

  def test_only_when_chosen_and_never_under_an_alert(self):
    assert not self.key.is_visible  # nothing to call
    self.key.set_callback(lambda: self.marks.append(1))
    assert self.key.is_visible
    for size in (AlertSize.small, AlertSize.mid, AlertSize.full):
      self.sm['selfdriveState'].alertSize = size
      assert not self.key.is_visible
    self.sm['selfdriveState'].alertSize = AlertSize.none
    with mock.patch.object(ui_state, "mark_key", False):
      assert not self.key.is_visible

  def test_one_tap_is_one_mark_and_opens_nothing(self):
    self.key.set_callback(lambda: self.marks.append(1))
    self.key.set_rect(self.key.place(ROAD, False))
    r = self.key.rect
    assert self.key.owns_touch(MousePos(r.x - 20, r.y - 20)) and not self.key.owns_touch(MousePos(r.x - 60, r.y))
    self.key._handle_mouse_release(MousePos(r.x + 5, r.y + 5))
    assert self.marks == [1]

  def test_away_from_the_face_icon(self):
    for right in (False, True):
      r = self.key.place(ROAD, right)
      face = rl.Rectangle(gui_app.width - 252 if right else 0, gui_app.height - 252, 252, 252)
      assert not rl.check_collision_recs(r, face)
      assert r.x >= ROAD.x and r.x + r.width <= ROAD.x + ROAD.width and r.y + r.height <= ROAD.y + ROAD.height

  def test_the_side_bar_flag_and_the_key_send_the_same(self):
    from openpilot.selfdrive.ui.layouts.main import MainLayout
    sent = []
    MainLayout._on_bookmark_clicked(SimpleNamespace(_pm=SimpleNamespace(send=lambda name, msg: sent.append((name, msg.valid)))))
    assert sent == [('bookmarkButton', True), ('userBookmark', True)]
