"""Theme path colors: stock exact, alpha never above stock."""
import unittest

from openpilot.selfdrive.ui.lib.theme_path import STOCK_ALPHAS, clamp_theme_index, theme_stops


class TestThemePath(unittest.TestCase):
  def test_stock_is_none(self):
    self.assertIsNone(theme_stops(0))
    self.assertIsNone(theme_stops(None))
    self.assertIsNone(theme_stops("junk"))

  def test_themes_use_stock_alpha_envelope(self):
    for index in (1, 2, 3):
      stops = theme_stops(index)
      self.assertEqual([s for s, _ in stops], [0.0, 0.5, 1.0])
      self.assertEqual([rgba[3] for _, rgba in stops], list(STOCK_ALPHAS))
      for _, (r, g, b, _a) in stops:
        self.assertTrue(all(0 <= c <= 255 for c in (r, g, b)))

  def test_index_clamped(self):
    self.assertEqual(clamp_theme_index(-2), 0)
    self.assertEqual(clamp_theme_index(99), 3)


if __name__ == "__main__":
  unittest.main()
