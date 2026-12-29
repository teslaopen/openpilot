"""What comes on the road ahead: lower limits and curves, and the speed to have by now to be right when the car gets there.

The map doesn't say where the driver is going. The way ahead is followed as long as it is plain: the same road, or the only
one that goes on nearly straight. Where it isn't, this knows nothing beyond that point. A wrong guess costs a gentle slowdown
for a road that the driver doesn't take, never more speed: all of this can only lower what cruise goes by."""
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np

from openpilot.selfdrive.speedlimit.osm_pbf import AGAINST, ALONG, LIGHT, MOTORWAY, STOP
from openpilot.selfdrive.speedlimit.road_map import METERS_PER_UNIT, RoadMap

LOOK_AHEAD = 1600.0      # m, from 85 to 25 mph at SLOW_DOWN takes 1500
MAX_PIECES = 600
STRAIGHT = 35.0          # degrees, a road with another name goes on when it turns less than this, and all others this much more
CORNER = 45.0            # degrees
NO_WAY_ON = 130.0        # degrees, turning back
MIN_ZONE = 40.0          # m, a lower limit for a shorter piece than this is a slip in the map
SLOW_DOWN = 0.4          # m/s^2, the planner asks for 0.5 at most (longitudinal_planner.A_CRUISE_MIN), so it can keep up
EARLY_S = 3.5            # s at the new speed: the car follows about 2 mph behind the target, and GPS and this are up to a second late
KEEP_S = 30.0            # s, no road or no GPS: what was ahead still counts, by how far the car drove

DRAWN_OFF = 1.2          # m, roads are drawn by hand: points that are off by less say nothing about curves
IN_LANE = 2.5            # m, a car rounds a drawn corner by this much
MIN_ARC = 12.0           # m
MIN_TURN = 20.0          # degrees in all. Less is a jog where lanes begin or a road splits, or can be cut
SAME_CURVE = 80.0        # m without a turn: a new curve
LOOK_BACK = 300.0        # m, a curve is judged as a whole, also from the middle of it
LET_GO_S = 1.5           # s before a bend ends: cruise only starts to pull 2 to 3 s after it may
AT_SPEED = 0.7           # m/s, and only for a car that has slowed down for it
TIGHTEST = 3.6           # m/s^2 to the side at most with the driver's extra speed for curves: Gentle +10%, Standard +20%.
                         # openpilot's steering ends at 3.0 on a flat road (drive_helpers.MAX_LATERAL_ACCEL_NO_ROLL)
                         # and holds more on a banked one, which the map doesn't know
MOST_FASTER = 30         # percent
SLOWEST = 8.05           # m/s, 18 mph: the car's cruise goes no lower
JOG = 9.0                # m to the side
CURVE_G = (3.0, 2.5, 2.0)  # m/s^2 to the side, for "Curve slowdown" gentle, standard, firm. Yellow signs with a speed go by about 2.5
BANKED = 0.5             # more on a freeway, which leans into its curves

SLOW_DOWN_STOP = 0.55    # m/s^2, for a stop sign: the planner asks for 0.7 at most (MAP_STOP_ACCEL_MIN)
SIGN_PAST = 12.0         # m, a stop sign counts until the car is this far behind it: GPS can be off, and it shouldn't pull into the crossing
NOT_THIS_ONE_S = 1.0     # s on the accelerator, faster than this would go for a stop sign: the driver says it isn't one

SignAt = Callable[[tuple[int, int]], int]
MapsAt = Callable[[float, float], Iterable[tuple[int | str, RoadMap]] | None]


@dataclass(frozen=True)
class Piece:
  """One straight piece of road, in the direction it is driven."""
  map: int | str
  road_map: RoadMap
  index: int
  along: bool            # the way's own direction

  @property
  def way(self) -> tuple[int | str, int]:
    return self.map, int(self.road_map.piece_way[self.index])

  @property
  def road(self) -> int:
    return int(self.road_map.road[self.way[1]])

  @property
  def limit(self) -> float:
    return float((self.road_map.forward if self.along else self.road_map.backward)[self.way[1]])

  @property
  def ends(self) -> tuple[tuple[int, int], tuple[int, int]]:
    y0, x0, y1, x1 = (int(v) for v in self.road_map.pieces[self.index])
    return ((y0, x0), (y1, x1)) if self.along else ((y1, x1), (y0, x0))

  def turned(self) -> 'Piece':
    return Piece(self.map, self.road_map, self.index, not self.along)


def meters(a: tuple[int, int], b: tuple[int, int]) -> np.ndarray:
  """(east, north) from a to b, in 1e-7 degrees."""
  return np.array([(b[1] - a[1]) * np.cos(np.radians(a[0] * 1e-7)), b[0] - a[0]]) * METERS_PER_UNIT


