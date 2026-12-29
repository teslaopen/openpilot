"""Which road is the car on, and what is its limit? Not known is always a fine answer: then the car drives as without this."""
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import Enum

import numpy as np

from openpilot.selfdrive.speedlimit.osm_pbf import ROADS
from openpilot.selfdrive.speedlimit.road_ahead import MapsAt, Piece, RoadAhead
from openpilot.selfdrive.speedlimit.road_map import RoadMap
from openpilot.selfdrive.speedlimit.tile_map import TileMap

MAX_OFF_ROAD = 25.0       # m from the middle of the road as drawn: half a wide highway, and GPS that is off
MAX_ACCURACY = 20.0       # m, GPS worse than this says nothing
MAX_TURNED = 35.0         # degrees between the car and the road: leaves out the road that is being crossed
DEGREES_TO_METERS = 0.3   # how much a road that points elsewhere counts as further away
STAY = 10.0               # m, the road the car is on already is taken over one that looks this much nearer
CLEAR = 5.0               # m, two roads closer to each other than this with other limits: which one is not known
MIN_SPEED = 3.0           # m/s, below it the GPS has no direction. A stopped car stays on its road
SAME_ROAD_S = 1.0         # a new limit has to last this long, on the same road
NEW_ROAD_S = 2.5          # and on another
RAMP_S = 60.0             # a ramp without a limit keeps the last one this long: it must not speed the car up
KEEP_S = 5.0              # no road or no GPS: the last limit counts this long
RAMPS = {number for name, number in ROADS.items() if name.endswith(b'_link')}


class Status(Enum):
  """The names are those of cereal's SpeedLimitMap.Status."""
  noMap = 0       # none on the device for this place
  noGps = 1
  noRoad = 2      # on no road that is on the map, or on one of two
  noLimit = 3     # the map doesn't have this road's limit
  known = 4
  held = 5        # from an earlier road, or the speed the driver went on to: see hold.py


@dataclass(frozen=True)
class Match:
  way: tuple[int | str, int]  # map or tile, way
  road: int
  limit: float          # m/s, 0 = the map doesn't have it
  ramp: bool = False
  piece: Piece | None = field(default=None, compare=False)  # the nearest piece of it, as it is driven
  into: float = field(default=0.0, compare=False)           # m from that piece's start


class RoadMatcher:
  def __init__(self, maps: list[RoadMap]):
    self.maps = maps
    self.current: Match | None = None

  def match(self, longitude: float, latitude: float, bearing: float, tiles: list[tuple[str, RoadMap]] | None = None) -> Match | None:
    """tiles: the small ones around this place. They go before a whole state, and each holds only its own part of the roads."""
    if tiles is not None:
      found = [c for name, tile in tiles for c in self._candidates(name, tile, longitude, latitude, bearing)]
      return self._choose(found) if found else None
    for index, road_map in enumerate(self.maps):
      best = self._candidates(index, road_map, longitude, latitude, bearing)
      if best:
        return self._choose(best)
    return None

  def _candidates(self, index: int | str, road_map: RoadMap, longitude: float, latitude: float, bearing: float) -> list[tuple[float, Match]]:
    """(how far off, road) of every road the car could be on, nearest first."""
    pieces, index_of = road_map.near(longitude, latitude)
    if not len(pieces):
      return []
    start, along = pieces[:, :2], pieces[:, 2:] - pieces[:, :2]
    length2 = np.maximum((along * along).sum(axis=1), 1e-6)
    share = np.clip(-(start * along).sum(axis=1) / length2, 0, 1)
    off = np.hypot(*(start + share[:, None] * along).T)
    near = np.flatnonzero(off < MAX_OFF_ROAD)
    if not len(near):
      return []
    index_of, off, along, share = index_of[near], off[near], along[near], share[near]
    ways = np.asarray(road_map.piece_way[index_of])
    turned = (np.degrees(np.arctan2(along[:, 0], along[:, 1])) - bearing + 180) % 360 - 180
    oneway = road_map.oneway[ways]
    with_way = (abs(turned) <= MAX_TURNED) & (oneway >= 0)
    against = (abs(turned) >= 180 - MAX_TURNED) & (oneway <= 0)
    score = off + DEGREES_TO_METERS * np.minimum(abs(turned), 180 - abs(turned))
    found: dict[int, tuple[float, Match]] = {}
    for i in np.flatnonzero(with_way | against)[np.argsort(score[with_way | against], kind='stable')]:
      way = int(ways[i])
      if way not in found:
        limit = float((road_map.forward if with_way[i] else road_map.backward)[way])
        into = float((share[i] if with_way[i] else 1 - share[i]) * np.hypot(*along[i]))
        found[way] = (float(score[i]), Match((index, way), int(road_map.road[way]), limit, int(road_map.kind[way]) in RAMPS,
                                             Piece(index, road_map, int(index_of[i]), bool(with_way[i])), into))
    return list(found.values())

  def _same_road(self, match: Match) -> bool:
    current = self.current
    return current is not None and (match.way == current.way or (match.road != 0 and match.road == current.road))

  def _choose(self, candidates: list[tuple[float, Match]]) -> Match | None:
    ranked = sorted(candidates, key=lambda c: c[0] - (STAY if self._same_road(c[1]) else 0))
    score, best = ranked[0]
    if not self._same_road(best):
      for other_score, other in ranked[1:]:
        if abs(other.limit - best.limit) > 0.1 and other_score - score < CLEAR:
          return None
    self.current = best
    return best


