"""Regen won't be enough: the red banner and its sound setting, on both screens."""
import time
import unittest
from unittest import mock

import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import (NAPParamKeys, REGEN_ALARM_LOUD, REGEN_ALARM_LOW, REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_NO_SOUND,
                                                read_regen_alarm, save_regen_alarm)
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.common.transformations.camera import DEVICE_CAMERAS
from openpilot.selfdrive.selfdrived.events import EVENTS
from openpilot.selfdrive.ui.layouts.settings.nap import NAPLayout
from openpilot.selfdrive.ui.layouts.settings.nap_content import (REGEN_ALARM_DESCRIPTION, REGEN_ALARM_LABELS, REGEN_ALARM_LABELS_MICI, REGEN_ALARM_WARNING_WHY,
                                                                REGEN_ALARM_WARNINGS)
from openpilot.selfdrive.ui.mici.layouts.settings import nap as mici_nap
from openpilot.selfdrive.ui.mici.onroad import alert_renderer as mici_renderer
from openpilot.selfdrive.ui.mici.onroad.augmented_road_view import CAM_Y_OFFSET
from openpilot.selfdrive.ui.onroad import alert_renderer as tici_renderer
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets import DialogResult

AlertSize = log.SelfdriveState.AlertSize
EventName = log.OnroadEvent.EventName
KEY, ACCEPTED = NAPParamKeys.REGEN_ALARM, NAPParamKeys.REGEN_ALARM_ACCEPTED
SOFTER = (REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_LOW, REGEN_ALARM_NO_SOUND)


def saved(key, value):
  deadline = time.monotonic() + 5  # some of these writes are not blocking
  while Params().get(key) != value and time.monotonic() < deadline:
    time.sleep(0.01)
  return Params().get(key) == value