def heading(step: np.ndarray) -> float:
  return float(np.degrees(np.arctan2(step[0], step[1])))


def turn(a: float, b: float) -> float:
  return (b - a + 180) % 360 - 180


def _next(piece: Piece, maps_at: MapsAt, back: bool) -> tuple[Piece | None, list[Piece]]:
  """The piece that goes on, and all of them where that isn't plain. back: from where the car came."""
  start, node = piece.ends
  course = heading(meters(start, node))
  found: list[tuple[float, Piece]] = []
  for name, road_map in maps_at(node[1] * 1e-7, node[0] * 1e-7) or ():
    for index, along in road_map.touching(*node):
      other = Piece(name, road_map, index, along)
      if (name, index) == (piece.map, piece.index):
        continue
      oneway = int(road_map.oneway[other.way[1]]) * (1 if along != back else -1)
      a, b = other.ends
      if oneway >= 0 and a != b:
        found.append((abs(turn(course, heading(meters(a, b)))), other))
  found = sorted((f for f in found if f[0] < NO_WAY_ON), key=lambda f: f[0])
  turns_off = False
  same_way, same_name = [f for f in found if f[1].way == piece.way], [f for f in found if piece.road != 0 and f[1].road == piece.road]
  for same in (same_way, same_name, found if len(found) == 1 else []):
    if same:
      if same[0][0] > CORNER and found[0][0] < STRAIGHT:
        turns_off = True  # its name turns off here, and another road goes straight on: nobody can tell
        break
      return same[0][1], []
  if len(found) > 1 and found[0][0] < STRAIGHT and found[1][0] > found[0][0] + STRAIGHT and not turns_off:
    return found[0][1], []
  return None, [f[1] for f in found]


def follow(piece: Piece, maps_at: MapsAt, distance: float, back: bool = False,
           stop: Callable[[Piece], bool] = lambda p: False) -> tuple[list[Piece], list[Piece]]:
  """(the pieces from this one on, what it could be after them). back: against the traffic, the pieces point that way too."""
  pieces, seen, length = [piece], {(piece.map, piece.index)}, 0.0
  while length < distance and len(pieces) < MAX_PIECES:
    onward, choices = _next(pieces[-1], maps_at, back)
    if onward is None:
      return pieces, choices
    if (onward.map, onward.index) in seen or stop(onward):
      break
    seen.add((onward.map, onward.index))
    pieces.append(onward)
    length += float(np.hypot(*meters(*onward.ends)))
  return pieces, []


def _simplify(points: np.ndarray) -> np.ndarray:
  """The points that matter (Douglas and Peucker)."""
  keep = np.zeros(len(points), dtype=bool)
  keep[[0, -1]] = True
  spans = [(0, len(points) - 1)]
  while spans:
    a, b = spans.pop()
    if b - a < 2:
      continue
    line, rest = points[b] - points[a], points[a + 1:b] - points[a]
    share = np.clip(rest @ line / max(float(line @ line), 1e-6), 0, 1)
    off = np.hypot(*(rest - share[:, None] * line).T)
    i = int(off.argmax())
    if off[i] > DRAWN_OFF:
      keep[a + 1 + i] = True
      spans += [(a, a + 1 + i), (a + 1 + i, b)]
  return np.flatnonzero(keep)


def curve_faster(percent: int, curve_g: float) -> float:
  """How many times the usual speed the driver wants through curves. The push to the side grows with its square, so it ends at TIGHTEST."""
  return max(1.0, min(1 + max(0, min(MOST_FASTER, percent)) / 100, float(np.sqrt(TIGHTEST / curve_g))))


def _runs(bend: np.ndarray, length: np.ndarray) -> list[tuple[int, int]]:
  """The bends i:j that are one curve: to the same side, without a longer straight in between."""
  runs, i = [], 0
  while i < len(bend):
    j = i + 1
    while j < len(bend) and bend[j] * bend[i] >= 0 and length[j] < SAME_CURVE:
      j += 1
    runs.append((i, j))
    i = j
  return runs


