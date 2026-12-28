"""Which side or lane the route needs at a freeway exit or where a freeway splits, and when to say so. Words only: nothing here steers.

Routes from OpenStreetMap and Mapbox name the lanes of a junction only where somebody drew them on the map. The side nearly always
comes with the route. What isn't known stays empty, so that the screen doesn't guess.

`LaneAdvisor.update` gives what `navInstruction.laneCall` holds. A stage counts up once for each place: `early` leaves time for every
lane there is to cross, `now` is the last time that a calm change still fits. After that it says nothing more, because a driver who
still has to cross then should miss the exit. navd finds a new way.
"""
import time
from dataclasses import dataclass, field

import numpy as np

from openpilot.selfdrive.navigation.route import cumulative_distance, local_meters

LEFT, RIGHT = 'left', 'right'
EXIT, SPLIT, RAMP, PASSED = 'exit', 'split', 'ramp', 'passed'
NONE, SHOWN, EARLY, NOW = 'none', 'shown', 'early', 'now'

SURE_ANGLE = 3  # degrees between two branches, less says nothing about their sides
MAX_LANES = 16

# Room for one lane change: the look around, the signal and its delay, the change, and finding a gap in traffic
EARLY_SECONDS, EARLY_SECONDS_PER_LANE, EARLY_METERS = 30, 20, (1600, 3600)
NOW_SECONDS, NOW_SECONDS_PER_LANE, NOW_METERS = 10, 12, (500, 1600)
UNKNOWN_CROSS = 3  # lanes to cross where the map doesn't name them
TOO_LATE_SECONDS, TOO_LATE_METERS = 8, 150
THEN_METERS = 600  # another choice this soon after belongs to the same call
PASSED_METERS = 800  # lanes that leave the route are shown from here on
SAME_PLACE = 60  # meters
CHOICES = ('off ramp', 'fork')
NO_CHOICE = ('new name', 'merge', 'continue', 'notification')  # maneuvers that the driver only follows

DIRECTIONS = {'left': 'left', 'sharp left': 'left', 'slight left': 'slightLeft', 'right': 'right', 'sharp right': 'right', 'slight right': 'slightRight',
              'straight': 'straight'}


@dataclass(frozen=True)
class Lane:
  directions: tuple[str, ...]
  good: bool  # it goes where the route goes
  used: str = 'none'


@dataclass(frozen=True)
class Choice:
  """A place where the lane decides where the car goes."""
  kind: str
  side: str  # '' when the route doesn't say
  lanes: tuple[Lane, ...]  # from the left, empty where the map doesn't name them
  place: tuple[float, float]  # longitude, latitude

  @property
  def good(self) -> list[int]:
    return [i for i, lane in enumerate(self.lanes) if lane.good]

  @property
  def outer(self) -> bool:
    """The outermost lane on its side goes there, as far as anybody knows."""
    return self.side != '' and (not self.lanes or self.lanes[0 if self.side == LEFT else -1].good)

  @property
  def cross(self) -> int:
    """Lanes to cross at most, 0 when the map doesn't know."""
    if not self.lanes or not self.side:
      return 0
    return len(self.lanes) - 1 - self.good[-1] if self.side == LEFT else self.good[0]


@dataclass
class Leg:
  """One step of the route: the choice at its end, and the junctions on the way there."""
  choice: Choice | None
  ends_in_choice: bool  # False where the driver only follows the road into the next step
  passed: list[tuple[float, str, Choice | None]] = field(default_factory=list)  # meters along the step, the side of the other branch, its lanes


def _side_of(angle: float) -> str:
  return RIGHT if angle > 0 else LEFT


def _turned(a: float, b: float) -> float:
  """Degrees from b to a, clockwise."""
  return (a - b + 180) % 360 - 180


def _branches(junction: dict) -> tuple[float | None, list[float]]:
  """The bearing that the route takes, and those of the other ways the car could take."""
  bearings, entry, out = junction.get('bearings') or [], junction.get('entry') or [], junction.get('out')
  if not isinstance(out, int) or not 0 <= out < len(bearings) or len(entry) != len(bearings):
    return None, []
  return bearings[out], [b for i, b in enumerate(bearings) if entry[i] and i != out]


