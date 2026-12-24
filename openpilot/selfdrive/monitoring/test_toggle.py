"""Driver monitoring face-icon tap-to-toggle state machine + layout.

Pure logic with a fake stored-params dict. A "restart" is a new
FakeParams over the same dict, like the persistent params surviving
reboot. Layout checks use real device dimensions: comma 3X large
screen 2160x1080, comma 4 small screen 536x240.
"""
import unittest

from openpilot.selfdrive.monitoring.toggle import (
  ICON_BLOCKED_CRITICAL_ALERT, ICON_NEEDS_ACKNOWLEDGEMENT, ICON_TURNED_OFF, ICON_TURNED_ON,
  LARGE_ICON_SIZE, LARGE_SCREEN, SMALL_ICON_SHIFT_WHEN_OFF, SMALL_LABEL_HEIGHT, SMALL_SCREEN,
  acknowledge_and_turn_off, driver_monitoring_enabled, driver_monitoring_off_acknowledged,
  large_icon_touch_rect, large_label_rect, rects_overlap, reset_acknowledgement,
  set_driver_monitoring, small_icon_touch_rect, small_label_rect, toggle_from_icon,
)


class FakeParams:
  """Stored settings dict; share the dict to simulate a restart."""

  def __init__(self, store=None):
    self.store = {} if store is None else store

  def get(self, key, return_default=False):
    return self.store.get(key)

  def get_bool(self, key):
    return bool(self.store.get(key, False))

  def put_bool(self, key, value, block=False):
    self.store[key] = bool(value)


class TestIconToggle(unittest.TestCase):
  def test_default_on_and_icon_cannot_turn_off_before_acknowledgement(self):
    params = FakeParams()
    assert driver_monitoring_enabled(params) is True
    assert toggle_from_icon(params) == ICON_NEEDS_ACKNOWLEDGEMENT
    assert driver_monitoring_enabled(params) is True
    assert not driver_monitoring_off_acknowledged(params)

  def test_acknowledge_in_settings_then_icon_toggles_both_ways(self):
    params = FakeParams()
    acknowledge_and_turn_off(params, source="settings")
    assert driver_monitoring_off_acknowledged(params)
    assert driver_monitoring_enabled(params) is False
    assert toggle_from_icon(params) == ICON_TURNED_ON
    assert driver_monitoring_enabled(params) is True
    assert toggle_from_icon(params) == ICON_TURNED_OFF
    assert driver_monitoring_enabled(params) is False
    assert toggle_from_icon(params) == ICON_TURNED_ON

  def test_on_is_instant_even_during_critical_alert_and_without_acknowledgement(self):
    params = FakeParams()
    acknowledge_and_turn_off(params, source="settings")
    reset_acknowledgement(params, source="settings")
    assert driver_monitoring_enabled(params) is False
    assert toggle_from_icon(params, critical_alert=True) == ICON_TURNED_ON
    assert driver_monitoring_enabled(params) is True

  def test_off_refused_during_critical_alert(self):
    params = FakeParams()
    acknowledge_and_turn_off(params, source="settings")
    toggle_from_icon(params)  # back on
    assert toggle_from_icon(params, critical_alert=True) == ICON_BLOCKED_CRITICAL_ALERT
    assert driver_monitoring_enabled(params) is True
    assert toggle_from_icon(params) == ICON_TURNED_OFF

  def test_reset_rearms_warning_without_changing_on_off(self):
    params = FakeParams()
    acknowledge_and_turn_off(params, source="settings")
    toggle_from_icon(params)  # on
    reset_acknowledgement(params, source="settings")
    assert driver_monitoring_enabled(params) is True
    assert not driver_monitoring_off_acknowledged(params)
    assert toggle_from_icon(params) == ICON_NEEDS_ACKNOWLEDGEMENT
    assert driver_monitoring_enabled(params) is True

  def test_acknowledgement_and_state_persist_across_restart(self):
    store = {}
    params = FakeParams(store)
    acknowledge_and_turn_off(params, source="settings")
    restarted = FakeParams(store)
    assert driver_monitoring_off_acknowledged(restarted)
    assert driver_monitoring_enabled(restarted) is False
    assert toggle_from_icon(restarted) == ICON_TURNED_ON
    assert toggle_from_icon(FakeParams(store)) == ICON_TURNED_OFF

  def test_settings_and_icon_share_one_setting(self):
    params = FakeParams()
    acknowledge_and_turn_off(params, source="settings")
    set_driver_monitoring(params, True, source="settings")
    assert toggle_from_icon(params) == ICON_TURNED_OFF
    set_driver_monitoring(params, True, source="settings")
    assert driver_monitoring_enabled(params) is True
    assert toggle_from_icon(params) == ICON_TURNED_OFF
    assert driver_monitoring_enabled(params) is False


class TestIconLayout(unittest.TestCase):
  def test_large_label_above_icon_fully_on_screen(self):
    for is_rhd in (False, True):
      label = large_label_rect(is_rhd)
      touch = large_icon_touch_rect(is_rhd, monitor_off=True)
      # Icon: centre 156 px from corner edges, top 252 px from bottom.
      icon_top = LARGE_SCREEN[1] - 252
      assert label[1] + label[3] < icon_top, "label must be above the icon"
      assert label[1] >= 0 and label[0] >= 0
      assert label[0] + label[2] <= LARGE_SCREEN[0]
      assert label[1] + label[3] <= LARGE_SCREEN[1]
      # Touch target includes label + icon and stays on screen.
      assert touch[0] <= label[0] and touch[1] <= label[1]
      assert touch[0] + touch[2] >= label[0] + label[2]
      assert touch[1] + touch[3] == LARGE_SCREEN[1]
      assert touch[2] >= LARGE_ICON_SIZE and touch[3] >= LARGE_ICON_SIZE
      # Clear of the MAX box (top-left) and lane-position control
      # (top-right), and of centred alert text.
      assert not rects_overlap(touch, (0, 0, 420, 300))
      assert not rects_overlap(touch, (LARGE_SCREEN[0] - 520, 0, 520, 220))
      assert not rects_overlap(touch, (580, 780, 1000, 220))

  def test_large_no_label_space_reserved_when_on(self):
    touch = large_icon_touch_rect(monitor_off=False)
    assert touch == (0, LARGE_SCREEN[1] - 252, 252, 252)

  def test_small_label_above_icon_fully_on_screen(self):
    for nav in (False, True):
      label = small_label_rect(nav)
      touch = small_icon_touch_rect(nav, monitor_off=True)
      icon_top = 6 + SMALL_ICON_SHIFT_WHEN_OFF  # rect y=6, shifted down when off
      assert label[1] + label[3] <= icon_top, "label must be above the icon"
      assert label[3] == SMALL_LABEL_HEIGHT
      assert 0 <= label[0] and label[0] + label[2] <= SMALL_SCREEN[0]
      assert 0 <= label[1] and label[1] + label[3] <= SMALL_SCREEN[1]
      assert touch[0] == 0 and touch[1] == 0
      assert touch[1] + touch[3] >= icon_top + 60  # includes whole icon
      assert touch[1] + touch[3] <= SMALL_SCREEN[1]
      # Clear of MAX/set-speed in the camera area (starts after the
      # 72 px side panel; in navigation mode it is transient top-left
      # and the persistent off state deliberately wins).
      if not nav:
        assert not rects_overlap(touch, (72, 0, 200, 160))
        assert not rects_overlap(label, (72, 0, 200, 160))


if __name__ == "__main__":
  unittest.main()