def curves(points: np.ndarray, side_g: np.ndarray, faster: float = 1.0) -> list[tuple[float, float, float]]:
  """(meters from the first point, m/s, m to where it ends) for every bend of a curve. side_g: of each point, how hard the car may be pushed aside there.
  faster: how many times the speed, see curve_faster."""
  at = np.r_[0, np.cumsum(np.hypot(*np.diff(points, axis=0).T))]
  kept = _simplify(points)
  points, at, side_g = points[kept], at[kept], side_g[kept]
  if len(points) < 3:
    return []
  steps = np.diff(points, axis=0)
  length = np.hypot(*steps.T)
  course = np.degrees(np.arctan2(steps[:, 0], steps[:, 1]))
  bend = (np.diff(course) + 180) % 360 - 180
  for k in range(len(bend) - 1):  # one short piece to the side and straight on again
    if abs(bend[k] + bend[k + 1]) < MIN_TURN / 2 and length[k + 1] * abs(np.sin(np.radians(bend[k]))) < JOG:
      bend[k] = bend[k + 1] = 0.0
  runs = _runs(bend, length)
  turned = [float(bend[i:j].sum()) for i, j in runs]

  def jog(n: int) -> bool:
    """There and back within a car's width or two: where a road is drawn as one line or two, or gets a lane more."""
    for a, b in ((n - 1, n), (n, n + 1)):
      if a >= 0 and b < len(runs) and abs(turned[a] + turned[b]) < MIN_TURN / 2:
        i, j = runs[a][0], runs[b][1]
        before, across = steps[i] / length[i], points[j] - points[i + 1]
        if abs(before[0] * across[1] - before[1] * across[0]) < JOG:
          return True
    return False

  found = []
  for n, (i, j) in enumerate(runs):
    if abs(turned[n]) < MIN_TURN or jog(n):
      continue
    angle = np.maximum(np.radians(abs(bend[i:j])), 1e-3)
    before, after = length[i:j].copy(), length[i + 1:j + 1].copy()
    before[0], after[-1] = min(before[0], after[0]), min(before[-1], after[-1])  # the straights beside it aren't in the curve
    arc = np.clip((before + after) / 2, MIN_ARC, np.maximum(MIN_ARC, 8 * IN_LANE / angle))
    own = arc
    if j - i >= 3:  # points set by hand: three together are nearer to the real bend than one
      angle3, arc3 = (np.convolve(np.pad(x, 1, mode='edge'), np.ones(3), mode='valid') for x in (angle, arc))
      apart = angle / arc < angle3 / arc3 / 2  # much gentler than its neighbors: the way out of a corner, not a slip of the hand
      angle, arc = np.where(apart, angle, angle3), np.where(apart, arc, arc3)
    radius = arc / angle
    speeds = np.sqrt(side_g[i + 1:j + 1] * radius)
    speeds = np.where(speeds > SLOWEST, speeds * faster, speeds)  # cruise goes no slower than that, which is too fast for some of these already
    found += [(float(at[k + 1]), max(SLOWEST, float(speeds[k - i])), float(own[k - i]) / 2) for k in range(i, j)]
  return found


@dataclass(frozen=True)
class Ahead:
  at: float              # m on the way, see RoadAhead.way_driven
  speed: float           # m/s to have there: the limit, or for a curve what it can be driven at
  curve: bool = False
  end: float = 0.0       # m, of a curve


@dataclass(frozen=True)
class Sign:
  at: float              # m on the way
  kind: int              # STOP or LIGHT
  point: tuple[int, int]


class SignsAhead:
  """The stop signs and traffic lights on the way.

  Only a stop sign slows the car, and only down to the slowest that its cruise can hold: the camera and the driver do the
  rest. So a sign that isn't there costs a slow moment, and never cruise. What color a light has, no map knows."""

  def __init__(self) -> None:
    self.signs: list[Sign] = []
    self.passed_by: set[tuple[int, int]] = set()  # the driver went on over them with the accelerator
    self._pressed_s = 0.0

  def forget(self) -> None:
    self.signs = []

  def update(self, way_driven: float, pieces: list[Piece], at: np.ndarray, sign_at: SignAt) -> None:
    passed = [s for s in self.signs if s.at <= way_driven < s.at + SIGN_PAST]
    found = []
    for i, piece in enumerate(pieces):
      point = piece.ends[1]
      code = sign_at(point)
      if code & STOP and piece.road_map.kind[piece.way[1]] == MOTORWAY:
        continue  # a freeway has none: a slip of the hand
      if code & (ALONG if piece.along else AGAINST) and not any(p.point == point for p in passed):
        found.append(Sign(float(at[i + 1]), code & (STOP | LIGHT), point))
    self.signs = passed + found

  def driver(self, way_driven: float, v_ego: float, gas: bool, dt: float) -> None:
    """A foot on the accelerator, over the speed for a stop sign, says that the map is wrong there."""
    may, sign = self.speed(way_driven)
    self._pressed_s = self._pressed_s + dt if gas and sign is not None and v_ego > may + AT_SPEED else 0.0
    if self._pressed_s >= NOT_THIS_ONE_S and sign is not None:
      self.passed_by.add(sign.point)
      self._pressed_s = 0.0

  def speed(self, way_driven: float) -> tuple[float, Sign | None]:
    """(m/s that the car may have now, for which stop sign), or (inf, None)."""
    sign = next((s for s in self.signs if s.kind == STOP and way_driven < s.at + SIGN_PAST and s.point not in self.passed_by), None)
    if sign is None:
      return np.inf, None
    gap = sign.at - way_driven - EARLY_S * SLOWEST
    return float(np.sqrt(SLOWEST * SLOWEST + 2 * SLOW_DOWN_STOP * max(gap, 0.0))), sign

  def next(self, way_driven: float, kind: int) -> float:
    """m to the next one, 0 for none."""
    return next((s.at - way_driven for s in self.signs if s.kind == kind and s.at > way_driven and s.point not in self.passed_by), 0.0)


