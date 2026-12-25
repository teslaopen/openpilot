"""The small pictures beside the groups of the settings, drawn from lines and circles."""
import math
from itertools import pairwise

import raylib_nb as rl

V = rl.Vector2


def _line(points: list[tuple[float, float]], width: float, color: rl.Color):
  for a, b in pairwise(points):
    rl.draw_line_ex(V(*a), V(*b), width, color)
  for p in points:  # round corners and ends
    rl.draw_circle_v(V(*p), width / 2, color)


def _star(x, y, r, w, c):
  radii = [r if i % 2 == 0 else r * 0.45 for i in range(11)]
  points = [(x + d * math.sin(i * math.pi / 5), y - d * math.cos(i * math.pi / 5)) for i, d in enumerate(radii)]
  _line(points, w * 0.8, c)


def _speed(x, y, r, w, c):
  rl.draw_ring(V(x, y + r * 0.2), r - w, r, 150, 390, 32, c)
  _line([(x, y + r * 0.2), (x + r * 0.45, y - r * 0.35)], w, c)
  rl.draw_circle_v(V(x, y + r * 0.2), w, c)


def _steering(x, y, r, w, c):
  rl.draw_ring(V(x, y), r - w, r, 0, 360, 40, c)
  rl.draw_circle_v(V(x, y), r * 0.26, c)
  _line([(x - r + w, y), (x + r - w, y)], w, c)
  _line([(x, y), (x, y + r - w)], w, c)


def _warning(x, y, r, w, c):
  _line([(x, y - r * 0.9), (x + r, y + r * 0.8), (x - r, y + r * 0.8), (x, y - r * 0.9)], w, c)
  _line([(x, y - r * 0.25), (x, y + r * 0.2)], w, c)
  rl.draw_circle_v(V(x, y + r * 0.5), w * 0.65, c)


def _screen(x, y, r, w, c):
  _line([(x - r, y - r * 0.7), (x + r, y - r * 0.7), (x + r, y + r * 0.45), (x - r, y + r * 0.45), (x - r, y - r * 0.7)], w, c)
  _line([(x - r * 0.45, y + r * 0.9), (x + r * 0.45, y + r * 0.9)], w, c)


def _car(x, y, r, w, c):
  _line([(x - r, y + r * 0.4), (x - r, y), (x - r * 0.65, y - r * 0.1), (x - r * 0.35, y - r * 0.6), (x + r * 0.4, y - r * 0.6),
         (x + r * 0.7, y - r * 0.1), (x + r, y), (x + r, y + r * 0.4), (x - r, y + r * 0.4)], w, c)
  for side in (-0.5, 0.5):
    rl.draw_circle_v(V(x + r * side, y + r * 0.45), r * 0.26, c)


def _wifi(x, y, r, w, c):
  for size in (1.35, 0.85):
    rl.draw_ring(V(x, y + r * 0.7), r * size - w, r * size, 222, 318, 24, c)
  rl.draw_circle_v(V(x, y + r * 0.55), w * 0.95, c)


def _code(x, y, r, w, c):
  _line([(x - r * 0.45, y - r * 0.6), (x - r, y), (x - r * 0.45, y + r * 0.6)], w, c)
  _line([(x + r * 0.45, y - r * 0.6), (x + r, y), (x + r * 0.45, y + r * 0.6)], w, c)
  _line([(x + r * 0.18, y - r * 0.75), (x - r * 0.18, y + r * 0.75)], w, c)


def _find(x, y, r, w, c):
  rl.draw_ring(V(x - r * 0.2, y - r * 0.2), r * 0.72 - w, r * 0.72, 0, 360, 32, c)
  _line([(x + r * 0.35, y + r * 0.35), (x + r * 0.9, y + r * 0.9)], w * 1.2, c)


def _close(x, y, r, w, c):
  _line([(x - r * 0.7, y - r * 0.7), (x + r * 0.7, y + r * 0.7)], w, c)
  _line([(x + r * 0.7, y - r * 0.7), (x - r * 0.7, y + r * 0.7)], w, c)


def _back(x, y, r, w, c):
  _line([(x + r * 0.35, y - r * 0.75), (x - r * 0.4, y), (x + r * 0.35, y + r * 0.75)], w, c)


ICONS = {"Most used": _star, "Speed": _speed, "Steering": _steering, "Warnings": _warning, "Screen": _screen, "Car and updates": _car,
         "Wi-Fi and device": _wifi, "Developer": _code, "find": _find, "close": _close, "back": _back}


def draw_icon(name: str, x: float, y: float, radius: float, color: rl.Color, width: float = 5.0) -> None:
  if name in ICONS:
    ICONS[name](x, y, radius, width, color)
