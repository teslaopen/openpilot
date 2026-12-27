"""The key on the driving screen that shows the code to connect a phone."""
from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.navigation import phone_code
from openpilot.selfdrive.ui.lib import phone_key
from openpilot.selfdrive.ui.lib.phone_key import ASK, CLOSE_AFTER_S, CODE, CONNECTED, CONNECTED_S, NO_WIFI, PhoneCode
from openpilot.selfdrive.ui.mici.onroad import navigation as mici
from openpilot.selfdrive.ui.onroad import navigation as tizi
from openpilot.selfdrive.ui.onroad.alert_renderer import Alert, AlertRenderer
from openpilot.selfdrive.ui.onroad.lane_position import LanePositionControl
from openpilot.selfdrive.ui.onroad.mark_key import MarkKey
from openpilot.selfdrive.ui.onroad.side_view import road_rect
from openpilot.system.ui.lib.application import MousePos, gui_app

Size, Status = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus
ADDRESS = {'number': '172.20.10.5:8080', 'name': 'comma-3x.local:8080'}


class TestCode(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    self.params, self.now = Params(), 1000.0
    self.state = SimpleNamespace(params=self.params, navigation_enabled=True)
    for patch in (mock.patch.object(phone_key, 'ui_state', self.state), mock.patch('time.monotonic', lambda: self.now),
                  mock.patch.object(phone_key, 'make_texture', lambda link: SimpleNamespace(id=0, link=link))):
      patch.start()
      self.addCleanup(patch.stop)
    self.code = PhoneCode()

  def wait(self, seconds):
    for _ in range(int(seconds)):
      self.now += 1.0
      self.code.update()

  def shown(self):
    return self.params.get(phone_code.PARAM_CODE)

  def test_off_asks_first(self):
    self.code.open()
    self.wait(5)
    assert self.code.stage == ASK and self.shown() is None and not self.params.get_bool(phone_code.PARAM_ON)
    self.code.close()
    assert not self.params.get_bool(phone_code.PARAM_ON)
    self.code.open()
    self.code.turn_on()
    assert self.params.get_bool(phone_code.PARAM_ON) and self.shown() and self.code.stage == NO_WIFI

  def test_code_and_away(self):
    self.params.put_bool(phone_code.PARAM_ON, True, block=True)
    self.params.put(phone_code.PARAM_ADDRESS, ADDRESS, block=True)
    for _ in range(2):  # the second time nothing but the code is new
      self.code.open()
      self.wait(3)
      assert self.code.stage == CODE and self.shown()['code'] in self.code.texture.link
      assert self.shown()['until'] < self.now + CLOSE_AFTER_S + 15  # also ends by itself when the screen goes away without a word
      self.code.close()
      assert self.shown() is None and self.code.texture is None

  def test_closes_by_itself(self):
    self.params.put_bool(phone_code.PARAM_ON, True, block=True)
    self.code.open()
    self.wait(CLOSE_AFTER_S - 2)
    assert self.code.is_open
    self.wait(4)
    assert not self.code.is_open and self.shown() is None

    self.code.open()
    self.params.put(phone_code.PARAM_PHONES, {'phones': [{}]}, block=True)
    self.wait(2)
    assert self.code.stage == CONNECTED
    self.wait(CONNECTED_S + 2)
    assert not self.code.is_open and self.shown() is None

    self.code.open()
    self.state.navigation_enabled = False
    self.wait(1)
    assert not self.code.is_open and self.shown() is None


class TestAlerts(OpenpilotTestCase):
  def test_alerts_come_first(self):
    for size, status, acting, hidden in ((None, None, False, False), (Size.small, Status.normal, False, False), (Size.small, Status.critical, True, True),
                                         (Size.mid, Status.normal, False, True), (Size.full, Status.critical, True, True)):
      alert = None if size is None else Alert(size=size, status=status)
      with self.subTest(size=size, status=status), mock.patch.object(phone_key, 'get_alert', return_value=alert), \
           mock.patch.object(phone_key, 'driving_alert', return_value=acting):
        assert phone_key.hidden_by_alert() == hidden


class DrawingTestCase(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    gui_app.init_window("phone key", fps=60)
    self.addCleanup(gui_app.close)


class Test3X(DrawingTestCase):
  def test_clear_of_the_rest(self):
    for sidebar in (0, 300):
      content = rl.Rectangle(sidebar + 30, 30, 2160 - sidebar - 60, 1020)
      card, key = tizi.PhoneCard.place(content), tizi.PhoneKey.place(content, content)
      small = AlertRenderer._get_alert_rect(None, content, Size.small)
      marks = [MarkKey.place(road, False) for road in (content, road_rect(content))]
      lane, speed = LanePositionControl.place(None, content), rl.Rectangle(content.x + content.width / 2 - 134, content.y, 268, 300)  # 112 km/h
      beside = tizi.PhoneKey.place(content, road_rect(content))
      for a, others in ((card, [small, *marks]), (key, [small, *marks, lane, speed]), (beside, [small, *marks, lane])):
        for other in others:
          assert not rl.check_collision_recs(a, other)
      assert beside.x + beside.width < road_rect(content).x + road_rect(content).width

  def test_a_route_takes_no_taps(self):
    tapped = []
    panel = tizi.NavigationPanel(lambda: tapped.append(1))
    panel.set_visible(True)
    panel.set_rect(rl.Rectangle(100, 100, 440, 130))
    for routing, owns in ((True, False), (False, True)):
      with mock.patch.object(tizi, 'routing', return_value=routing):
        assert panel.owns_touch(MousePos(200, 150)) == owns
        panel._handle_mouse_release(MousePos(200, 150))
    assert tapped == [1]

  def test_only_without_a_destination(self):
    key = tizi.PhoneKey(lambda: None)
    for enabled, destination, size, shown in ((True, False, Size.none, True), (True, True, Size.none, False), (False, False, Size.none, False),
                                              (True, False, Size.full, False)):
      state = SimpleNamespace(navigation_enabled=enabled, nav_destination_set=destination, sm={'selfdriveState': SimpleNamespace(alertSize=size)})
      with mock.patch.object(tizi, 'ui_state', state):
        assert key.is_visible == shown


class TestComma4(DrawingTestCase):
  def test_tap_and_swipe(self):
    code = mock.Mock(is_open=False)
    key = mici.PhoneKey(code)
    for end, opened in ((MousePos(220, 36), 0), (MousePos(295, 40), 1)):  # a swipe goes to another page, a tap opens the code
      key._handle_mouse_press(MousePos(292, 36))
      key._handle_mouse_release(end)
      assert code.open.call_count == opened and key.consumed_touch() == bool(opened) and not key.consumed_touch()

  def test_panel(self):
    panel = mici.NavigationPanel()
    panel.set_rect(rl.Rectangle(275, 0, mici.PANEL_WIDTH, 240))
    panel.code = mock.Mock(is_open=False, stage=ASK)

    def tap(x, y):
      panel._handle_mouse_press(MousePos(x, y))
      panel._handle_mouse_release(MousePos(x, y))

    with mock.patch.object(mici, 'routing', return_value=True):
      tap(400, 100)
      assert not panel.code.open.called and not panel.consumed_touch()
    with mock.patch.object(mici, 'routing', return_value=False):
      tap(400, 100)
      assert panel.code.open.called and panel.consumed_touch()
      panel.code.is_open = True
      tap(400, 215)
      assert panel.code.turn_on.called and not panel.code.close.called
      tap(400, 100)
      assert panel.code.close.called
