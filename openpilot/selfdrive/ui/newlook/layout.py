"""Geometry for the 3X driving view, direction A. Pure numbers, no drawing.

Design space is the full 2160x1080 screen; rects are (x, y, w, h) and the
renderer offsets them into the content rect. Rules encoded here, from
Claude's Step 2 fixes:

- Speed sits above the horizon with no box behind it, so the digits never
  cover the car ahead at any distance (dark edge on the digits instead).
- STEERING / FOLLOWING pills sit beside the speed and cost no height.
- MAX left with "your limit" on its own line; LIMIT right, lane-position
  control also visible on the right, room for TUNE under LIMIT.
- The regen banner is a bottom band only; the road and lead stay visible
  above it, and speed/MAX/LIMIT/pills stay visible over it.
"""
from dataclasses import dataclass

SCREEN_W, SCREEN_H = 2160, 1080
HORIZON_Y = 360  # far lead car sits at about here; speed must end above it

Rect = tuple[float, float, float, float]


@dataclass(frozen=True)
class DrivingLayout:
  max_card: Rect = (48, 40, 300, 280)          # MAX, number, "your limit", car set
  steering_pill: Rect = (396, 96, 360, 88)     # beside speed, no extra height
  speed: Rect = (780, 24, 600, 300)            # digits + unit, no box, above horizon
  following_pill: Rect = (1404, 96, 360, 88)
  limit_card: Rect = (1800, 40, 312, 252)      # LIMIT sign-button, right
  tune_button: Rect = (1800, 316, 312, 108)    # TUNE under LIMIT
  lane_position: Rect = (1704, 448, 440, 120)  # stock control, right side, visible
  lead_chip: Rect = (48, 940, 560, 92)         # car-ahead chip, bottom left
  path_unknown: Rect = (930, 340, 300, 56)
  banner: Rect = (40, 680, 2080, 360)          # regen banner, bottom band only
  tune_panel: Rect = (48, 344, 580, 564)       # stock live-tune panel, under MAX


LAYOUT = DrivingLayout()


def overlaps(a: Rect, b: Rect) -> bool:
  return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def lead_rect(d_rel_m: float) -> Rect:
  """Rough screen rect of the car ahead, for geometry tests only.

  Far away it is small and sits on the horizon; close up it is wide and
  fills the lower centre. Deliberately generous (wider/taller than a real
  Model S image) so passing the no-overlap test means margin in practice.
  """
  d = max(d_rel_m, 3.0)
  w = min(1240.0, 9000.0 / d)
  h = min(620.0, 5200.0 / d)
  bottom = min(SCREEN_H, HORIZON_Y + 26000.0 / d)
  return (SCREEN_W / 2 - w / 2, bottom - h, w, h)
