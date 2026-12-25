"""Tuning while driving on the 3X: what a tap saves, the ways back, and what the panel leaves alone."""
import itertools
import time
from unittest import mock

import raylib_nb as rl

from opendbc.car.structs import car
from opendbc.car.tesla.preap.cruise_tune import FROM_TEST_DRIVES, TUNE_LIMITS, CruiseTune
from openpilot.cereal import log, messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib.live_tune import CONTROLS, PARAM_BEFORE, PARAM_TUNE, LiveTune
from openpilot.selfdrive.ui.onroad.alert_renderer import AlertRenderer, ALERT_HEIGHTS, ALERT_MARGIN
from openpilot.selfdrive.ui.onroad.live_tune import CLOSE_AFTER_S, LiveTuneButton, LiveTunePanel
from openpilot.selfdrive.ui.onroad.speed_limit import SpeedLimitButton
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached

AlertSize, AlertStatus = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus
CONTENT = (30, 30, 2100, 1020)


def by_name(name):
  return next(c for c in CONTROLS if c.name == name)


class SavedAtOnce:
  """Params, but a write is there when put() returns."""
  def __init__(self, params):
    self.get, self._put = params.get, params.put

  def put(self, key, value):
    self._put(key, value, block=True)


class TestValues(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    self.params = Params()
    self.tune = LiveTune(SavedAtOnce(self.params))

  def saved(self):
    return self.params.get(PARAM_TUNE)

  def test_levels(self):
    for c in CONTROLS:
      low, high = TUNE_LIMITS[c.name]
      assert all(low <= v <= high for v in c.levels) and c.level(CruiseTune()) == c.standard and c.level_text(CruiseTune()) == "Standard"
      # small: no step changes a value by more than half
      assert all(max(a, b) / min(a, b) <= 1.5 for a, b in itertools.pairwise(c.levels)), c.name
      assert len(c.feel) == 3

  def test_steps_stop_at_the_ends_and_standard_is_not_saved(self):
    c = by_name("gain_down")
    for _ in range(20):
      self.tune.step(c, 1)
    assert self.saved() == {"gain_down": 0.16} and c.level_text(self.tune.tune) == "Stronger 4"
    for _ in range(4):
      self.tune.step(c, -1)
    assert self.saved() == {} and self.tune.is_standard

  def test_back_to_before_and_forth(self):
    self.params.put(PARAM_TUNE, {"jerk_up": 0.2, "gain_up": 0.35, "nonsense": 3}, block=True)
    self.tune.step(by_name("gain_down"), 1)
    self.tune.step(by_name("up_strength"), -1)
    changed = {"jerk_up": 0.2, "gain_up": 0.35, "gain_down": 0.26, "up_strength": 0.9}
    assert self.saved() == changed and self.tune.can_go_back
    self.tune.before()
    assert self.saved() == {"jerk_up": 0.2, "gain_up": 0.35} and self.tune.can_go_forth and not self.tune.can_go_back
    self.tune.before()
    assert self.saved() == changed and self.tune.can_go_back
    self.tune.standard()
    assert self.saved() == {} and self.tune.can_go_back
    self.tune = LiveTune(SavedAtOnce(self.params))  # the screen process started again: the way back is still there
    self.tune.before()
    assert self.saved() == {"jerk_up": 0.2, "gain_up": 0.35}

  def test_nothing_to_go_back_to(self):
    assert not self.tune.can_go_back and not self.tune.can_go_forth
    self.tune.before()
    self.tune.standard()
    assert self.saved() is None and self.params.get(PARAM_BEFORE) is None

  def test_from_test_drives(self):
    self.tune.step(by_name("jerk_up"), 1)
    self.tune.from_test_drives()
    assert self.saved() == FROM_TEST_DRIVES and self.tune.is_from_test_drives

  def test_a_measured_value_between_two_levels(self):
    self.params.put(PARAM_TUNE, {"gain_down": 0.17}, block=True)
    c = by_name("gain_down")
    assert c.level_text(self.tune.tune) == "Stronger 4"
    self.tune.step(c, -1)
    assert self.saved() == {"gain_down": 0.19}


class TestPanel(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    if not rl.is_window_ready():
      gui_app.init_window("test")
    self.params = Params()
    cp = car.CarParams.new_message(carFingerprint='TESLA_MODEL_S_PREAP', openpilotLongitudinalControl=True)
    cp.safetyConfigs = [{"safetyModel": "tesla", "safetyParam": 40}]
    for name, value in {"params": self.params, "CP": cp}.items():
      p = mock.patch.object(ui_state, name, value)
      p.start()
      self.addCleanup(p.stop)
    self.panel = LiveTunePanel()
    self.button = LiveTuneButton(self.panel)
    self._alert()

  def _alert(self, size=AlertSize.none, status=AlertStatus.normal, kind=""):
    m = messaging.new_message("selfdriveState", valid=True)
    m.selfdriveState.alertSize, m.selfdriveState.alertStatus, m.selfdriveState.alertType = size, status, kind
    ui_state.sm.update_msgs(time.monotonic(), [m.as_reader()])
    content = rl.Rectangle(*CONTENT)
    self.panel.render(self.panel.place(content))
    self.button.render(self.button.place(content))

  def _tap(self, key):
    r = self.panel._keys()[key]
    pos = MousePos(r.x + r.width / 2, r.y + r.height / 2)
    assert self.panel.owns_touch(pos)
    self.panel._handle_mouse_press(pos)
    self.panel._handle_mouse_release(pos)

  def test_taps(self):
    assert not self.panel.is_visible
    self.button._handle_mouse_release(None)
    self._alert()
    assert self.panel.is_visible
    self._tap("more")
    self._tap("next")
    self._tap("less")
    assert self.panel.tune.saved == {"gain_down": 0.26, "jerk_down": 0.32}
    self._tap("previous")
    self._tap("previous")
    assert self.panel._index == len(CONTROLS) - 1
    self._tap("before")
    assert self.panel.tune.is_standard
    r = self.panel._keys()
    self.panel._handle_mouse_press(MousePos(r["less"].x + 5, r["less"].y + 5))
    self.panel._handle_mouse_release(MousePos(r["more"].x + 5, r["more"].y + 5))  # slid over
    assert self.panel.tune.is_standard

  def test_closes_by_itself(self):
    self.panel.toggle()
    self.panel._touched -= CLOSE_AFTER_S + 1
    self._alert()
    assert not self.panel.is_open

  def test_makes_room_for_warnings(self):
    self.panel.toggle()
    self._alert(AlertSize.mid, AlertStatus.normal)
    assert self.panel.is_visible and self.button.is_visible
    self._alert(AlertSize.mid, AlertStatus.critical)
    assert not self.panel.is_visible and self.button.is_visible
    self._alert(AlertSize.full, AlertStatus.userPrompt, "preapBrakeSoon/warning")
    assert not self.panel.is_visible
    self._alert(AlertSize.full)
    assert not self.panel.is_visible and not self.button.is_visible
    self._alert()
    assert self.panel.is_visible

  def test_only_with_stalk_following(self):
    ui_state.CP.safetyConfigs[0].safetyParam = 0
    self._alert()
    assert not self.button.is_visible
    ui_state.CP.safetyConfigs[0].safetyParam = 40
    ui_state.CP.carFingerprint = "HONDA_CIVIC"
    self._alert()
    assert not self.button.is_visible

  def test_covers_nothing_else(self):
    content = rl.Rectangle(*CONTENT)
    limit = SpeedLimitButton()
    limit.set_rect(limit.place(content))
    panel, button, near_limit = self.panel.place(content), self.button._hit_rect, limit._hit_rect
    self.button.set_rect(self.button.place(content))
    button = self.button._hit_rect
    top_of_alerts = min(AlertRenderer.banner_rect(content).y, content.y + content.height - max(ALERT_HEIGHTS.values()) + ALERT_MARGIN)
    assert panel.y + panel.height < top_of_alerts and self.button._rect.y + self.button._rect.height < top_of_alerts
    assert panel.x > near_limit.x + near_limit.width and panel.x > button.x + button.width
    assert button.y >= near_limit.y + near_limit.height
    speed = measure_text_cached(self.panel._bold, "88", 176).x  # the car's own speed in the middle
    assert panel.x + panel.width < content.x + content.width / 2 - speed / 2
    keys = self.panel._keys()
    assert all(k.width >= 116 and k.height >= 116 for k in keys.values())
    assert not any(rl.check_collision_recs(a, b) for a, b in itertools.combinations(keys.values(), 2))

  def test_words_fit(self):
    for c in CONTROLS:
      assert all(measure_text_cached(self.panel._medium, line, 30).x < 560 for line in c.feel), c.name
      assert all(measure_text_cached(self.panel._bold, line, 42).x < 312 for line in c.title), c.name
      assert all(measure_text_cached(self.panel._bold, w, 36).x < 165 for w in (c.less, c.more)), c.name
      for value in c.levels:
        assert measure_text_cached(self.panel._semi_bold, c.level_text(CruiseTune(**{c.name: value})), 34).x < 190
