import unittest
from unittest import mock

import raylib_nb as rl

from openpilot.common.test import OpenpilotTestCase
from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.live_tune import LiveTune
from openpilot.selfdrive.ui.lib.quick_controls import QuickControls
from openpilot.selfdrive.ui.mici.onroad.quick_pages import ARROW_WIDTH, QuickPage, QuickPages, pages
from openpilot.selfdrive.ui.tests.test_quick_controls import Settings
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

W, H = 536, 240


class TestQuickPages(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def setUp(self):
    super().setUp()
    self.asked, self.face = [], []
    self.settings = Settings()
    self.controls = QuickControls(self.settings, LiveTune(self.settings), lambda: self.face.append(1), lambda *a: self.asked.append(a))
    self.items = (self.controls.items[0], self.controls.lane_position, *self.controls.items[1:3], self.controls.road_limit, *self.controls.items[3:])
    self.rows = pages(self.items)

  def page(self, number) -> QuickPage:
    page = QuickPage(self.rows[number], number, len(self.rows))
    page.set_rect(rl.Rectangle(0, 0, W, H))
    return page

  @staticmethod
  def tap(page, x, y, x2=None):
    page._handle_mouse_press(MousePos(x, y))
    page._handle_mouse_release(MousePos(x if x2 is None else x2, y))

  def test_every_item_once_and_on_the_screen(self):
    shown = [item for rows in self.rows for row in rows for item in row]
    assert len(shown) == len(self.items) and {id(i) for i in shown} == {id(i) for i in self.items}
    assert [row[0].label for row in self.rows[0]] == ["FOLLOWING", "LANE POSITION"]
    for n in range(len(self.rows)):
      cells = [r for _, r in self.page(n).cells()]
      for i, r in enumerate(cells):
        assert r.x >= 0 and r.x + r.width <= W and r.y >= 0 and r.y + r.height <= 226 and r.width >= 250 and r.height >= 100
        assert not any(rl.check_collision_recs(r, other) for other in cells[i + 1:])

  def test_lane_position(self):
    page, lane = self.page(0), self.controls.lane_position
    y = page.cells()[1][1].y + 50
    assert lane.value() == "Center"
    self.tap(page, W - 40, y)
    assert lane.value() == "10 cm right" and self.settings.params.get("DrivingLaneOffsetCm") == 10
    for _ in range(20):
      self.tap(page, 40, y)
    assert lane.value() == "60 cm left" and not lane.can_step(-1) and lane.can_step(1)
    self.tap(page, W / 2, y)                    # the middle does nothing
    self.tap(page, 40 + ARROW_WIDTH / 2, y, W - 40)  # slid from one arrow to the other
    assert lane.value() == "60 cm left"

  def test_driver_monitoring_is_the_face_icon(self):
    for n in range(len(self.rows)):
      page = self.page(n)
      for item, r in page.cells():
        if item.label.startswith("DRIVER"):
          self.tap(page, r.x + 20, r.y + 20)
    assert self.face == [1]

  def test_alerts_bring_the_road_back(self):
    quick = QuickPages(lambda: None)
    status, size = log.SelfdriveState.AlertStatus, log.SelfdriveState.AlertSize
    ss = mock.Mock(alertStatus=status.normal, alertSize=size.small, alertType="steeringStaysOn/warning")
    sm = mock.MagicMock(seen={'selfdriveState': True}, recv_time={'selfdriveState': float('inf')})
    sm.__getitem__.return_value = ss
    with mock.patch.object(ui_state, "sm", sm), mock.patch.object(ui_state, "started", True):
      quick.set_shown(True)
      quick.pages[0].set_position(0, 0)
      assert not quick.must_leave()  # a short notice does not
      ss.alertStatus = status.critical
      assert quick.must_leave()
      for page in quick.pages:
        page.set_position(-2 * W, 0)
      assert not quick.must_leave()  # no page open


if __name__ == "__main__":
  unittest.main()
