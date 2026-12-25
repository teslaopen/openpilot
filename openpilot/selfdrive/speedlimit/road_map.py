"""The speed limit map: road pieces in a grid, in files that are read from storage only where the car is."""
import json
import os
import shutil

import numpy as np

from openpilot.selfdrive.speedlimit.osm_pbf import Roads

VERSION = 1
CELL = 100_000            # 0.01 degree, in 1e-7 degrees: about 1.1 km
COLUMNS = 1 << 20
MAX_PIECE = 40_000        # longer pieces are cut, so that a piece is always in or next to the cell its middle is in
METERS_PER_UNIT = 2 * np.pi * 6371008.8 / 360 * 1e-7
MISSING = np.iinfo(np.int32).min
ARRAYS = ('pieces', 'piece_way', 'cells', 'cell_start', 'forward', 'backward', 'oneway', 'kind', 'road')


def cell_of(latitude, longitude):
  return (np.asarray(latitude, dtype=np.int64) // CELL + 20_000) * COLUMNS + np.asarray(longitude, dtype=np.int64) // CELL + 40_000


def road_pieces(roads: Roads) -> tuple[np.ndarray, np.ndarray]:
  """(latitude, longitude, latitude, longitude) from one point of a way to the next, and which way it is."""
  n = len(roads.latitude)
  way = np.repeat(np.arange(len(roads.kind), dtype=np.int32), np.diff(roads.offsets))
  start = np.arange(n - 1)
  start = start[(way[:-1] == way[1:]) & (roads.latitude[:-1] != MISSING) & (roads.latitude[1:] != MISSING)]
  pieces = np.stack([roads.latitude[start], roads.longitude[start], roads.latitude[start + 1], roads.longitude[start + 1]], axis=1)
  way = way[start]
  length = np.maximum(abs(pieces[:, 2].astype(np.int64) - pieces[:, 0]), abs(pieces[:, 3].astype(np.int64) - pieces[:, 1]))
  cuts = np.maximum(1, -(-length // MAX_PIECE)).astype(np.int64)
  whole = cuts == 1
  long, long_cuts = pieces[~whole].astype(np.float64), cuts[~whole]
  again = np.repeat(np.arange(len(long)), long_cuts)
  k = (np.arange(len(again)) - np.repeat(np.r_[0, np.cumsum(long_cuts)[:-1]], long_cuts))[:, None] if len(long) else np.empty((0, 1))
  step = (long[again, 2:] - long[again, :2]) / long_cuts[again, None]
  cut = np.hstack([long[again, :2] + k * step, long[again, :2] + (k + 1) * step]).round().astype(np.int32)
  return np.concatenate([pieces[whole], cut]), np.concatenate([way[whole], np.repeat(way[~whole], long_cuts)])


def grid(roads: Roads) -> dict[str, np.ndarray]:
  """ARRAYS: the road pieces by cell."""
  pieces, way = road_pieces(roads)
  middle = pieces[:, :2].astype(np.int64) + pieces[:, 2:]
  cell = cell_of(middle[:, 0] // 2, middle[:, 1] // 2)
  order = np.argsort(cell, kind='stable')
  cells, cell_start = np.unique(cell[order], return_index=True)
  return {'pieces': pieces[order], 'piece_way': way[order], 'cells': cells, 'cell_start': np.r_[cell_start, len(order)].astype(np.int64),
          'forward': roads.forward, 'backward': roads.backward, 'oneway': roads.oneway, 'kind': roads.kind, 'road': roads.road}


def save(roads: Roads, folder: str, meta: dict) -> None:
  """Written next to it first and then swapped in, so a map is always complete."""
  arrays = grid(roads)
  new, old = folder + '.new', folder + '.old'
  for path in (new, old):
    shutil.rmtree(path, ignore_errors=True)
  os.makedirs(new)
  for name in ARRAYS:
    np.save(os.path.join(new, name + '.npy'), arrays[name])
  known = (roads.forward > 0) | (roads.backward > 0)
  with open(os.path.join(new, 'meta.json'), 'w') as f:
    json.dump(meta | {'version': VERSION, 'ways': len(known), 'ways_with_limit': int(known.sum())}, f)
    f.flush()
    os.fsync(f.fileno())
  if os.path.isdir(folder):
    os.rename(folder, old)
  os.rename(new, folder)
  shutil.rmtree(old, ignore_errors=True)


def read_meta(folder: str) -> dict | None:
  try:
    with open(os.path.join(folder, 'meta.json')) as f:
      meta = json.load(f)
    return meta if meta['version'] == VERSION else None
  except (OSError, ValueError, KeyError, TypeError):
    return None


def installed(root: str) -> dict[str, dict]:
  """{folder: meta} of every complete map."""
  try:
    names = sorted(os.listdir(root))
  except OSError:
    return {}
  found = {os.path.join(root, n): read_meta(os.path.join(root, n)) for n in names if '.' not in n}
  return {folder: meta for folder, meta in found.items() if meta is not None}


def inside(polygons: list, longitude: float, latitude: float) -> bool:
  """Is the point in a GeoJSON MultiPolygon's coordinates?"""
  for rings in polygons:
    crossings = 0
    for ring in rings:
      x, y = np.asarray(ring, dtype=np.float64)[:, :2].T
      above = y > latitude
      i = np.flatnonzero(above[:-1] != above[1:])
      crossings += int((longitude < x[i] + (latitude - y[i]) * (x[i + 1] - x[i]) / (y[i + 1] - y[i])).sum())
    if crossings % 2:
      return True
  return False


class RoadMap:
  def __init__(self, folder: str, meta: dict, arrays: dict[str, np.ndarray] | None = None):
    """arrays: one that is in memory already, and not in a folder."""
    self.meta = meta
    for name in ARRAYS:
      setattr(self, name, np.load(os.path.join(folder, name + '.npy'), mmap_mode='r', allow_pickle=False) if arrays is None else arrays[name])

  def covers(self, longitude: float, latitude: float) -> bool:
    return inside(self.meta['area'], longitude, latitude)

  def _spans(self, wanted: np.ndarray) -> list[slice]:
    at = np.searchsorted(self.cells, wanted)
    at = at[self.cells[np.minimum(at, len(self.cells) - 1)] == wanted]
    return [slice(int(self.cell_start[i]), int(self.cell_start[i + 1])) for i in at]

  def touching(self, y: int, x: int) -> list[tuple[int, bool]]:
    """(piece, is it its start) of every piece with an end at exactly this point, in 1e-7 degrees."""
    reach = MAX_PIECE // 2 + 20  # a piece is in the cell of its middle
    wanted = np.unique(cell_of(np.array([y - reach, y - reach, y + reach, y + reach]), np.array([x - reach, x + reach, x - reach, x + reach])))
    found = []
    for span in self._spans(wanted):
      ends = self.pieces[span] == (y, x, y, x)
      for i, column in zip(*np.nonzero(ends[:, (0, 2)] & ends[:, (1, 3)]), strict=True):
        found.append((span.start + int(i), int(column) == 0))
    return found

  def near(self, longitude: float, latitude: float) -> tuple[np.ndarray, np.ndarray]:
    """Every piece in the cell of a point and the eight around it: (east, north, east, north) in meters from the point, and which it is."""
    x, y = round(longitude * 1e7), round(latitude * 1e7)
    spans = self._spans(np.array([cell_of(y + i * CELL, x + j * CELL) for i in (-1, 0, 1) for j in (-1, 0, 1)]))
    if not spans:
      return np.empty((0, 4)), np.empty(0, dtype=np.int64)
    local = np.concatenate([self.pieces[s] for s in spans]).astype(np.float64) - (y, x, y, x)
    local *= METERS_PER_UNIT
    local[:, (1, 3)] *= np.cos(np.radians(latitude))
    return local[:, (1, 0, 3, 2)], np.concatenate([np.arange(s.start, s.stop) for s in spans])
