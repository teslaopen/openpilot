"""The driver's own limit: the panel beside the LIMIT box on the 3X, and the row in the quick controls of the comma 4."""
import time
from unittest import mock

import raylib_nb as rl

from opendbc.car.structs import car
from openpilot.cereal import log, messaging
from openpilot.common.constants import CV
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.speedlimit import PARAM_CORRECT
from openpilot.selfdrive.ui.lib import quick_controls
from openpilot.selfdrive.ui.lib.dev_hud import collect_hud_lines
from openpilot.selfdrive.ui.lib.live_tune import LiveTune
from openpilot.selfdrive.ui.lib.quick_controls import QuickControls
from openpilot.selfdrive.ui.lib.speed_limit import LimitEditor
from openpilot.selfdrive.ui.onroad import speed_limit_panel
from openpilot.selfdrive.ui.onroad.augmented_road_view import AugmentedRoadView
from openpilot.selfdrive.ui.tests.test_quick_controls import Settings as WrittenAtOnce
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

MPH = CV.MPH_TO_MS
Size, Status = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus
CONTENT = rl.Rectangle(30, 30, 2100, 1020)


class Settings(WrittenAtOnce):
  def put_bool(self, key, value, block=True):
    super().put_bool(key, value)


class Case(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    if not rl.is_window_ready():
      gui_app.init_window("test")
    self.settings = Settings()
    cp = car.CarParams.new_message(carFingerprint='TESLA_MODEL_S_PREAP', openpilotLongitudinalControl=True)
    for name, value in {"params": self.settings, "CP": cp, "speed_limit_assist": True, "speed_limit_offset": 0, "started": True, "is_metric": False}.items():
      p = mock.patch.object(ui_state, name, value)
      p.start()
      self.addCleanup(p.stop)
    self.see(45)

  def see(self, mph=0.0, status="known", sure=True, corrected=False, alert=(Size.none, Status.normal), v=40, age=0.0, **ahead):
    msgs = [messaging.new_message(s, valid=True) for s in ("speedLimitMap", "selfdriveState", "carState")]
    msgs[0].speedLimitMap = {"speedLimit": mph * MPH, "roadLimit": mph * MPH, "status": status, "canCorrect": sure, "corrected": corrected} | ahead
    msgs[1].selfdriveState.alertSize, msgs[1].selfdriveState.alertStatus = alert
    msgs[2].carState.vEgo = v * MPH
    ui_state.sm.update_msgs(time.monotonic() - age, [m.as_reader() for m in msgs])

  @property
  def request(self):
    request = self.settings.get(PARAM_CORRECT)
    self.settings.remove(PARAM_CORRECT)
    return request


class TestPanel(Case):
  def setUp(self):
    super().setUp()
    self.view = AugmentedRoadView()
    self.panel, self.box = self.view._limit_panel, self.view._speed_limit

  def draw(self):
    self.box.render(self.box.place(CONTENT))
    self.panel.render(self.panel.place(CONTENT))

  def tap_box(self):
    self.box._handle_mouse_release(MousePos(0, 0))
    self.draw()

  def tap(self, key, end=None):
    r, e = self.panel._keys()[key], self.panel._keys()[end or key]
    at = MousePos(r.x + r.width / 2, r.y + r.height / 2)
    assert self.panel.owns_touch(at)
    self.panel._handle_mouse_press(at)
    self.panel._handle_mouse_release(MousePos(e.x + e.width / 2, e.y + e.height / 2))
    self.draw()

  def test_less_more_and_save(self):
    self.draw()
    self.tap_box()
    assert self.panel.is_open and self.request == {"do": "mark"} and self.panel.editor.number == 45
    self.tap("less")
    self.tap("less")
    self.tap("more")
    self.tap("less", end="more")  # slid off
    assert self.panel.editor.number == 40 and self.request is None  # nothing changes without SAVE
    self.tap("save")
    request = self.request
    assert request["do"] == "save" and abs(request["limit"] - 40 * MPH) < 1e-6
    assert not self.panel.is_open and ui_state.speed_limit_assist

  def test_back_to_the_map_only_with_an_own_number(self):
    self.tap_box()
    self.request  # noqa: B018
    self.tap("map")
    assert self.panel.is_open and self.request is None
    self.see(45, corrected=True)
    self.tap("map")
    assert not self.panel.is_open and self.request == {"do": "map"}

  def test_not_sure_which_road_saves_nothing(self):
    self.see(45, sure=False)
    self.tap_box()
    self.request  # noqa: B018
    self.tap("save")
    assert self.panel.is_open and self.request is None
    self.see(45, age=10)
    self.tap("save")
    assert self.request is None

  def test_off_and_on_again(self):
    self.tap_box()
    self.tap("off")
    assert not ui_state.speed_limit_assist and not self.settings.params.get_bool("NAPSpeedLimitAssist") and not self.panel.is_open
    self.tap_box()  # off: one tap switches it on, and opens nothing
    assert ui_state.speed_limit_assist and self.settings.params.get_bool("NAPSpeedLimitAssist") and not self.panel.is_open

  def test_closes_by_itself_and_for_warnings(self):
    self.tap_box()
    self.see(45, alert=(Size.mid, Status.critical))
    self.draw()
    assert not self.panel.is_visible
    self.see(45)
    self.draw()
    assert self.panel.is_visible
    self.panel._touched -= speed_limit_panel.CLOSE_AFTER_S + 1
    self.draw()
    assert not self.panel.is_open
    self.tap_box()
    self.tap_box()
    assert not self.panel.is_open  # the box closes it too

  def test_one_panel_at_a_time(self):
    tune = self.view._live_tune
    tune.toggle()
    self.tap_box()
    assert self.panel.is_open and not tune.is_open
    tune.toggle()
    self.draw()
    assert tune.is_open and not self.panel.is_open

  def test_keys_are_on_the_panel_and_apart(self):
    self.tap_box()
    keys, p = list(self.panel._keys().values()), self.panel._rect
    for i, k in enumerate(keys):
      assert k.x >= p.x and k.y >= p.y and k.x + k.width <= p.x + p.width and k.y + k.height <= p.y + p.height and min(k.width, k.height) > 100
      assert not any(rl.check_collision_recs(k, other) for other in keys[i + 1:])
    box = self.box._hit_rect
    assert not rl.check_collision_recs(p, box)

  def test_what_the_box_says(self):
    def title():
      return self.box._title(ui_state.speed_limit_assist, False)
    assert title() == "LIMIT"
    self.see(45, corrected=True)
    assert title() == "YOURS"
    self.see(55, aheadFor="limit", aheadSpeed=25 * MPH, aheadDistance=300)
    assert title() == "NEXT 25"
    self.see(55, aheadFor="curve", aheadSpeed=30 * MPH, aheadDistance=300)
    assert title() == "CURVE 30"
    ui_state.speed_limit_assist = False
    assert title() == "LIMIT"  # it slows for nothing


class TestNumbers(Case):
  def test_steps_are_on_the_fives_and_have_ends(self):
    e = LimitEditor(self.settings)
    e.begin(37 * MPH, 0, False)
    assert e.number == 37
    e.step(1)
    assert e.number == 40
    e.begin(37 * MPH, 0, False)
    e.step(-1)
    assert e.number == 35
    for _ in range(30):
      e.step(-1)
    assert e.number == 15 and not e.can_step(-1)
    for _ in range(30):
      e.step(1)
    assert e.number == 85 and not e.can_step(1)
    e.begin(0, 43 * MPH, False)  # no limit: from the car's speed
    assert e.number == 45

  def test_metric(self):
    e = LimitEditor(self.settings)
    e.begin(80 / 3.6, 0, True)
    e.step(-1)
    e.save()
    assert e.number == 70 and abs(self.request["limit"] - 70 / 3.6) < 1e-6

  def test_developer_lines(self):
    self.settings.put_bool("NAPSpeedLimitAssist", True)
    self.see(55, speedLimit=40 * MPH, aheadFor="limit", aheadSpeed=25 * MPH)
    line = next(line for line in collect_hud_lines(ui_state.sm, self.settings.params) if line.startswith("Speed limit"))
    assert line == "Speed limit 55 mph +0, cap 40 mph (map, slowing)"


class TestComma4(Case):
  def setUp(self):
    super().setUp()
    self.controls = QuickControls(self.settings, LiveTune(self.settings), lambda: None, lambda *a: None)
    self.row = self.controls.road_limit

  def wait(self, seconds):
    with mock.patch.object(quick_controls.time, "monotonic", return_value=time.monotonic() + seconds):
      self.controls.save_road_limit()

  def test_saves_by_itself_after_the_last_press(self):
    assert self.row.value() == "45"
    self.row.step(-1)
    assert self.request == {"do": "mark"}
    self.row.step(-1)
    assert self.row.value() == "35, saving"
    self.wait(1)
    assert self.request is None
    self.wait(3)
    assert abs(self.request["limit"] - 35 * MPH) < 1e-6
    self.wait(6)
    assert self.request is None  # once
    self.see(35, corrected=True)
    assert self.row.value() == "35, yours"

  def test_below_the_lowest_is_the_maps(self):
    self.see(20, corrected=True)
    self.row.step(-1)
    self.request  # noqa: B018
    self.row.step(-1)
    assert self.row.value() == "map's" and not self.row.can_step(-1)
    self.row.step(1)
    assert self.row.value() == "15, saving"
    self.row.step(-1)
    self.wait(3)
    assert self.request == {"do": "map"}

  def test_only_where_the_road_is_sure(self):
    self.see(45, sure=False)
    assert not self.row.can_step(1) and not self.row.can_step(-1)
    self.see(0, status="noLimit")
    assert self.row.value() == "not known" and self.row.can_step(1)
