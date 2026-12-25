"""The driver's own limits, for roads where the map is wrong or has none.

They are kept by where the road is, not by the map's numbers for it, so they outlast a new map and new software. The file is in
the folder of the maps, on the device alone: it says where the driver drives, so it goes into no log and no copy of the settings."""
import json
import math
import os
import time

import numpy as np

from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.speedlimit.road_ahead import MapsAt, Piece, follow, heading, meters, turn
from openpilot.selfdrive.speedlimit.road_map import METERS_PER_UNIT

FILE = 'corrections.json'
VERSION = 1
LOWEST, HIGHEST = 6.7, 38.0  # m/s, 15 and 85 mph
SAME_ROAD_OFF = 25.0   # m, a road with the same name can be drawn this far from where it was
OTHER_ROAD_OFF = 8.0   # and one with another: a street beside it must not get its limit
MAX_TURNED = 30.0      # degrees
ON = 8_000.0           # m, to where the limit or the road changes, at most this far
BACK_LOWER = 5_000.0   # back to where the limit began
BACK_HIGHER = 400.0    # a higher one only as far back as the driver was slow to tap: the sign isn't far behind
MAX_KEPT = 2000


def _makes_sense(c: dict) -> bool:
  return (LOWEST - 0.1 <= c['limit'] <= HIGHEST + 0.1 and isinstance(c['road'], int) and isinstance(c['oneway'], bool) and len(c['pieces']) > 0 and
          all(len(p) == 4 and all(isinstance(v, int) and abs(v) <= 1_800_000_000 for v in p) for p in c['pieces']))


class Corrections:
  def __init__(self, folder: str):
    self.path = os.path.join(folder, FILE)
    self.all: list[dict] = []  # limit (m/s), road, oneway, made, pieces [[latitude, longitude, latitude, longitude], ...] in 1e-7 degrees
    try:
      with open(self.path) as f:
        saved = json.load(f)
      if saved['version'] == VERSION:
        self.all = [c for c in saved['corrections'] if _makes_sense(c)]
    except FileNotFoundError:
      pass
    except (OSError, ValueError, KeyError, TypeError):
      cloudlog.error("speed limit corrections can't be read")
      try:
        os.replace(self.path, self.path + '.bad')
      except OSError:
        pass
    self._index()

  def _index(self) -> None:
    self._pieces = np.array([p for c in self.all for p in c['pieces']], dtype=np.int64).reshape(-1, 4)
    self._which = np.repeat(np.arange(len(self.all)), [len(c['pieces']) for c in self.all])
    self._known: dict[tuple, int | None] = {}

  def find(self, piece: Piece) -> int | None:
    """The newest one for this piece of road, in the direction it is driven."""
    if not self.all:
      return None
    key = (piece.map, piece.index, piece.along)
    if key not in self._known:
      if len(self._known) > 5000:
        self._known.clear()
      self._known[key] = self._find(piece)
    return self._known[key]

  def _find(self, piece: Piece) -> int | None:
    (y0, x0), (y1, x1) = piece.ends
    y, x = (y0 + y1) / 2, (x0 + x1) / 2
    near = np.flatnonzero((np.minimum(self._pieces[:, 0], self._pieces[:, 2]) < y + 5000) & (np.maximum(self._pieces[:, 0], self._pieces[:, 2]) > y - 5000) &
                          (np.minimum(self._pieces[:, 1], self._pieces[:, 3]) < x + 10000) & (np.maximum(self._pieces[:, 1], self._pieces[:, 3]) > x - 10000))
    if not len(near):
      return None
    local = (self._pieces[near] - (y, x, y, x)) * METERS_PER_UNIT
    local[:, (1, 3)] *= np.cos(np.radians(y * 1e-7))
    start, along = local[:, :2], local[:, 2:] - local[:, :2]
    share = np.clip(-(start * along).sum(axis=1) / np.maximum((along * along).sum(axis=1), 1e-6), 0, 1)
    off = np.hypot(*(start + share[:, None] * along).T)
    course = heading(meters(*piece.ends))
    best = None
    for i in np.flatnonzero(off < SAME_ROAD_OFF):
      number = int(self._which[near[i]])
      kept = self.all[number]
      turned = abs(turn(course, float(np.degrees(np.arctan2(along[i, 1], along[i, 0])))))
      if turned <= MAX_TURNED or (not kept['oneway'] and turned >= 180 - MAX_TURNED):
        if off[i] < (SAME_ROAD_OFF if kept['road'] == piece.road != 0 else OTHER_ROAD_OFF):
          best = number if best is None else max(best, number)
    return best

  def limit(self, piece: Piece) -> float:
    """The driver's limit, or else the map's."""
    number = self.find(piece)
    return piece.limit if number is None else self.all[number]['limit']

  def add(self, piece: Piece, maps_at: MapsAt, limit: float) -> None:
    """From this piece on, and back, as far as the road has the limit it has here."""
    if not math.isfinite(limit):
      raise ValueError(limit)
    limit = min(HIGHEST, max(LOWEST, limit))
    now = self.limit(piece)

    def changes(p: Piece) -> bool:
      return (piece.road != 0 and p.road != piece.road) or abs(self.limit(p) - now) > 0.1

    def changes_back(p: Piece) -> bool:
      return changes(p.turned())

    pieces, _ = follow(piece, maps_at, ON, stop=changes)
    behind, _ = follow(piece.turned(), maps_at, BACK_LOWER if limit < now else BACK_HIGHER, back=True, stop=changes_back)
    self.all.append({'limit': limit, 'road': piece.road, 'oneway': int(piece.road_map.oneway[piece.way[1]]) != 0,
                     'made': int(time.time()),  # noqa: TID251 - a date
                     'pieces': [[*a, *b] for a, b in [p.turned().ends for p in reversed(behind[1:])] + [p.ends for p in pieces]]})
    self.all = self.all[-MAX_KEPT:]
    self._index()
    self._save()

  def remove(self, piece: Piece) -> bool:
    """All of the driver's limits for this piece: an older one below must not come up."""
    found = False
    while (number := self.find(piece)) is not None:
      del self.all[number]
      self._index()
      found = True
    if found:
      self._save()
    return found

  def _save(self) -> None:
    try:
      os.makedirs(os.path.dirname(self.path), exist_ok=True)
      with open(self.path + '.new', 'w') as f:
        json.dump({'version': VERSION, 'corrections': self.all}, f)
        f.flush()
        os.fsync(f.fileno())
      os.replace(self.path + '.new', self.path)
    except OSError:
      cloudlog.exception("speed limit corrections can't be saved")  # they still count until the car is off
