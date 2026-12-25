import itertools
from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from openpilot.cereal import log
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib.side_view import (OFF, ON, PAUSED, UNKNOWN, WAITS, car_ahead, following_state, fresh, speed_text, steering_state)
from openpilot.selfdrive.ui.onroad import side_view
from openpilot.selfdrive.ui.onroad.augmented_road_view import AugmentedRoadView
from openpilot.selfdrive.ui.onroad.driver_state import BTN_SIZE
from openpilot.selfdrive.ui.onroad.navigation import HEIGHT as NAVIGATION_HEIGHT
from openpilot.selfdrive.ui.onroad.quick_controls import BOTTOM
from openpilot.selfdrive.ui.onroad.side_view import (AHEAD_HEIGHT, AHEAD_Y, QUICK_BOTTOM, STATE_WIDTH, STATE_Y, below_speed, on_a_rail,
                                                     road_rect, tune_rect)
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

Size = log.SelfdriveState.AlertSize
FULL = rl.Rectangle(30, 30, 2100, 1020)
WITH_SIDEBAR = rl.Rectangle(330, 30, 1800, 1020)


def car(**kw):
  return SimpleNamespace(**({"pedalLongActive": False, "preapDriverMaxSpeed": 30.0, "preapCruiseDropped": False,
                             "preapCruiseReturn": "none", "teslaCCNotArmed": False,
                             "preapStockCruiseOn": True} | kw))


def overlap(a, b):
  return a.x < b.x + b.width and b.x < a.x + a.width and a.y < b.y + b.height and b.y < a.y + a.height


class TestWhatItSays(OpenpilotTestCase):
  def test_age(self):
    assert not fresh(100.0, 0.0, 1.0)  # never came
    assert fresh(100.0, 99.2, 1.0) and not fresh(100.0, 98.9, 1.0)
    assert speed_text(True, 57.6) == "58" and speed_text(False, 57.6) == UNKNOWN and speed_text(True, float("nan")) == UNKNOWN

  def test_steering(self):
    assert [steering_state(*x) for x in ((True, True, False), (True, False, False), (True, False, True), (False, True, False))] == [ON, OFF, PAUSED, UNKNOWN]

  def test_following(self):
    assert following_state(True, True, False, car()) == ON
    assert following_state(False, True, False, car()) == UNKNOWN
    assert following_state(True, True, False, car(preapDriverMaxSpeed=0.0)) == OFF  # steering alone, though longActive is true
    assert following_state(True, False, True, car(preapDriverMaxSpeed=0.0)) == OFF
    assert following_state(True, False, True, car()) == PAUSED
    assert following_state(True, False, False, car()) == OFF
    assert following_state(True, True, False, car(teslaCCNotArmed=True)) == OFF  # the car's cruise isn't on
    assert following_state(True, True, False, car(preapStockCruiseOn=False)) == OFF  # below 18 mph
    assert following_state(True, True, False, car(preapCruiseDropped=True)) == WAITS
    assert following_state(True, True, False, car(preapCruiseReturn="slowingStop")) == WAITS
    assert following_state(True, True, False, car(preapCruiseReturn="back")) == ON
    assert following_state(True, True, False, car(preapDriverMaxSpeed=0.0, pedalLongActive=True)) == ON

  def test_car_ahead(self):
    assert car_ahead(True, True, 52.0, 25.0, 26.0, False) == ("2.0 s", "56 mph")
    assert car_ahead(True, True, 52.0, 25.0, 26.0, True) == ("2.0 s", "90 km/h")
    assert car_ahead(True, True, 6.0, -0.3, 0.5, False) == ("20 ft", "0 mph")
    assert car_ahead(True, True, 6.0, 0.0, 0.0, True) == ("6 m", "0 km/h")
    assert car_ahead(True, False, 0.0, 0.0, 26.0, False) == ("none", "")
    assert car_ahead(False, False, 0.0, 0.0, 26.0, False) == (UNKNOWN, "")  # not "none": nobody knows
    assert car_ahead(True, True, float("nan"), 0.0, 26.0, False) == (UNKNOWN, "")