def _lanes(junction: dict) -> tuple[Lane, ...]:
  """The lanes of a junction, or nothing if they don't tell one from another."""
  listed, lanes = junction.get('lanes') or [], []
  key = 'active' if any(lane.get('active') for lane in listed) else 'valid'  # active: also right for what comes just after
  for lane in listed:
    names = tuple(DIRECTIONS[i] for i in lane.get('indications') or [] if i in DIRECTIONS)
    good = bool(lane.get(key))
    lanes.append(Lane(names, good, DIRECTIONS.get(lane.get('valid_indication') or '', names[0] if len(names) == 1 else 'none') if good else 'none'))
  return tuple(lanes) if len(lanes) <= MAX_LANES and any(lane.good for lane in lanes) else ()


def _lane_side(lanes: tuple[Lane, ...]) -> str:
  """The one edge of the road that the good lanes touch."""
  if not lanes or lanes[0].good == lanes[-1].good:
    return ''
  return LEFT if lanes[0].good else RIGHT


def _maneuver(step: dict, after: dict) -> tuple[str, str]:
  """Type and modifier of what happens at the end of `step`. A route from a phone may have them in the banner only."""
  banners = step.get('bannerInstructions') or [{}]
  told = after.get('maneuver') or banners[-1].get('primary') or {}
  return told.get('type') or '', told.get('modifier') or ''


def choice_at(step: dict, after: dict, place) -> Choice | None:
  """What the driver has to choose between `step` and the step `after` it."""
  kind_of_turn, modifier = _maneuver(step, after)
  if kind_of_turn not in CHOICES:
    return None
  junctions = step.get('intersections') or []
  on_freeway = bool(junctions) and 'motorway' in (junctions[-1].get('classes') or [])
  kind = EXIT if kind_of_turn == 'off ramp' else SPLIT if on_freeway else RAMP

  words = LEFT if LEFT in modifier else RIGHT if RIGHT in modifier else ''
  angle = ''
  junction = (after.get('intersections') or [{}])[0]
  ours, others = _branches(junction)
  if ours is not None:
    if not others:  # the freeway only becomes a ramp here
      return None
    angles = [_turned(ours, other) for other in others]
    if all(a >= SURE_ANGLE for a in angles) or all(a <= -SURE_ANGLE for a in angles):
      angle = _side_of(angles[0])
    elif max(angles) >= SURE_ANGLE and min(angles) <= -SURE_ANGLE:
      words = ''  # between two others

  lanes = _lanes(junction)
  if lanes and all(lane.good for lane in lanes):
    return None  # every lane goes there
  # The route's words, the angle of the roads and the arrows of the lanes: where they differ, two against one, else nobody knows
  told = [s for s in (words, angle, _lane_side(lanes)) if s]
  lefts, rights = told.count(LEFT), told.count(RIGHT)
  side = LEFT if lefts > rights else RIGHT if rights > lefts else ''
  if _lane_side(lanes) not in ('', side):
    lanes = ()
  return Choice(kind, side, lanes, tuple(place))


def read_leg(step: dict, after: dict | None, path: np.ndarray) -> Leg:
  passed: list[tuple[float, str, Choice | None]] = []
  distances = cumulative_distance(path)
  for junction in (step.get('intersections') or [])[1:]:
    ours, others = _branches(junction)
    if ours is None or not others or not junction.get('location'):
      continue
    lanes = _lanes(junction)
    stay = _lane_side(lanes)
    side = (LEFT if stay == RIGHT else RIGHT) if stay else _side_of(-_turned(ours, others[0]))
    lost = Choice(PASSED, LEFT if side == RIGHT else RIGHT, lanes, tuple(junction['location'])) if lanes and not all(lane.good for lane in lanes) else None
    nearest = int(np.abs(path - junction['location']).sum(axis=1).argmin())  # junctions are points of the path
    passed.append((float(distances[nearest]), side, lost))
  if after is None:
    return Leg(None, True, passed)
  choice = choice_at(step, after, path[-1])
  follows = choice is None and _maneuver(step, after)[0] in NO_CHOICE + CHOICES
  return Leg(choice, not follows, passed)


@dataclass(frozen=True)
class LaneCall:
  stage: str
  choice: Choice
  distance: float
  earlier_exits: int  # on the same side, before this one
  number: int  # goes up with each stage that is to be heard
  then_side: str = ''