class RoadAhead:
  """The lower limits and the curves on the way, as the car gets to them."""

  def __init__(self):
    self.way_driven = 0.0
    self.ahead: list[Ahead] = []
    self.expected: set[tuple[int | str, int]] = set()  # ways that the car should come to
    self.signs = SignsAhead()
    self._seen_at = -np.inf
    self._now: float | None = None

  def forget(self) -> None:
    self.ahead, self.expected = [], set()
    self.signs.forget()

  def update(self, now: float, v_ego: float, piece: Piece | None, into: float, maps_at: MapsAt,
             limit_of: Callable[[Piece], float], curve_g: float | None, faster: float = 1.0, sign_at: SignAt | None = None) -> None:
    """piece: the one the car is on, or None while that isn't sure. into: m from its start. curve_g: None = leave out the curves.
    faster: see curve_faster. sign_at: the stop sign or light at a point, None = leave them out."""
    if self._now is not None:
      self.way_driven += v_ego * min(now - self._now, 2.0)
    self._now = now
    if piece is None:
      if now - self._seen_at > KEEP_S:
        self.forget()
      return
    self._seen_at = now
    pieces, choices = follow(piece, maps_at, LOOK_AHEAD + into)
    starts = [p.ends[0] for p in pieces] + [pieces[-1].ends[1]]
    points = np.array([meters(starts[0], p) for p in starts])
    here = self.way_driven - into
    at = here + np.r_[0, np.cumsum(np.hypot(*np.diff(points, axis=0).T))]
    if sign_at is not None:
      self.signs.update(self.way_driven, pieces, at, sign_at)
    else:
      self.signs.forget()
    # A bend no longer counts a moment before its end: cruise is slow to pull
    def counts(a: Ahead) -> bool:
      return self.way_driven + (LET_GO_S * v_ego if v_ego < a.speed + AT_SPEED else 0.0) < a.end

    passed = [a for a in self.ahead if a.curve and a.at <= self.way_driven and counts(a)]
    self.expected = {p.way for p in pieces}
    self.ahead = passed + self._zones(pieces, at, choices, limit_of)
    if curve_g is not None:
      behind = [p.turned() for p in follow(piece.turned(), maps_at, LOOK_BACK, back=True)[0][:0:-1]]
      whole = behind + pieces
      points = np.array([meters(piece.ends[0], p.ends[0]) for p in whole] + [points[-1]])
      start = here - float(np.hypot(*np.diff(points[:len(behind) + 1], axis=0).T).sum())
      kinds = np.array([p.road_map.kind[p.way[1]] for p in [whole[0], *whole]])
      bends = [Ahead(start + d, v, True, start + d + end) for d, v, end in curves(points, curve_g + BANKED * (kinds == MOTORWAY), faster)]
      self.ahead += [a for a in bends if a.at > self.way_driven and counts(a)]

  def _zones(self, pieces: list[Piece], at: np.ndarray, choices: list[Piece], limit_of: Callable[[Piece], float]) -> list[Ahead]:
    zones: list[list[float]] = []  # start, end, limit
    for i, limit in enumerate([limit_of(p) for p in pieces]):
      if zones and abs(zones[-1][2] - limit) < 0.1:
        zones[-1][1] = at[i + 1]
      else:
        zones.append([at[i], at[i + 1], limit])
    found = [Ahead(float(a), limit) for i, (a, b, limit) in enumerate(zones) if limit > 0 and (b - a >= MIN_ZONE or i in (0, len(zones) - 1))]
    limits = [limit_of(p) for p in choices]
    if choices and all(limits):
      found.append(Ahead(float(at[-1]), max(limits)))  # whichever it is, it is no higher
    return found

  def speed(self, offset: float) -> tuple[float, Ahead | None]:
    """(m/s that the car may have now, for what), or (inf, None). offset: added to limits, not to curves."""
    best, why = np.inf, None
    for a in self.ahead:
      there = max(a.speed + (0.0 if a.curve else offset), 1.0)
      gap = a.at - self.way_driven - EARLY_S * there
      now = float(np.sqrt(there * there + 2 * SLOW_DOWN * max(gap, 0.0)))
      if now < best:
        best, why = now, a
    return best, why