class TestWhereItIs(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")
    cls.view = AugmentedRoadView()

  def boxes(self, content, navigation=None):
    v, below = self.view, below_speed(content)
    right = content.x + content.width - side_view.MARGIN_RIGHT - side_view.WIDTH
    face = rl.Rectangle(content.x + 30, content.y + content.height - 30 - BTN_SIZE, BTN_SIZE, BTN_SIZE)
    return {
      "speed": rl.Rectangle(content.x, content.y, side_view.LEFT, side_view.SPEED_HEIGHT),
      "max": rl.Rectangle(below.x + 60, below.y + 45, 172, 204), "limit": v._speed_limit.place(below), "face": face,
      "lane": v._lane_position.place(content), "quick": v._quick_controls.place(content, navigation, QUICK_BOTTOM),
      "ahead": rl.Rectangle(right, content.y + AHEAD_Y, side_view.WIDTH, AHEAD_HEIGHT),
      "steer": rl.Rectangle(right, content.y + STATE_Y, STATE_WIDTH, AHEAD_HEIGHT),
      "follow": rl.Rectangle(right + STATE_WIDTH + side_view.GAP, content.y + STATE_Y, STATE_WIDTH, AHEAD_HEIGHT),
      "tune": tune_rect(content),
    } | ({"navigation": navigation} if navigation else {})

  def test_nothing_overlaps_or_leaves_its_rail(self):
    for content in (FULL, WITH_SIDEBAR):
      route = rl.Rectangle(content.x + content.width - 500, content.y + 181, 440, NAVIGATION_HEIGHT)
      for navigation in (None, route):
        boxes = self.boxes(content, navigation)
        for (a, ra), (b, rb) in itertools.combinations(boxes.items(), 2):
          assert not overlap(ra, rb), (a, b)
        road = road_rect(content)
        assert road.width > 900
        for name, r in boxes.items():
          assert not overlap(r, road), name
          assert r.y >= content.y and r.y + r.height <= content.y + content.height, name

  def test_off_changes_no_place(self):
    quick = self.view._quick_controls
    before = quick.place(FULL, None)
    after = quick.place(FULL, None, BOTTOM)
    assert (before.x, before.y, before.width, before.height) == (after.x, after.y, after.width, after.height)

  def test_beside_a_key_nothing_happens(self):
    road = road_rect(FULL)
    assert on_a_rail(FULL, MousePos(FULL.x + 5, 700)) and on_a_rail(FULL, MousePos(road.x + road.width + 1, 700))
    assert not on_a_rail(FULL, MousePos(road.x + 1, 700)) and not on_a_rail(FULL, MousePos(road.x + road.width - 1, 700))
    opened, view = [], self.view
    view.set_click_callback(lambda: opened.append(1))
    view._content_rect = FULL
    with mock.patch.object(view, "_side_view", True):
      view._handle_mouse_press(MousePos(FULL.x + 300, 700))
      assert not opened
      view._handle_mouse_press(MousePos(1000, 500))
      assert len(opened) == 1

  def test_tune_is_gone_under_an_alert(self):
    for size in (Size.small, Size.mid, Size.full):
      with mock.patch.object(ui_state, "sm", {"selfdriveState": SimpleNamespace(alertSize=size)}):
        assert tune_rect(FULL).x < -1000

  def test_only_on_this_car_and_switched_on(self):
    for on, fingerprint, shows in ((True, 'TESLA_MODEL_S_PREAP', True), (False, 'TESLA_MODEL_S_PREAP', False), (True, 'TESLA_MODEL_3', False)):
      with mock.patch.object(ui_state, "new_look", on), mock.patch.object(ui_state, "CP", SimpleNamespace(carFingerprint=fingerprint)):
        assert side_view.side_view_on() is shows
    assert not ui_state.new_look
