"""Rainbow driving path (experimental): pure color math, stock alpha
envelope, no animation, clamped stops."""
import unittest

from openpilot.selfdrive.ui.lib.rainbow_path import rainbow_alpha, rainbow_hue_degrees, rainbow_stops


class TestRainbowPath(unittest.TestCase):
  def test_hue_sweeps_once_and_clamps(self):
    self.assertEqual(rainbow_hue_degrees(0.0), 0.0)
    self.assertEqual(rainbow_hue_degrees(0.5), 180.0)
    self.assertEqual(rainbow_hue_degrees(1.0), 0.0)  # wraps full turn
    self.assertEqual(rainbow_hue_degrees(-3.0), 0.0)
    self.assertEqual(rainbow_hue_degrees(0.25), 90.0)

  def test_alpha_matches_stock_envelope(self):
    self.assertEqual(rainbow_alpha(0.0), 0.4)
    self.assertEqual(rainbow_alpha(0.375), 0.4)
    self.assertAlmostEqual(rainbow_alpha(0.5625), 0.2)
    self.assertEqual(rainbow_alpha(0.75), 0.0)
    self.assertEqual(rainbow_alpha(1.0), 0.0)
    for stop, *_rest, alpha in [(s[0], s[4]) for s in rainbow_stops()]:
      self.assertLessEqual(alpha, 0.4, stop)

  def test_stops_cover_range(self):
    stops = rainbow_stops()
    self.assertEqual(stops[0][0], 0.0)
    self.assertEqual(stops[-1][0], 1.0)
    hues = [s[1] for s in stops[:-1]]
    self.assertEqual(hues, sorted(hues))


if __name__ == "__main__":
  unittest.main()