class SpeedLimit:
  """The limit that counts, from one GPS fix after another."""

  def __init__(self, maps: list[RoadMap], tiles: TileMap | None = None, corrected: Callable[[Piece], float] = lambda piece: piece.limit):
    """corrected: the limit of a piece of road, with the driver's own ones."""
    self.maps = maps
    self.tiles = tiles
    self.corrected = corrected
    self.ahead = RoadAhead()
    self.here: Match | None = None       # the road the car is on, while that is sure
    self.matcher = RoadMatcher(maps)
    self.limit = 0.0
    self.status = Status.noGps if self._any_map() else Status.noMap
    self._road: Match | None = None      # the one that limit is from
    self._new: tuple[Status, float] | None = None
    self._new_since = 0.0
    self._last_match = -np.inf
    self._last_known = -np.inf           # when the car was last on a road with a limit

  def _any_map(self) -> bool:
    if self.tiles is not None:
      self.tiles.look()  # the first ones can come during the drive
    return bool(self.maps or (self.tiles is not None and self.tiles.tiles))

  def update(self, now: float, fix, v_ego: float = 0.0, curve_g: float | None = None, curve_faster: float = 1.0,
             signs: bool = False) -> None:
    """fix: a GpsLocationData, or None without one. The others: for the road ahead. signs: also the stop signs and lights."""
    match = self._update(now, fix)
    # not while it only looks like another road: that would follow a street the car just passes
    sure = match is not None and (self._new is None or self._same_road(match) or match.way in self.ahead.expected)
    self.here = match if sure else None
    self.ahead.update(now, v_ego, match.piece if sure else None, match.into if sure else 0.0, self.maps_at(match), self.corrected,
                      curve_g, curve_faster, self.tiles.sign_at if signs and self.tiles is not None else None)

  def maps_at(self, match: Match | None) -> MapsAt:
    """The maps with the roads around a point."""
    if match is not None and isinstance(match.way[0], int):
      number = match.way[0]
      return lambda longitude, latitude: ((number, self.maps[number]),)
    return self.tiles.near if self.tiles is not None else lambda longitude, latitude: None

  def _same_road(self, match: Match) -> bool:
    return self._road is not None and match.road != 0 and match.road == self._road.road

  def corrections_changed(self) -> None:
    """The driver said what the limit here is: no need to wait whether it lasts."""
    if self.here is not None and self.here.piece is not None and (limit := self.corrected(self.here.piece)) != self.limit:
      self.status, self.limit = Status.known if limit > 0 else Status.noLimit, limit
      self._new, self._road = None, replace(self.here, limit=limit)

  def _update(self, now: float, fix) -> Match | None:
    """The road the car is on now, or None."""
    if not self._any_map():
      self.limit, self.status = 0.0, Status.noMap
      return None
    # One of the two GPS receivers only says how good the height is, which is about twice as bad
    if fix is None or not 0 <= (fix.horizontalAccuracy or fix.verticalAccuracy / 2) <= MAX_ACCURACY:
      self._lost(now, Status.noGps)
      return None
    if fix.speed < MIN_SPEED:
      if self.status == Status.known:
        self._last_match = now
      return self.here
    tiles = self.tiles.near(fix.longitude, fix.latitude) if self.tiles is not None else None
    if tiles is None and not any(m.covers(fix.longitude, fix.latitude) for m in self.maps):
      self._lost(now, Status.noMap)
      return None
    match = self.matcher.match(fix.longitude, fix.latitude, fix.bearingDeg, tiles)
    if match is None:
      self._new = None
      self._lost(now, Status.noRoad)
      return None
    match = replace(match, limit=self.corrected(match.piece))
    self._last_match = now
    if match.limit > 0:
      self._last_known = now
    elif match.ramp and self.status == Status.known and now - self._last_known < RAMP_S:
      self._new = None
      return match
    wanted = (Status.known if match.limit > 0 else Status.noLimit, match.limit)
    if wanted == (self.status, self.limit):
      self._new, self._road = None, match
      return match
    if self._new != wanted:
      self._new, self._new_since = wanted, now
    if now - self._new_since >= (SAME_ROAD_S if self._same_road(match) else NEW_ROAD_S):
      (self.status, self.limit), self._new, self._road = wanted, None, match
    return match

  def _lost(self, now: float, status: Status) -> None:
    if self.status != Status.known or now - self._last_match > KEEP_S:
      self.limit, self.status = 0.0, status
      self._road = None
