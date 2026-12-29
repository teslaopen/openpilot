"""The small tiles on the device (tiles.py), for the road matcher."""
import os

import numpy as np

from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.speedlimit.road_map import CELL, RoadMap, grid
from openpilot.selfdrive.speedlimit.tiles import SIGNS_TILE, Place, TileFile, tile_at, tile_of, tiles_in, unpack, unpack_signs

KEPT = 6  # tiles in memory: the car is in one, and near the edge or corner of up to three more


class TileMap:
  """The tiles on the device, read as the car gets to them. New ones count as soon as they are there, also in a drive."""

  def __init__(self, folder: str):
    self.folder = folder
    self.tiles: dict[Place, TileFile] = {}
    self.signs: dict[Place, TileFile] = {}
    self._changed = -1
    self._maps: dict[str, RoadMap] = {}
    self._signs: dict[Place, tuple[str, dict[tuple[int, int], int]]] = {}
    self.look()

  def look(self) -> None:
    try:
      changed = os.stat(self.folder).st_mtime_ns
    except OSError:
      changed = -1
    if changed != self._changed:
      self.tiles, self.signs, self._changed = tiles_in(self.folder), tiles_in(self.folder, SIGNS_TILE), changed

  def near(self, longitude: float, latitude: float) -> list[tuple[str, RoadMap]] | None:
    """The tiles with the roads around a point, or None where one of them isn't on the device: a road could be missing."""
    self.look()
    y, x = round(latitude * 1e7), round(longitude * 1e7)
    rows, columns = tile_of(*(np.array([[v + i * CELL for i in (-1, 0, 1)] for v in (y, x)])))
    places = {(int(a), int(b)) for a in rows for b in columns}
    if not places <= self.tiles.keys() or self.tiles[tile_at(longitude, latitude)].hash == 'none':
      return None
    maps = [(file.name.rsplit('_', 1)[0], self._read(file.name)) for file in (self.tiles[p] for p in sorted(places)) if file.hash != 'none']
    return None if any(m is None for _, m in maps) else [(n, m) for n, m in maps if m is not None]

  def _read(self, file: str) -> RoadMap | None:
    name = file.rsplit('_', 1)[0]  # a newer map can have the same tile
    if name in self._maps:
      self._maps[name] = self._maps.pop(name)  # used last
      return self._maps[name]
    path = os.path.join(self.folder, file)
    try:
      with open(path, 'rb') as f:
        self._maps[name] = RoadMap('', {}, grid(unpack(f.read())))
    except OSError:
      return None  # a newer one took its place: next time
    except (ValueError, IndexError):
      cloudlog.exception("speed limit tile is damaged")
      try:
        os.remove(path)  # the download gets it again
      except OSError:
        pass
      return None
    while len(self._maps) > KEPT:
      del self._maps[next(iter(self._maps))]
    return self._maps[name]

  def sign_at(self, point: tuple[int, int]) -> int:
    """The stop sign or light at exactly this point of a road, (latitude, longitude) in 1e-7 degrees: see osm_pbf.STOP. 0 for none."""
    place = (int(tile_of(*point)[0]), int(tile_of(*point)[1]))
    file = self.signs.get(place)
    if file is None or file.hash == 'none':
      return 0
    if self._signs.get(place, ('', {}))[0] != file.hash:
      path = os.path.join(self.folder, file.name)
      found: dict[tuple[int, int], int] = {}
      try:
        with open(path, 'rb') as f:
          found = unpack_signs(f.read())
      except OSError:
        return 0  # a newer one took its place: next time
      except (ValueError, IndexError):
        cloudlog.exception("tile with stop signs is damaged")
        try:
          os.remove(path)  # the download gets it again
        except OSError:
          pass
      self._signs.pop(place, None)
      self._signs[place] = (file.hash, found)
      while len(self._signs) > KEPT:
        del self._signs[next(iter(self._signs))]
    return self._signs[place][1].get(point, 0)
