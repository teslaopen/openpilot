"""Colors for the driving path, off by default. Display only.

Only the path changes, never more opaque than before. Lane lines, the lead car and warnings
keep their colors, and the rainbow path wins over a theme. The normal path turns from green
to red as the car slows; a fixed color hides that, and the settings say so.
"""

# (red, green, blue) per stop; alpha comes from the stock envelope below.
THEME_COLORS = {
  1: ((64, 224, 96), (140, 255, 120), (140, 255, 120)),      # frog green
  2: ((64, 144, 255), (120, 200, 255), (120, 200, 255)),     # blue
  3: ((255, 80, 80), (64, 224, 96), (255, 80, 80)),          # holiday
}
THEME_STOPS = (0.0, 0.5, 1.0)
STOCK_ALPHAS = (102, 89, 0)  # stock path gradient alphas, same stops
THEME_LABELS = ("Normal", "Frog", "Blue", "Holiday")


def clamp_theme_index(value) -> int:
  return value if value in range(len(THEME_LABELS)) else 0


def theme_stops(index):
  """[(stop, (r, g, b, a)), ...] or None for the normal path."""
  colors = THEME_COLORS.get(clamp_theme_index(index))
  if colors is None:
    return None
  return [(stop, (*rgb, alpha)) for stop, rgb, alpha in zip(THEME_STOPS, colors, STOCK_ALPHAS, strict=True)]
