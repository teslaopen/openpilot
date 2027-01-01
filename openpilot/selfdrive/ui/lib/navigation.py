"""What the comma 4's and the 3X's directions have in common."""
import itertools

import raylib_nb as rl

from openpilot.common.constants import CV
from openpilot.selfdrive.navigation import lane_words
from openpilot.selfdrive.ui.ui_state import ui_state


def routing() -> bool:
  return ui_state.sm.valid['navInstruction'] and ui_state.sm.alive['navInstruction']


def off_route() -> bool:
  """navd is looking for a new route after a missed turn."""
  return not routing() and ui_state.sm.alive['navInstruction'] and ui_state.sm['navInstruction'].maneuverType == 'off route'


def format_distance(meters: float) -> str:
  """m / ft under 1000 m / 300 m, km / mi beyond."""
  if ui_state.is_metric:
    return f'{round(meters / 10) * 10} m' if meters < 1000 else f'{meters / 1000:.1f} km'
  return f'{round(meters * CV.METER_TO_FOOT / 50) * 50} ft' if meters < 300 else f'{meters * CV.METER_TO_MILE:.1f} mi'


def format_remaining(instruction) -> str:
  seconds = max(0, instruction.timeRemaining)
  return f'{max(1, round(seconds / 60))} min / {format_distance(max(0, instruction.distanceRemaining))}'


def lane_call():
  """The exit or split that needs a lane soon, or None."""
  call = ui_state.sm['navInstruction'].laneCall
  return call if routing() and call.stage != 'none' else None


def lane_note(call) -> str:
  """What matters more than the time left just now."""
  return lane_words.not_next(call) or lane_words.then(call)


LANE_ARROWS = {'slightLeft': 'left', 'slightRight': 'right'}


def draw_lanes(rect: rl.Rectangle, lanes, good: rl.Color, other: rl.Color, line: rl.Color):
  """One arrow for each lane from the left, the lanes for the route in the color `good`, centered."""
  width = min(rect.height * 0.95, rect.width / len(lanes))
  scale = min(rect.height / 40, width / 34)
  x, cy = rect.x + (rect.width - width * len(lanes)) / 2, rect.y + rect.height / 2
  for i, lane in enumerate(lanes):
    directions = [str(d) for d in lane.directions]
    way = str(lane.activeDirection) if lane.active else 'none'
    if way == 'none':
      way = 'straight' if 'straight' in directions or not directions else directions[0]
    draw_maneuver_arrow(x + width * (i + 0.5), cy, LANE_ARROWS.get(way, way), scale, good if lane.active else other)
    if i:
      rl.draw_line_ex(rl.Vector2(x + width * i, rect.y + rect.height * 0.12), rl.Vector2(x + width * i, rect.y + rect.height * 0.88), 2, line)


def draw_maneuver_arrow(cx: float, cy: float, direction: str, scale: float, color: rl.Color):
  """The arrow for a maneuver's modifier around (cx, cy), 30 units high, with round joins for the thick stroke."""
  flip = -1 if 'left' in direction else 1
  if direction in ('straight', ''):
    shape = [(0, 14), (0, -12), (-6, -5), (0, -12), (6, -5)]
  elif direction == 'uturn':
    shape = [(8, 14), (8, -8), (3, -13), (-3, -13), (-8, -8), (-8, 9), (-14, 2), (-8, 9), (-2, 2)]
  else:
    shape = [(-flip*9, 14), (-flip*9, -4), (-flip*2, -9), (flip*9, -9), (flip*3, -15), (flip*9, -9), (flip*3, -3)]
  points = [rl.Vector2(cx + scale*px, cy + scale*py) for px, py in shape]
  for a, b in itertools.pairwise(points):
    rl.draw_line_ex(a, b, 5 * scale, color)
  for point in points:
    rl.draw_circle_v(point, 2.5 * scale, color)
