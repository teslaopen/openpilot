"""Rainbow driving path (experimental, display only).

Pure color math for the path overlay when NAPRainbowPath is on. Off by
default; when off the renderer never calls this and the stock gradient
is byte-for-byte what it was. The alpha (opacity) envelope matches the
stock path so the rainbow is never more opaque than the path it
replaces, and it touches nothing else on screen: lane lines, road
edges, lead car, alerts and warnings keep their stock colors.
"""

# Hue in degrees at the bottom (stop 0, nearest the car) sweeping one
# full turn to the top (stop 1, farthest). Fixed, not animated: a moving
# rainbow is a distraction the driver did not ask for.
RAINBOW_TURNS = 1.0
RAINBOW_SATURATION = 0.85
RAINBOW_LIGHTNESS = 0.62


def rainbow_hue_degrees(stop: float) -> float:
  """Hue for a gradient stop in [0, 1]; clamped, wraps at 360."""
  stop = min(1.0, max(0.0, float(stop)))
  return (stop * 360.0 * RAINBOW_TURNS) % 360.0


def rainbow_alpha(stop: float) -> float:
  """Same fade as the stock path gradient: 0.4 near, 0 far."""
  stop = min(1.0, max(0.0, float(stop)))
  if stop <= 0.375:
    return 0.4
  if stop >= 0.75:
    return 0.0
  return 0.4 * (0.75 - stop) / 0.375


def rainbow_stops(count: int = 13) -> list:
  """Evenly spaced (stop, hue_degrees, saturation, lightness, alpha)."""
  if count < 2:
    count = 2
  return [(i / (count - 1), rainbow_hue_degrees(i / (count - 1)),
           RAINBOW_SATURATION, RAINBOW_LIGHTNESS, rainbow_alpha(i / (count - 1)))
          for i in range(count)]
