"""The speed limit button on the 3X driving screen, and what the settings say about the map."""
import time
from unittest import mock

import raylib_nb as rl

from opendbc.car.structs import car
from openpilot.cereal import log, messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib.speed_limit import can_request_map, limit_number, map_status_text, offset_text, request_map
from openpilot.selfdrive.ui.onroad.speed_limit import HEIGHT, SpeedLimitButton
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos, gui_app

AlertSize = log.SelfdriveState.AlertSize


class TestSpeedLimitButton(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    if not rl.is_window_ready():
      gui_app.init_window("test")
    self.params = Params()
    cp = car.CarParams.new_message(carFingerprint='TESLA_MODEL_S_PREAP', openpilotLongitudinalControl=True)
    for name, value in {"params": self.params, "CP": cp, "speed_limit_assist": False, "speed_limit_offset": 0}.items():
      p = mock.patch.object(ui_state, name, value)
      p.start()
      self.addCleanup(p.stop)
    self.opened = []
    self.button = SpeedLimitButton(lambda: self.opened.append(1))
    self.rect = self.button.place(rl.Rectangle(30, 30, 2100, 1020))

  def _show(self, mph=0.0, status="noLimit", alert=AlertSize.none, age=0.0):
    ui_state.sm.update_msgs(time.monotonic() - age, [])
    msgs = [messaging.new_message(s, valid=True) for s in ("speedLimitMap", "selfdriveState")]
    msgs[0].speedLimitMap.roadLimit, msgs[0].speedLimitMap.status, msgs[1].selfdriveState.alertSize = mph * 0.44704, status, alert
    ui_state.sm.update_msgs(time.monotonic() - age, [m.as_reader() for m in msgs])
    texts = []
    with mock.patch.object(self.button, "_text", lambda font, text, size, y, color: texts.append((text, (color.r, color.g, color.b)))):
      self.button.render(self.rect)
    return texts

  def test_a_tap_switches_the_saved_setting_on(self):
    self._show(45, "known")
    middle = MousePos(self.rect.x + 80, self.rect.y + 90)
    for opened in (0, 1, 2):  # the first one switches it on, the next ones open and close the panel (test_speed_limit_panel.py)
      assert self.button.owns_touch(middle)
      self.button._handle_mouse_release(middle)
      assert self.params.get_bool("NAPSpeedLimitAssist") and ui_state.speed_limit_assist and len(self.opened) == opened
    assert self.button.owns_touch(MousePos(self.rect.x - 20, self.rect.y + 90))
    assert not self.button.owns_touch(MousePos(self.rect.x + 80, self.rect.y + HEIGHT + 60))
    self._show(45, "known", alert=AlertSize.full)
    assert not self.button.is_visible and not self.button.owns_touch(middle)

  def test_a_stop_sign_on_the_map(self):
    v = 20.0
    for assist in (False, True):
      ui_state.speed_limit_assist = assist
      titles = []
      for stop_speed in (0.0, v - 2, v + 5):  # none, slowing for it, still far away
        ui_state.sm.update_msgs(time.monotonic(), [])
        msgs = [messaging.new_message(s, valid=True) for s in ("speedLimitMap", "carState")]
        msgs[0].speedLimitMap.stopSpeed, msgs[1].carState.vEgo = stop_speed, v
        ui_state.sm.update_msgs(time.monotonic(), [m.as_reader() for m in msgs])
        titles.append(self.button._title(assist, False))
      assert titles == ["LIMIT", "STOP SIGN", "LIMIT"]

  def test_on_off_and_not_known_look_different(self):
    off = self._show(45, "known")
    assert [t for t, _ in off] == ["LIMIT", "45", "OFF"]
    ui_state.speed_limit_assist = True
    on, unknown, no_map = self._show(45, "known"), self._show(0, "noLimit"), self._show(0, "noMap")
    assert [t for t, _ in on] == ["LIMIT", "45", "ON"] and [t for t, _ in unknown] == ["LIMIT", "not", "known", "ON"]
    assert [t for t, _ in no_map] == ["LIMIT", "no", "map", "ON"]
    assert len({off[0][1], on[0][1], unknown[0][1]}) == 3
    held = self._show(45, "held")
    assert [t for t, _ in held] == ["HELD", "45", "ON"] and held[0][1] not in {off[0][1], on[0][1], unknown[0][1]}
    assert self._show(45, "known", age=6.0)[1][0] == "no"  # speedlimitd died

  def test_numbers(self):
    assert limit_number(45 * 0.44704, False) == "45" and limit_number(50 / 3.6, True) == "50"
    assert [offset_text(v, False) for v in (-5, 0, 5)] == ["-5", "", "+5"] and offset_text(5, True) == "+8"

  def test_map_status(self):
    assert map_status_text(None, True, False) == "Looking" and map_status_text(None, False, False) == "Not on this comma"
    down = {"state": "downloading", "name": "Ohio", "size": 317_000_000, "percent": 40}
    assert map_status_text(down, True, False) == "Ohio: 40% of 317 MB" and map_status_text(down, True, True) == "Goes on when parked"
    assert map_status_text({"state": "waiting", "phone": True}, True, False) == "Phone hotspot: tap to use it"
    assert map_status_text({"state": "ready", "name": "Ohio", "made": 1798156800}, True, False).startswith("Ohio, Dec 2")
    area = {"state": "area", "done": 1_200_000, "size": 6_700_000}
    assert map_status_text(area, True, False) == map_status_text(area, True, True) == "Getting this area: 1.2 of 6.7 MB"
    assert map_status_text({"state": "parked"}, True, True) == "Comes when parked"
    here = {"state": "ready", "name": "This area", "made": 1798156800}
    for started in (False, True):
      for status in (area, here, {"state": "parked"}):
        assert len(map_status_text(status, True, started, small=True)) <= 19
    assert not can_request_map(area, False)
    for status in (down, area, here, {"state": "phoneLimit"}, {"state": "waiting", "phone": True}, {"state": "waiting", "phone": False}, {"state": "noPosition"},
                   {"state": "failed", "why": "x" * 50}, {"state": "packing", "name": "Ohio", "percent": 100}):
      assert len(map_status_text(status, True, False, small=True)) <= 19
    assert can_request_map(None, False) and not can_request_map(None, True) and not can_request_map(down, False)
    self.params.put("SpeedLimitMapStatus", {"state": "failed", "why": "x"}, block=True)
    request_map(self.params)
    assert self.params.get_bool("SpeedLimitMapRequest") and self.params.get("SpeedLimitMapStatus") is None
