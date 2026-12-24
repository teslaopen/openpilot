"""Regen won't be enough: the red banner and its sound setting, on both screens."""
import time
import unittest

import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import NAPParamKeys, REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_NO_SOUND
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.common.transformations.camera import DEVICE_CAMERAS
from openpilot.selfdrive.selfdrived.events import EVENTS
from openpilot.selfdrive.ui.layouts.settings.nap import NAPLayout
from openpilot.selfdrive.ui.layouts.settings.nap_content import REGEN_ALARM_DESCRIPTION, REGEN_ALARM_LABELS, REGEN_ALARM_LABELS_MICI
from openpilot.selfdrive.ui.mici.layouts.settings import nap as mici_nap
from openpilot.selfdrive.ui.mici.onroad import alert_renderer as mici_renderer
from openpilot.selfdrive.ui.mici.onroad.augmented_road_view import CAM_Y_OFFSET
from openpilot.selfdrive.ui.onroad import alert_renderer as tici_renderer
from openpilot.system.ui.lib.application import MousePos, gui_app

AlertSize = log.SelfdriveState.AlertSize
EventName = log.OnroadEvent.EventName
KEY = NAPParamKeys.REGEN_ALARM


def saved(value):
  deadline = time.monotonic() + 5  # some of these writes are not blocking
  while Params().get(KEY) != value and time.monotonic() < deadline:
    time.sleep(0.01)
  return Params().get(KEY) == value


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
    Params().remove(KEY)
    layout = NAPLayout()
    action = layout._regen_alarm_item.action_item
    assert len(REGEN_ALARM_LABELS) == 4 and action.selected_button == REGEN_ALARM_LOW_THEN_LOUD
    for choice in (3, 0, 2, 1):
      action.callback(choice)
      assert saved(choice) and layout._regen_alarm_item.description_visible
      assert NAPLayout()._regen_alarm_item.action_item.selected_button == choice
    action.callback(REGEN_ALARM_NO_SOUND)
    layout._reset_all_to_defaults()
    assert saved(REGEN_ALARM_LOW_THEN_LOUD)
    assert "If you are not looking at the screen, you miss the warning" in REGEN_ALARM_DESCRIPTION

  def test_comma_4_setting(self):
    Params().remove(KEY)
    pushed = []
    original, mici_nap.gui_app.push_widget = mici_nap.gui_app.push_widget, pushed.append
    try:
      layout = mici_nap.NAPLayoutMici()
      button = next(b for b in layout._scroller._items if getattr(b, "_param", None) == KEY)
      assert button.value == REGEN_ALARM_LABELS_MICI[REGEN_ALARM_LOW_THEN_LOUD]
      for choice in (2, 3, 0, 1):
        button._handle_mouse_release(MousePos(0, 0))
        assert button.value == REGEN_ALARM_LABELS_MICI[choice] and saved(choice)
        assert len(pushed) == (choice != 2)  # no sound says at once what that means
      Params().put(KEY, 9, block=True)
      assert mici_nap.RegenAlarmButton().value == REGEN_ALARM_LABELS_MICI[REGEN_ALARM_LOW_THEN_LOUD]
    finally:
      mici_nap.gui_app.push_widget = original
      Params().remove(KEY)


if __name__ == "__main__":
  unittest.main()