class LaneAdvisor:
  def __init__(self):
    self.legs: list[Leg] = []
    self.lengths: list[float] = []
    self.said: list[tuple[tuple[float, float], str]] = []  # survives a new route to the same exit
    self.number = int(time.monotonic())  # so that it also goes up when navd starts again

  def set_route(self, steps: list[dict], paths: list[np.ndarray]) -> None:
    self.legs = [read_leg(step, steps[i + 1] if i + 1 < len(steps) else None, paths[i]) if len(paths[i]) > 1 else Leg(None, True)
                 for i, step in enumerate(steps)]
    self.lengths = [step['distance'] for step in steps]

  def clear(self) -> None:
    self.legs, self.lengths, self.said = [], [], []

  def _next_choice(self, idx: int, left: float) -> tuple[int, float] | None:
    """(step, meters) of the next choice, across steps in which the driver only follows the road."""
    distance = left
    for i in range(idx, len(self.legs)):
      if i > idx:
        distance += self.lengths[i]
      if self.legs[i].choice is not None:
        return i, distance
      if self.legs[i].ends_in_choice:
        return None
    return None

  def _passed(self, idx: int, along: float, until: int) -> list[tuple[float, str, Choice | None]]:
    """Junctions still ahead on the steps up to `until`, in meters from the car."""
    ahead, before = [], -along
    for i in range(idx, min(until, len(self.legs) - 1) + 1):
      ahead += [(before + at, side, lost) for at, side, lost in self.legs[i].passed if before + at > 0]
      before += self.lengths[i]
    return ahead

  def _stage_before(self, place) -> str:
    return next((stage for at, stage in self.said if np.linalg.norm(local_meters(at, place)) < SAME_PLACE), NONE)

  def _say(self, place, stage: str) -> None:
    self.said = [(at, s) for at, s in self.said if np.linalg.norm(local_meters(at, place)) >= SAME_PLACE][-20:] + [(place, stage)]
    self.number += 1

  def update(self, idx: int | None, along: float, speed: float) -> LaneCall | None:
    """What to show or say `along` meters into step `idx`. None when nothing needs a lane soon."""
    if idx is None or idx >= len(self.legs):
      return None
    left = self.lengths[idx] - along
    found = self._next_choice(idx, left)
    if found is None:
      return self._leaving_lane(self._passed(idx, along, idx))
    at, distance = found
    choice = self.legs[at].choice
    assert choice is not None
    between = self._passed(idx, along, at)
    cross = choice.cross or UNKNOWN_CROSS
    early = float(np.clip(speed * (EARLY_SECONDS + EARLY_SECONDS_PER_LANE * cross), *EARLY_METERS))
    now = float(np.clip(speed * (NOW_SECONDS + NOW_SECONDS_PER_LANE * cross), *NOW_METERS))
    if distance > (now if choice.kind == RAMP else early) or distance < 0:
      return self._leaving_lane(between)

    same_side = [(d, lost) for d, side, lost in between if side == choice.side]
    stage = SHOWN
    if choice.kind != RAMP and distance > max(TOO_LATE_METERS, TOO_LATE_SECONDS * speed):
      stage = NOW if distance <= now else EARLY
      # an outer lane that leaves before this exit is no lane to wait in
      if any(lost is not None and not lost.lanes[0 if choice.side == LEFT else -1].good for _, lost in same_side):
        stage = SHOWN
    order = (NONE, SHOWN, EARLY, NOW)
    if order.index(stage) > max(order.index(self._stage_before(choice.place)), 1):
      self._say(choice.place, stage)

    then = self._next_choice(at + 1, self.lengths[at + 1]) if at + 1 < len(self.legs) else None
    after = self.legs[then[0]].choice if then is not None and then[1] < THEN_METERS else None
    return LaneCall(stage, choice, distance, len(same_side), self.number, after.side if after is not None else '')

  def _leaving_lane(self, junctions) -> LaneCall | None:
    """Lanes that leave the freeway while the route stays on it: for the screen only."""
    lost = next(((d, c) for d, _, c in junctions if c is not None and d < PASSED_METERS), None)
    return LaneCall(SHOWN, lost[1], lost[0], 0, self.number) if lost is not None else None
