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


# --- Direction B: quick controls on edge rails (owner pick, 2026-12-24) ---
# Same top cluster as A (speed/MAX/LIMIT/pills largest, centre road clear).
# Two narrow see-through rails carry the most-used controls; every target is
# at least 160 px high, - and + have a 28 px gap, one tap is one step.
# Geometry matches pictures after-3x-driving-B-quick-*/-more-* exactly.

@dataclass(frozen=True)
class QuickLayout:
  max_card: Rect = (48, 40, 320, 252)
  steering_pill: Rect = (396, 96, 360, 88)
  speed: Rect = (780, 16, 600, 300)
  following_pill: Rect = (1404, 96, 360, 88)
  limit_card: Rect = (1792, 40, 320, 252)
  rail_left_x: float = 48
  rail_right_x: float = 1584
  rail_w: float = 528
  card_ys: tuple = (304, 544)
  card_h: float = 224
  button_y: float = 784
  button_h: float = 160
  lead_chip: Rect = (730, 952, 700, 96)
  banner: Rect = (40, 680, 2080, 360)       # over the rails, bottom band only
  tune_panel: Rect = (48, 304, 580, 640)    # stock live-tune panel, over left rail
  warning_card: Rect = (560, 360, 1040, 520)  # speed and alerts stay visible

  def card(self, side: str, row: int) -> Rect:
    x = self.rail_left_x if side == "left" else self.rail_right_x
    return (x, self.card_ys[row], self.rail_w, self.card_h)

  def button(self, side: str) -> Rect:
    x = self.rail_left_x if side == "left" else self.rail_right_x
    return (x, self.button_y, self.rail_w, self.button_h)


QUICK = QuickLayout()

# First set (always visible) and second set (behind MORE), by slot.
QUICK_FIRST = {("left", 0): "driver_monitoring", ("left", 1): "lane_position",
               ("right", 0): "following_distance", ("right", 1): "acceleration"}
QUICK_SECOND = {("left", 0): "limit_offset", ("left", 1): "steering_stays_on",
                ("right", 0): "lane_change_on_signal", ("right", 1): "screen_dimming"}


def stepper_rects(card: Rect) -> dict[str, Rect]:
  """-/value/+ inside a card: buttons 132x160, 28 px gaps, value between."""
  x, y, w, _ = card
  by = y + 56
  return {"minus": (x + 16, by, 132, 160),
          "value": (x + 176, by, w - 352, 160),
          "plus": (x + w - 148, by, 132, 160)}


def segment_rects(card: Rect, count: int = 3) -> list[Rect]:
  """Equal choice segments 152x160 with 20 px gaps inside a card."""
  x, y, _, _ = card
  return [(x + 16 + i * 172, y + 56, 152, 160) for i in range(count)]


def warning_button_rects(card: Rect = QUICK.warning_card) -> dict[str, Rect]:
  """Accept / decline, each 160 high, decline on the left (safe side first)."""
  x, y, w, h = card
  bw = (w - 48 - 28) / 2
  return {"decline": (x + 24, y + h - 184, bw, 160),
          "accept": (x + 24 + bw + 28, y + h - 184, bw, 160)}


def quick_targets(more: bool) -> dict[str, Rect]:
  """Every tappable rect of the B driving view, for geometry tests."""
  targets: dict[str, Rect] = {"limit": QUICK.limit_card}
  slots = QUICK_SECOND if more else QUICK_FIRST
  for (side, row), name in slots.items():
    card = QUICK.card(side, row)
    if name in ("lane_position", "following_distance", "limit_offset"):
      for part, rect in stepper_rects(card).items():
        targets[f"{name}_{part}"] = rect
    elif name in ("acceleration", "screen_dimming"):
      for i, rect in enumerate(segment_rects(card)):
        targets[f"{name}_{i}"] = rect
    else:  # whole-card toggles
      targets[name] = card
  targets["back" if more else "more"] = QUICK.button("left")
  targets["save_last_minute" if more else "tune"] = QUICK.button("right")
  return targets
