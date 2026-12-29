"""The speed limit map in small tiles of a quarter degree (about 28 by 22 km), so a comma needs only those around the car.

All tiles of the US are in one file, with an index in front, and a comma asks the server for just its parts of that file.
make_tiles.py writes it, tile_download.py fetches from it, and speedlimitd reads the tiles on the device through tile_map.py.

A tile: the roads in it, cut at its edges, points rounded to 0.1 m, as one list of numbers and packed with xz (which has a
check of its own). 10 KB to 1 MB.

Stop signs and traffic lights are in small tiles of their own, behind the tiles with the roads, with an index of their own. The
note (speed-limits.json) says where that begins. Software from before them reads the same file and never looks there."""
import hashlib
import lzma
import os
import re
import struct
from dataclasses import dataclass, replace

import numpy as np

from openpilot.selfdrive.speedlimit.osm_pbf import AGAINST, ALONG, LIGHT, ROADS, STOP, Roads, Signs, read_numbers, unzigzag, write_numbers, zigzag
from openpilot.selfdrive.speedlimit.road_map import CELL, MISSING, road_pieces

FORMAT = 1                # another number means that older software can't read it
MAGIC = b'OPSLMAP1'
SIDE = 25                 # cells
ROUND = 10                # 1e-7 degrees
MAX_UNPACKED = 64 << 20
TILE_HEAD = struct.Struct('<4sIII')  # b'SLT1', roads, names, points
INDEX_ROW = np.dtype([('y', '<u2'), ('x', '<u2'), ('size', '<u4'), ('hash', 'V8')])
SIGNS_FORMAT = 1
SIGN_HEAD = struct.Struct('<4sI')  # b'SIG1', signs
SIGN_CODES = [kind | way for kind in (STOP, LIGHT) for way in (ALONG, AGAINST, ALONG | AGAINST)]
ROADS_TILE, SIGNS_TILE = 'tile', 'signs'  # the files' endings on the device
NAME = re.compile(r'(\d{1,4})_(\d{1,4})_([0-9a-f]{16}|none)_(\d{8})\.(tile|signs)')

Place = tuple[int, int]   # row from the south pole, column from the date line


class BadTile(ValueError):
  pass


