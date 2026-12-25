"""Screen brightness cap for night driving (experimental).

Index 0 is stock automatic brightness (default): the cap changes nothing,
exactly. Index 1 caps brightness at 60, index 2 at 40 (the backlight
floor is 30, so text stays readable). The cap never applies while any
alert is active: brake, driver-monitoring, takeover and every other
warning always get full stock brightness. When in doubt, no cap.
"""

SCREEN_DIM_CAPS = (None, 60, 40)
SCREEN_DIM_DEFAULT_INDEX = 0
SCREEN_DIM_LABELS = ("Stock", "Dimmer", "Dimmest")


def clamp_screen_dim_index(value):
  try:
    index = int(value)
  except (TypeError, ValueError):
    return SCREEN_DIM_DEFAULT_INDEX
  return max(0, min(len(SCREEN_DIM_CAPS) - 1, index))


def cap_brightness(brightness, index, alert_active):
  """Brightness after the cap. Stock index or any alert: unchanged."""
  cap = SCREEN_DIM_CAPS[clamp_screen_dim_index(index)]
  if cap is None or alert_active:
    return brightness
  return min(brightness, cap)