class TestRegenBanner(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_never_the_whole_screen_and_the_road_shows_through(self):
    big, small = rl.Rectangle(30, 30, 2100, 1020), rl.Rectangle(60, 0, 476, 240)
    banner = tici_renderer.AlertRenderer.banner_rect(big)
    assert banner.height < 0.45 * big.height and banner.y > big.y + big.height / 2
    assert banner.y + banner.height <= big.y + big.height
    strip = mici_renderer.AlertRenderer.banner_rect(small)
    assert strip.y + strip.height == small.y + small.height
    # on the comma 4 the road meets the horizon 20 px above the middle of the view (CAM_Y_OFFSET). At 22 mph a car
    # 15 m ahead, and everything further away, stays above the strip
    focal, camera_height, zoom = DEVICE_CAMERAS["mici", "os04c10"].narrow_road.focal_length, 1.22, 0.8
    assert small.y + small.height / 2 - CAM_Y_OFFSET + focal * zoom * camera_height / 15 < strip.y
    assert tici_renderer.BANNER_COLOR.a < 0.7 * 255 and mici_renderer.BANNER_ALPHA < 0.7

  def test_only_these_warnings_and_none_is_full_size(self):
    # full size also hides the lane position control, the directions and the developer lines
    for event in tici_renderer.BANNER_EVENTS:
      for event_type, alert in EVENTS[getattr(EventName, event)].items():
        assert tici_renderer.is_banner(f"{event}/{event_type}") and alert.alert_size == AlertSize.mid
    for other in ("", "steerUnavailable/immediateDisable", "preapRegenOnly/warning", "fcw/permanent"):
      assert not tici_renderer.is_banner(other)

  def test_drawn_as_a_banner_even_when_an_alert_asks_for_the_full_screen(self):
    drawn = []
    alert = tici_renderer.Alert("BRAKE NOW", "x", AlertSize.full, 2, alert_type="preapBrakeNow/permanent")
    renderer = tici_renderer.AlertRenderer()
    renderer._draw_banner = lambda rect, a: drawn.append(a)
    renderer._draw_background = lambda *a: self.fail("drawn over the whole screen")
    original, tici_renderer.get_alert = tici_renderer.get_alert, lambda sm: alert
    try:
      renderer._render(rl.Rectangle(0, 0, 2160, 1080))
    finally:
      tici_renderer.get_alert = original
    assert drawn == [alert]

  def test_comma_4_draws_only_the_strip(self):
    # not the red fade over the whole view that other alerts have there, and those keep it
    for alert_type, strip in (("preapBrakeSoon/warning", True), ("preapBrakeNow/permanent", True), ("steerUnavailable/immediateDisable", False)):
      drawn = []
      alert = tici_renderer.Alert("Get Ready To Brake", "x", AlertSize.mid, 2, alert_type=alert_type)
      renderer = mici_renderer.AlertRenderer(alert_source=lambda alert=alert: alert)
      renderer._draw_background = lambda a, drawn=drawn: drawn.append("fade")
      draw_banner = renderer._draw_banner
      renderer._draw_banner = lambda a, drawn=drawn, draw=draw_banner: (drawn.append("strip"), draw(a))
      renderer.render(rl.Rectangle(60, 0, 476, 240))
      assert drawn == (["strip"] if strip else ["fade"])

  def test_3x_setting(self):
    params, layout = Params(), NAPLayout()
    item = layout._regen_alarm_item.action_item
    assert len(REGEN_ALARM_LABELS) == 4 and item.selected_button == REGEN_ALARM_LOUD
    with mock.patch.object(gui_app, "push_widget") as push, mock.patch.object(gui_app, "pop_widget"):
      def tap(choice):
        item.selected_button = choice  # the row marks it before the page hears of it
        item.callback(choice)

      for before in range(4):
        for choice in SOFTER:
          if choice == before:
            continue
          save_regen_alarm(params, before)
          for result, wanted in ((DialogResult.CANCEL, before), (DialogResult.CONFIRM, choice)):
            push.reset_mock()
            tap(choice)
            assert item.selected_button == before == read_regen_alarm(params)  # shown, not accepted
            dialog = push.call_args.args[0]
            dialog._callback(result)
            assert item.selected_button == wanted == read_regen_alarm(params)
        push.reset_mock()
        tap(REGEN_ALARM_LOUD)  # no warning on the way back
        assert read_regen_alarm(params) == REGEN_ALARM_LOUD and not push.called

    save_regen_alarm(params, REGEN_ALARM_NO_SOUND)
    assert NAPLayout()._regen_alarm_item.action_item.selected_button == REGEN_ALARM_NO_SOUND
    layout._reset_all_to_defaults()
    assert saved(KEY, REGEN_ALARM_LOUD) and saved(ACCEPTED, REGEN_ALARM_LOUD)
    assert "If you are not looking at the screen, you miss the warning" in REGEN_ALARM_DESCRIPTION

  def test_comma_4_setting(self):
    params = Params()
    with mock.patch.object(ui_state, "params", params), mock.patch.object(gui_app, "push_widget") as push:
      button = mici_nap.RegenAlarmButton()
      assert button.value == REGEN_ALARM_LABELS_MICI[REGEN_ALARM_LOUD]

      def pick(choice):
        push.reset_mock()
        button._click_callback()
        page = push.call_args.args[0]
        push.reset_mock()
        with mock.patch.object(page, "dismiss", lambda callback: callback()):
          page._scroller._items[choice]._click_callback()

      for before in range(4):
        for choice in SOFTER:
          if choice == before:
            continue
          save_regen_alarm(params, before)
          button.refresh()
          pick(choice)
          warning = push.call_args.args[0]
          assert isinstance(warning, mici_nap.RedWarning)
          assert (warning._warning.text, warning._why.text) == (REGEN_ALARM_WARNINGS[choice], REGEN_ALARM_WARNING_WHY)
          assert warning._warning.get_content_height(gui_app.width - 40) <= 82  # all of it fits above the slider
          assert warning._why.get_content_height(gui_app.width - 40) <= 28
          assert read_regen_alarm(params) == before and button.value == REGEN_ALARM_LABELS_MICI[before]  # shown, not accepted
          warning._slider._on_confirm()
          warning._dismiss_callback()
          assert read_regen_alarm(params) == choice and button.value == REGEN_ALARM_LABELS_MICI[choice]
        pick(REGEN_ALARM_LOUD)  # no warning on the way back
        assert read_regen_alarm(params) == REGEN_ALARM_LOUD and not push.called and button.value == REGEN_ALARM_LABELS_MICI[0]

  def test_the_warning_says_what_is_lost_and_who_brakes(self):
    assert set(REGEN_ALARM_WARNINGS) == set(SOFTER)
    assert "can't brake by itself" in REGEN_ALARM_WARNING_WHY and "You must" in REGEN_ALARM_WARNING_WHY


if __name__ == "__main__":
  unittest.main()