def tile_of(latitude, longitude):
  """1e-7 degrees, one or many."""
  row = (np.asarray(latitude, dtype=np.int64) // CELL + 90 * 100) // SIDE
  return row, (np.asarray(longitude, dtype=np.int64) // CELL + 180 * 100) // SIDE


def tile_at(longitude: float, latitude: float) -> Place:
  y, x = tile_of(round(latitude * 1e7), round(longitude * 1e7))
  return int(y), int(x)


def tile_hash(packed: bytes) -> bytes:
  return hashlib.blake2b(packed, digest_size=8).digest()


# *** one tile ***

def _names_over_edges(roads: Roads, way: np.ndarray, tile: np.ndarray) -> np.ndarray:
  """A road without a name that goes on in the next tile gets its number for a name, so that the car stays on it over the edge."""
  first, last = np.full(len(roads.kind), np.iinfo(np.int64).max), np.zeros(len(roads.kind), dtype=np.int64)
  np.minimum.at(first, way, tile)
  np.maximum.at(last, way, tile)
  number = np.arange(1, len(roads.kind) + 1) if roads.way is None else roads.way
  return np.where((roads.road == 0) & (first < last), np.maximum(number & 0x7fffffff, 1), roads.road).astype(np.int32)


def split(roads: Roads) -> dict[Place, Roads]:
  """The part of every road in each tile. A road that leaves a tile and comes back is two in it."""
  pieces, way = road_pieces(roads)
  middle = pieces[:, :2].astype(np.int64) + pieces[:, 2:]
  y, x = tile_of(middle[:, 0] // 2, middle[:, 1] // 2)
  tile = y * 10_000 + x
  road = _names_over_edges(roads, way, tile)
  order = np.argsort(tile, kind='stable')
  starts = np.r_[0, np.flatnonzero(np.diff(tile[order])) + 1] if len(order) else np.empty(0, dtype=np.int64)
  parts = {}
  for a, b in zip(starts, np.r_[starts[1:], len(order)], strict=True):
    here = order[a:b]
    p, w = pieces[here], way[here]
    first = np.r_[True, (w[1:] != w[:-1]) | (p[1:, 0] != p[:-1, 2]) | (p[1:, 1] != p[:-1, 3])]
    begin = np.flatnonzero(first)
    count = np.diff(np.r_[begin, len(p)])
    offsets = np.r_[0, np.cumsum(count + 1)]
    points = np.empty((offsets[-1], 2), dtype=np.int32)
    points[offsets[:-1]] = p[begin, :2]
    points[np.arange(len(p)) + np.cumsum(first)] = p[:, 2:]
    own = w[begin]
    parts[int(y[here[0]]), int(x[here[0]])] = Roads(
      roads.forward[own], roads.backward[own], roads.oneway[own], roads.kind[own], road[own], offsets.astype(np.int64),
      points[:, 0], points[:, 1], None if roads.way is None else roads.way[own])
  return parts


def pack(roads: Roads) -> bytes:
  names, name = np.unique(roads.road, return_inverse=True)
  steps = [zigzag(np.diff((values.astype(np.int64) + ROUND // 2) // ROUND, prepend=0)) for values in (roads.latitude, roads.longitude)]
  numbers = [np.diff(roads.offsets), name, np.rint(roads.forward * 100), np.rint(roads.backward * 100), *steps]
  head = TILE_HEAD.pack(b'SLT1', len(roads.kind), len(names), len(roads.latitude))
  raw = [head, names.astype('<i4').tobytes(), roads.kind.astype(np.uint8).tobytes(), roads.oneway.astype(np.int8).tobytes(),
         *(write_numbers(n) for n in numbers)]
  return lzma.compress(b''.join(raw), format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC32, preset=6)


def unpack(packed: bytes) -> Roads:
  try:
    xz = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    raw = xz.decompress(packed, MAX_UNPACKED)
    if not xz.eof or xz.unused_data:
      raise BadTile("tile cut short")
    magic, roads, names, points = TILE_HEAD.unpack_from(raw)
    if magic != b'SLT1' or len(raw) < TILE_HEAD.size + 4 * names + 2 * roads:
      raise BadTile("not a tile")
    at = TILE_HEAD.size
    name_list = np.frombuffer(raw, '<i4', names, at)
    kind = np.frombuffer(raw, np.uint8, roads, at + 4 * names)
    oneway = np.frombuffer(raw, np.int8, roads, at + 4 * names + roads)
    numbers = read_numbers(raw[at + 4 * names + 2 * roads:])
  except (lzma.LZMAError, struct.error, EOFError) as e:
    raise BadTile("tile can't be read") from e
  if len(numbers) != 4 * roads + 2 * points:
    raise BadTile("tile cut short")
  count, name, forward, backward, latitude, longitude = np.split(numbers, np.cumsum([roads, roads, roads, roads, points]))
  offsets = np.r_[0, np.cumsum(count.astype(np.int64))]
  latitude, longitude = (np.cumsum(unzigzag(v)) * ROUND for v in (latitude, longitude))
  if (not roads or offsets[-1] != points or count.min() < 2 or name.max() >= names or kind.max() > len(ROADS) or
      max(forward.max(), backward.max()) > 4000 or abs(latitude).max() > 90e7 or abs(longitude).max() > 180.1e7):
    raise BadTile("tile makes no sense")
  return Roads((forward / 100).astype(np.float32), (backward / 100).astype(np.float32), oneway, kind, name_list[name.astype(np.int64)].astype(np.int32),
               offsets, latitude.astype(np.int32), longitude.astype(np.int32))


def join(parts: list[Roads]) -> Roads:
  """The same tile from several extracts. A road over a state's border is whole in both of them, and is kept once."""
  seen = np.empty(0, dtype=np.int64)
  kept = []
  for part in parts:
    assert part.way is not None
    new = ~np.isin(part.way, seen)
    seen = np.union1d(seen, part.way)
    if new.any():
      points = np.repeat(new, np.diff(part.offsets))
      kept.append(replace(part, offsets=np.diff(part.offsets)[new], latitude=part.latitude[points], longitude=part.longitude[points],
                          **{k: getattr(part, k)[new] for k in ('forward', 'backward', 'oneway', 'kind', 'road', 'way')}))
  fields = {k: np.concatenate([getattr(p, k) for p in kept]) for k in Roads.__dataclass_fields__}
  return Roads(**fields | {'offsets': np.r_[0, np.cumsum(fields['offsets'])].astype(np.int64)})


# *** the stop signs and lights of one tile ***

def rounded(values: np.ndarray) -> np.ndarray:
  """As the points of the roads are in a tile: a sign is found by having exactly the place of one."""
  return (values.astype(np.int64) + ROUND // 2) // ROUND * ROUND


def split_signs(signs: Signs) -> dict[Place, Signs]:
  if not len(signs.code):
    return {}
  latitude, longitude = rounded(signs.latitude), rounded(signs.longitude)
  y, x = tile_of(latitude, longitude)
  order = np.lexsort((longitude, latitude, x, y))
  starts = np.r_[0, np.flatnonzero(np.diff(y[order] * 10_000 + x[order])) + 1]
  return {(int(y[order[a]]), int(x[order[a]])): Signs(latitude[order[a:b]], longitude[order[a:b]], signs.code[order[a:b]])
          for a, b in zip(starts, np.r_[starts[1:], len(order)], strict=True)}


def join_signs(parts: list[Signs]) -> Signs:
  """From several extracts. One on a state's border is in both of them. Where they don't agree, nobody knows."""
  known: dict[tuple[int, int], int] = {}
  for part in parts:
    for y, x, code in zip(part.latitude.tolist(), part.longitude.tolist(), part.code.tolist(), strict=True):
      known[y, x] = code if known.get((y, x), code) == code else 0
  rows = sorted((y, x, code) for (y, x), code in known.items() if code)
  return Signs(*(np.array([r[i] for r in rows], dtype=t) for i, t in enumerate((np.int64, np.int64, np.uint8))))


def pack_signs(signs: Signs) -> bytes:
  steps = [zigzag(np.diff(v.astype(np.int64) // ROUND, prepend=0)) for v in (signs.latitude, signs.longitude)]
  raw = [SIGN_HEAD.pack(b'SIG1', len(signs.code)), signs.code.astype(np.uint8).tobytes(), *(write_numbers(n) for n in steps)]
  return lzma.compress(b''.join(raw), format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC32, preset=6)


def unpack_signs(packed: bytes) -> dict[tuple[int, int], int]:
  """{(latitude, longitude) in 1e-7 degrees: code}"""
  try:
    xz = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    raw = xz.decompress(packed, MAX_UNPACKED)
    if not xz.eof or xz.unused_data:
      raise BadTile("tile cut short")
    magic, count = SIGN_HEAD.unpack_from(raw)
    if magic != b'SIG1' or len(raw) < SIGN_HEAD.size + count:
      raise BadTile("not a tile with signs")
    code = np.frombuffer(raw, np.uint8, count, SIGN_HEAD.size)
    numbers = read_numbers(raw[SIGN_HEAD.size + count:])
  except (lzma.LZMAError, struct.error, EOFError) as e:
    raise BadTile("tile can't be read") from e
  if len(numbers) != 2 * count or not np.isin(code, SIGN_CODES).all():
    raise BadTile("tile makes no sense")
  latitude, longitude = (np.cumsum(unzigzag(v)) * ROUND for v in (numbers[:count], numbers[count:]))
  return dict(zip(zip(latitude.tolist(), longitude.tolist(), strict=True), code.tolist(), strict=True))


# *** the file with all of them ***

def write_index(tiles: list[tuple[Place, bytes]]) -> bytes:
  """Of (place, packed tile) in the order they are in the file."""
  rows = np.array([(y, x, len(packed), tile_hash(packed)) for (y, x), packed in tiles], dtype=INDEX_ROW)
  # by column: the numbers pack well next to their own kind
  return MAGIC + lzma.compress(b''.join(rows[k].tobytes() for k in INDEX_ROW.names), check=lzma.CHECK_CRC32)


@dataclass(frozen=True)
class Entry:
  start: int
  size: int
  hash: str


def read_index(data: bytes, begins: int = 0) -> dict[Place, Entry]:
  """data: the first bytes of the file, up to the first tile. begins: where in the file they are."""
  try:
    if not data.startswith(MAGIC):
      raise BadTile("not a map index")
    xz = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    raw = xz.decompress(data[len(MAGIC):], MAX_UNPACKED)
  except lzma.LZMAError as e:
    raise BadTile("map index can't be read") from e
  if not xz.eof or xz.unused_data or not raw or len(raw) % INDEX_ROW.itemsize:
    raise BadTile("map index cut short")
  n, at, columns = len(raw) // INDEX_ROW.itemsize, 0, {}
  for k in INDEX_ROW.names:
    columns[k] = np.frombuffer(raw, INDEX_ROW[k], n, at)
    at += n * INDEX_ROW[k].itemsize
  size = columns['size'].astype(np.int64)
  start = begins + len(data) + np.cumsum(size) - size
  return {(int(y), int(x)): Entry(int(a), int(s), h.tobytes().hex())
          for y, x, a, s, h in zip(columns['y'], columns['x'], start, size, columns['hash'], strict=True)}


# *** on the device ***

@dataclass(frozen=True)
class TileFile:
  name: str
  hash: str               # 'none': there are no roads
  day: str                # of the map it is from, YYYYMMDD


def file_name(place: Place, content: str, day: str, kind: str = ROADS_TILE) -> str:
  return f'{place[0]}_{place[1]}_{content}_{day}.{kind}'


def tiles_in(folder: str, kind: str = ROADS_TILE) -> dict[Place, TileFile]:
  """What is there, by the names alone. Of two of the same place the newer."""
  try:
    names = os.listdir(folder)
  except OSError:
    return {}
  found: dict[Place, TileFile] = {}
  for name in names:
    if (match := NAME.fullmatch(name)) is not None and match[5] == kind:
      place, tile = (int(match[1]), int(match[2])), TileFile(name, match[3], match[4])
      if place not in found or (tile.day, tile.name) > (found[place].day, found[place].name):
        found[place] = tile
  return found


assert MISSING < -180.1e7  # a point that wasn't in the extract is never in a piece
