"""Driving-path color themes (experimental, display only).

Theme 0 is stock (default): no theme gradient, the path is drawn exactly
as before. Other themes recolor only the driving path, with the stock
alpha envelope (never more opaque than stock). Lane lines, road edges,
the lead car and every warning keep their normal colors. Rainbow path,
if on, wins over a theme.

Known trade-off, stated on the settings card: the stock path turns from
green to red as the car slows; a fixed theme color hides that cue.
"""

# (red, green, blue) per stop; alpha comes from the stock envelope below.
THEME_COLORS = {
  1: ((64, 224, 96), (140, 255, 120), (140, 255, 120)),      # frog green
  2: ((64, 144, 255), (120, 200, 255), (120, 200, 255)),     # blue
  3: ((255, 80, 80), (64, 224, 96), (255, 80, 80)),          # holiday
}
THEME_STOPS = (0.0, 0.5, 1.0)
STOCK_ALPHAS = (102, 89, 0)  # stock path gradient alphas, same stops
THEME_LABELS = ("Stock", "Frog", "Blue", "Holiday")


def clamp_theme_index(value):
  try:
    index = int(value)
  except (TypeError, ValueError):
    return 0
  return max(0, min(len(THEME_LABELS) - 1, index))


def theme_stops(index):
  """[(stop, (r, g, b, a)), ...] or None for stock (draw as before)."""
  colors = THEME_COLORS.get(clamp_theme_index(index))
  if colors is None:
    return None
  return [(stop, (*rgb, alpha)) for stop, rgb, alpha in zip(THEME_STOPS, colors, STOCK_ALPHAS)]
