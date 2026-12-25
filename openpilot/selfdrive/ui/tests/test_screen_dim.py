"""Screen dim cap: stock default exact, alerts always full brightness."""
import unittest

from openpilot.selfdrive.ui.lib.screen_dim import cap_brightness, clamp_screen_dim_index


class TestScreenDim(unittest.TestCase):
  def test_stock_index_changes_nothing(self):
    for brightness in (0, 18, 30, 50, 65, 100):
      self.assertEqual(cap_brightness(brightness, 0, False), brightness)
      self.assertEqual(cap_brightness(brightness, 0, True), brightness)

  def test_cap_applies_only_without_alert(self):
    self.assertEqual(cap_brightness(100, 1, False), 60)
    self.assertEqual(cap_brightness(100, 2, False), 40)
    self.assertEqual(cap_brightness(50, 1, False), 50)   # already below cap
    self.assertEqual(cap_brightness(35, 2, False), 35)

  def test_any_alert_gets_stock_brightness(self):
    for index in (1, 2):
      for brightness in (30, 65, 100):
        self.assertEqual(cap_brightness(brightness, index, True), brightness)

  def test_index_clamped_to_stock_on_junk(self):
    self.assertEqual(clamp_screen_dim_index(None), 0)
    self.assertEqual(clamp_screen_dim_index("junk"), 0)
    self.assertEqual(clamp_screen_dim_index(-1), 0)
    self.assertEqual(clamp_screen_dim_index(99), 2)


if __name__ == "__main__":
  unittest.main()
