"""The words for `navInstruction.laneCall`, for the alerts and both screens."""
from openpilot.common.constants import CV


def say_distance(meters: float, metric: bool) -> str:
  """Rounded the way road signs do it, never to more than there is left by much."""
  if metric:
    return f'{meters / 1000:.1f} km' if meters >= 950 else f'{max(100, round(meters / 100) * 100)} m'
  miles = meters * CV.METER_TO_MILE
  return f'{miles:.1f} mi' if miles >= 0.15 else f'{max(100, round(meters * CV.METER_TO_FOOT / 100) * 100)} ft'


def side(call) -> str:
  return {'left': 'left', 'right': 'right'}.get(str(call.side), '')


def title(call) -> str:
  """What comes: "Exit right", "Keep left"."""
  way, kind = side(call), str(call.kind)
  if kind == 'passed':
    return f'{"Right" if way == "left" else "Left"} lane exits' if way else 'A lane exits here'
  if kind == 'exit':
    return f'Exit {way}' if way else 'Your exit'
  return f'Keep {way}' if way else 'The road splits'


def which_lane(call, lanes) -> str:
  """The lane to be in, only as far as the map knows it."""
  if str(call.kind) == 'passed':
    return f'Stay {side(call)}' if side(call) else "The map doesn't say which lane"
  way, good = side(call), [i + 1 for i, lane in enumerate(lanes) if lane.active]
  if way and call.outerLane:
    return f'{way.capitalize()} lane' if good else f'Keep {way}, lane not on the map'
  if good:
    numbers = f' {good[0]}' if len(good) == 1 else f's {good[0]} to {good[-1]}' if good[-1] - good[0] == len(good) - 1 else 's ' + ' and '.join(map(str, good))
    return f'Lane{numbers} of {len(lanes)} from the left'
  return "The map doesn't say which lane"


def not_next(call) -> str:
  """An earlier exit on the same side is the wrong one."""
  return '' if not call.earlierExits else 'Not the next exit' if call.earlierExits == 1 else f'After {call.earlierExits} other exits'


def then(call) -> str:
  way = {'left': 'left', 'right': 'right'}.get(str(call.thenSide), '')
  return f'Then keep {way}' if way else ''


def alert_lines(call, lanes, metric: bool, steering: bool, by_itself: bool, at_edge: bool, small: bool = False) -> tuple[str, str]:
  """Two lines for the driver, shorter ones for the comma 4. `steering`: openpilot steers, `by_itself`: the turn signal alone
  starts a lane change, `at_edge`: the camera sees no lane on that side."""
  way = side(call)
  moves = steering and way != '' and call.outerLane and not at_edge  # else the lane may be on either side of the car
  if small:
    lane = f'{way} lane' if way and call.outerLane and len(lanes) else '' if way and call.outerLane else which_lane(call, lanes)
    if call.earlierExits:
      lane = not_next(call).lower()
    act = 'signal when clear' if by_itself else 'signal and nudge when clear'
    return f'{title(call)}, {say_distance(call.distance, metric)}', ', '.join(part for part in (lane, act if moves else '') if part)

  lane = which_lane(call, lanes)
  many = call.lanesToCross > 1 and call.outerLane and not call.earlierExits and not at_edge
  if call.earlierExits:
    lane = f'{f"{way.capitalize()} lane" if way and call.outerLane else lane}, {not_next(call).lower()}'
  elif many:
    lane = f'Up to {call.lanesToCross} lanes {way}'
  act = ('Signal' if by_itself else 'Signal and nudge') + (' for each' if many else '') + ' when clear'
  return f'{title(call).title()} In {say_distance(call.distance, metric)}', f'{lane}. {act}' if moves else lane
