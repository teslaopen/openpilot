"""Colours for the new look. Pure RGBA tuples; the renderer converts.

Every information pair is >= 4.5:1 (checked in the tests), including white
banner text over the see-through red composited on a bright road and on a
dark road. Day and night share the palette; day uses higher backing
opacity so sun does not wash the cards out. State is never colour alone:
pills carry ON/OFF/UNKNOWN words.
"""

RGBA = tuple[int, int, int, int]

WHITE: RGBA = (255, 255, 255, 255)
SUB: RGBA = (178, 192, 202, 255)        # subtitles, >= 7:1 on card
PANEL_DAY: RGBA = (18, 24, 30, 218)  # see-through rails, still readable in sun
PANEL_NIGHT: RGBA = (18, 24, 30, 238)
CARD_LINE: RGBA = (70, 86, 100, 255)
GREEN: RGBA = (64, 224, 150, 255)
GREEN_BG: RGBA = (16, 60, 42, 235)
AMBER: RGBA = (255, 176, 64, 255)
AMBER_BG: RGBA = (52, 36, 14, 235)
GREY_BG: RGBA = (38, 46, 54, 235)
BLUE: RGBA = (110, 190, 255, 255)
DIGIT_EDGE: RGBA = (5, 8, 10, 255)      # dark edge behind speed digits, no box
BANNER: RGBA = (122, 12, 22, 224)       # alpha 0.88: see-through, text stays >= 4.5:1
BANNER_EDGE: RGBA = (255, 84, 84, 255)  # solid top edge
PRESSED: RGBA = (255, 255, 255, 60)
BUTTON: RGBA = (44, 56, 68, 255)       # stepper / segment keys
RED: RGBA = (255, 84, 84, 255)         # driver monitoring OFF only
RED_BG: RGBA = (90, 24, 24, 255)
SWITCH_OFF: RGBA = (56, 66, 76, 255)   # ordinary off (a safe state, not red)

BRIGHT_ROAD: RGBA = (255, 255, 255, 255)  # worst case behind see-through fills
DARK_ROAD: RGBA = (10, 12, 14, 255)


def composite(fg: RGBA, bg: RGBA) -> tuple[float, float, float]:
  a = fg[3] / 255.0
  return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3))


def _luminance(rgb: tuple[float, float, float]) -> float:
  def lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
  r, g, b = (lin(c) for c in rgb)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: RGBA, bg: RGBA) -> float:
  """WCAG contrast ratio of fg text over bg (bg composited first if needed)."""
  l_fg = _luminance(composite(fg, bg) if fg[3] < 255 else fg[:3])
  l_bg = _luminance(bg[:3])
  hi, lo = max(l_fg, l_bg), min(l_fg, l_bg)
  return (hi + 0.05) / (lo + 0.05)


def contrast_over(fg: RGBA, fill: RGBA, behind: RGBA) -> float:
  """Contrast of fg text over a see-through fill over what is behind it."""
  bg = composite(fill, behind)
  l_fg, l_bg = _luminance(fg[:3]), _luminance(bg)
  hi, lo = max(l_fg, l_bg), min(l_fg, l_bg)
  return (hi + 0.05) / (lo + 0.05)
