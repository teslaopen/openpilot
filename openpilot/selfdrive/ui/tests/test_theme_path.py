"""Theme path colors: stock exact, alpha never above stock."""
import unittest
from unittest import mock

import numpy as np

from openpilot.selfdrive.ui.lib.theme_path import STOCK_ALPHAS, THEME_COLORS, clamp_theme_index, theme_stops
from openpilot.selfdrive.ui.mici.onroad import model_renderer as mici_renderer
from openpilot.selfdrive.ui.onroad import model_renderer
from openpilot.selfdrive.ui.ui_state import ui_state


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
    self.assertEqual(clamp_theme_index(99), 0)

  def test_both_screens_draw_it(self):
    for module in (model_renderer, mici_renderer):
      renderer = module.ModelRenderer()
      renderer._path.projected_points = np.zeros((4, 2), dtype=np.float32)
      with mock.patch.object(model_renderer, "draw_polygon") as draw, mock.patch.object(ui_state, "has_longitudinal_control", False):
        def first_color(theme, rainbow, r=renderer, d=draw):
          with mock.patch.object(ui_state, "theme", theme), mock.patch.object(ui_state, "rainbow_path", rainbow):
            r._draw_path()
          c = d.call_args.kwargs["gradient"].colors[0]
          return c.r, c.g, c.b

        normal, rainbow = first_color(0, False), first_color(0, True)
        with self.subTest(module.__name__):
          for theme, colors in THEME_COLORS.items():
            assert first_color(theme, False) == colors[0] != normal
            assert first_color(theme, True) == rainbow


if __name__ == "__main__":
  unittest.main()
