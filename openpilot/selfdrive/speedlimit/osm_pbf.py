"""Reads the roads out of an OpenStreetMap extract (.osm.pbf), in plain Python and numpy.

The format is protobuf in compressed blocks: https://wiki.openstreetmap.org/wiki/PBF_Format. A state is a few hundred
megabytes, nearly all of it buildings and points nobody drives on, so nothing is kept but the roads. The extracts are
sorted (points, then ways, then relations): ways are read first, then only the points that they use.
"""
import os
import re
import struct
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np

MPH_TO_MS = 0.44704
KPH_TO_MS = 1 / 3.6
MIN_LIMIT = 4.9 * MPH_TO_MS
MAX_LIMIT = 85.1 * MPH_TO_MS
MIN_POINTS_FOUND = 0.98  # ways are complete in the extracts used here, also at the border
MAX_BLOB_HEADER, MAX_BLOB = 64 * 1024, 32 * 1024 * 1024  # the format's own limits

# Roads a car drives through on. Without the ones that have no limit tagged, the car would be matched to the next road over.
ROADS = {b: i + 1 for i, b in enumerate((
  b'motorway', b'trunk', b'primary', b'secondary', b'tertiary', b'unclassified', b'residential', b'living_street',
  b'motorway_link', b'trunk_link', b'primary_link', b'secondary_link', b'tertiary_link', b'road'))}
MOTORWAY = ROADS[b'motorway']
KEYS = (b'highway', b'maxspeed', b'maxspeed:forward', b'maxspeed:backward', b'oneway', b'junction', b'ref', b'name', b'area')


# Stop signs and traffic lights are points of a road. Which way they are for: one bit for traffic along the way's own direction, one against it
STOP, LIGHT, ALONG, AGAINST = 1, 2, 4, 8
SIGNS = {b'stop': STOP, b'traffic_signals': LIGHT}
SIGN_KEYS = (b'highway', b'direction', b'traffic_signals:direction', b'stop', b'traffic_signals')
FACING = {b'forward': ALONG, b'backward': AGAINST, b'both': ALONG | AGAINST}
NOT_AT_A_CROSSING = (b'ramp_meter', b'blinker', b'flashing', b'emergency', b'level_crossing')  # dark, or yellow, nearly all of the time
SIGN_BEFORE = 60.0          # m, a stop sign stands nearer than this to its crossing
CLEARLY_NEARER = 2.0        # times


class BadExtract(Exception):
  pass


@dataclass
class Signs:
  latitude: np.ndarray   # 1e-7 degrees, exactly those of a point of a road
  longitude: np.ndarray
  code: np.ndarray       # STOP or LIGHT, with ALONG and AGAINST


@dataclass
class Roads:
  forward: np.ndarray    # m/s along the way's own direction, 0 = not known
  backward: np.ndarray
  oneway: np.ndarray     # 1 = only along it, -1 = only against it, 0 = both
  kind: np.ndarray       # ROADS
  road: np.ndarray       # the same number for every piece of the same named road, 0 = no name
  offsets: np.ndarray    # way i has points offsets[i]:offsets[i + 1]
  latitude: np.ndarray   # 1e-7 degrees
  longitude: np.ndarray
  way: np.ndarray | None = None  # OpenStreetMap's own number of each way, to know one that is in two extracts


def parse_maxspeed(tag: bytes | None, needs_unit: bool) -> float:
  """m/s, or 0 for anything that is not plainly one speed.

  A bare number means km/h, but in the US it is nearly always a forgotten "mph": 55 would be read as 34 mph. With
  needs_unit those count as not known."""
  match = re.fullmatch(rb'\s*(\d{1,3}(?:\.\d+)?)\s*(mph|km/h|kmh|kph)?\s*', tag or b'')
  if match is None or (needs_unit and match[2] is None):
    return 0.0
  speed = float(match[1]) * (MPH_TO_MS if match[2] == b'mph' else KPH_TO_MS)
  return speed if MIN_LIMIT <= speed <= MAX_LIMIT else 0.0


def _varint(buf: bytes, i: int) -> tuple[int, int]:
  value = buf[i]
  i += 1
  if value < 0x80:
    return value, i
  value &= 0x7f
  shift = 7
  while True:
    byte = buf[i]
    i += 1
    value |= (byte & 0x7f) << shift
    if byte < 0x80:
      return value, i
    shift += 7
    if shift > 63:
      raise BadExtract("number too long")


def _fields(buf: bytes, i: int = 0, end: int | None = None) -> Iterator[tuple[int, int, int]]:
  """(field, value or start, end) of a protobuf message; a plain number has end -1."""
  end = len(buf) if end is None else end
  while i < end:
    tag, i = _varint(buf, i)
    kind = tag & 7
    if kind == 0:
      value, i = _varint(buf, i)
      yield tag >> 3, value, -1
    elif kind == 2:
      size, i = _varint(buf, i)
      if i + size > end:
        raise BadExtract("field runs past its message")
      yield tag >> 3, i, i + size
      i += size
    elif kind in (1, 5):
      i += 8 if kind == 1 else 4
    else:
      raise BadExtract("unknown field type")


def read_numbers(buf: bytes) -> np.ndarray:
  """A packed list of varints."""
  raw = np.frombuffer(buf, dtype=np.uint8)
  ends = np.flatnonzero(raw < 0x80)
  if not len(ends):
    return np.empty(0, dtype=np.uint64)
  starts = np.r_[0, ends[:-1] + 1]
  sizes = ends - starts + 1
  values = (raw[starts] & 0x7f).astype(np.uint64)
  for k in range(1, int(sizes.max())):
    more = np.flatnonzero(sizes > k)
    values[more] |= (raw[starts[more] + k] & np.uint64(0x7f)) << np.uint64(7 * k)
  return values


def write_numbers(values: np.ndarray) -> bytes:
  """The other way round, for numbers below 2^63."""
  values = values.astype(np.uint64)
  sizes = np.ones(len(values), dtype=np.int64)
  for k in range(1, 9):
    sizes += values >= np.uint64(1) << np.uint64(7 * k)
  starts = np.cumsum(sizes) - sizes
  out = np.empty(int(sizes.sum()), dtype=np.uint8)
  for k in range(int(sizes.max(initial=0))):
    more = np.flatnonzero(sizes > k)
    out[starts[more] + k] = (values[more] >> np.uint64(7 * k)) & np.uint64(0x7f) | np.where(sizes[more] > k + 1, np.uint64(0x80), np.uint64(0))
  return out.tobytes()


def zigzag(values: np.ndarray) -> np.ndarray:
  return values << 1 ^ values >> 63


def unzigzag(values: np.ndarray) -> np.ndarray:
  return (values >> np.uint64(1)).astype(np.int64) ^ -(values & np.uint64(1)).astype(np.int64)


def _unpack_refs(ways: list[bytes]) -> tuple[np.ndarray, np.ndarray]:
  """(points in each way, the points' numbers), all ways at once: each way's list is a first number and then the steps from it."""
  buf = b''.join(ways)
  first_byte = np.r_[0, np.cumsum([len(w) for w in ways])[:-1]]
  counts = np.add.reduceat((np.frombuffer(buf, dtype=np.uint8) < 0x80).astype(np.int64), first_byte)
  running = np.cumsum(unzigzag(read_numbers(buf)))
  before = np.r_[0, running][np.r_[0, np.cumsum(counts)[:-1]]]
  return counts, running - np.repeat(before, counts)


def stop_faces(point: int, where: np.ndarray, offsets: np.ndarray, places: np.ndarray, latitude: np.ndarray, longitude: np.ndarray,
               crossing: np.ndarray) -> int:
  """Which way a stop sign is for where the map doesn't say: for the traffic that comes to the nearest crossing. 0 where that isn't plain.
  places: where the point is in where, the list of all ways' points."""
  if len(places) != 1:
    return 0
  at = int(places[0])
  way = int(np.searchsorted(offsets, at, side='right')) - 1

  def ahead(step: int) -> float:
    meters, i = 0.0, at
    while offsets[way] <= i + step < offsets[way + 1] and meters < SIGN_BEFORE * CLEARLY_NEARER:
      a, b = where[i], where[i + step]
      north, east = float(latitude[b]) - float(latitude[a]), (float(longitude[b]) - float(longitude[a])) * np.cos(np.radians(latitude[a] * 1e-7))
      meters += float(np.hypot(north, east)) * 0.0111195
      i += step
      if crossing[where[i]]:
        return meters
    return np.inf
  along, against = ahead(1), ahead(-1)
  if min(along, against) > SIGN_BEFORE or max(along, against) < CLEARLY_NEARER * min(along, against):
    return 0
  return ALONG if along < against else AGAINST


class Extract:
  def __init__(self, path: str, progress: Callable[[float], None] = lambda share: None):
    self.progress = progress
    self.signs: Signs | None = None  # filled by roads(), where it is asked for
    self.f = open(path, 'rb')
    try:
      self.blobs = self._index(os.path.getsize(path))
      self._check_header()
    except BaseException:
      self.f.close()
      raise

  def __enter__(self):
    return self

  def __exit__(self, *_):
    self.f.close()

  def _index(self, size: int) -> list[tuple[bytes, int, int]]:
    """(type, where, bytes) of every block, without reading them."""
    blobs, at = [], 0
    while at < size:
      self.f.seek(at)
      raw = self.f.read(4)
      length = struct.unpack('>I', raw)[0] if len(raw) == 4 else 0
      if not 0 < length <= MAX_BLOB_HEADER:
        raise BadExtract("not a map extract")
      header = self.f.read(length)
      kind, blob_size = b'', 0
      for field, a, b in _fields(header):
        if field == 1:
          kind = header[a:b]
        elif field == 3:
          blob_size = a
      if not 0 < blob_size <= MAX_BLOB or at + 4 + length + blob_size > size:
        raise BadExtract("extract is cut short")
      blobs.append((kind, at + 4 + length, blob_size))
      at += 4 + length + blob_size
    return blobs

  def _read(self, i: int) -> bytes:
    _, at, size = self.blobs[i]
    self.f.seek(at)
    blob = self.f.read(size)
    for field, a, b in _fields(blob):
      if field == 1:
        return blob[a:b]
      if field == 3:
        inflate = zlib.decompressobj()
        data = inflate.decompress(blob[a:b], MAX_BLOB)
        if not inflate.eof:
          raise BadExtract("block too large")
        return data
    raise BadExtract("block packed in a way this can't read")

  def _check_header(self):
    if len(self.blobs) < 2 or self.blobs[0][0] != b'OSMHeader':
      raise BadExtract("not a map extract")
    header = self._read(0)
    features = {header[a:b] for field, a, b in _fields(header) if field in (4, 5) and b >= 0}
    if b'Sort.Type_then_ID' not in features:
      raise BadExtract("extract is not sorted")
    if b'HistoricalInformation' in features:
      raise BadExtract("extract holds old versions")

  def _holds(self, i: int) -> int:
    """1 points, 2 packed points, 3 ways, 4 relations."""
    data = self._read(i)
    for field, a, b in _fields(data):
      if field == 2:
        for kind, *_ in _fields(data, a, b):
          return kind
    return 0

  def _first(self, kind: int, low: int = 1) -> int:
    high = len(self.blobs)
    while low < high:
      middle = (low + high) // 2
      if self._holds(middle) < kind:
        low = middle + 1
      else:
        high = middle
    return low

  def roads(self, needs_unit: bool, signs: bool = False) -> Roads:
    first_way = self._first(3)
    first_relation = self._first(4, first_way)
    forward, backward, oneway, kind, road, way, counts, refs = [], [], [], [], [], [], [], []
    for i in range(first_way, first_relation):
      packed = []
      for number, tags, way_refs in self._ways(self._read(i)):
        if len(way_refs) < 2 or tags.get(b'area') == b'yes':
          continue
        packed.append(way_refs)
        way.append(number)
        both = parse_maxspeed(tags.get(b'maxspeed'), needs_unit)
        forward.append(parse_maxspeed(tags[b'maxspeed:forward'], needs_unit) if b'maxspeed:forward' in tags else both)
        backward.append(parse_maxspeed(tags[b'maxspeed:backward'], needs_unit) if b'maxspeed:backward' in tags else both)
        kind.append(ROADS[tags[b'highway']])
        one = tags.get(b'oneway')
        implied = one is None and (kind[-1] == MOTORWAY or tags.get(b'junction') in (b'roundabout', b'circular'))
        oneway.append(-1 if one == b'-1' else 1 if implied or one in (b'yes', b'true', b'1') else 0)
        name = tags.get(b'ref') or tags.get(b'name')
        road.append(zlib.crc32(name) & 0x7fffffff if name else 0)
      if packed:
        sizes, points = _unpack_refs(packed)
        counts.append(sizes)
        refs.append(points)
      self.progress(0.4 * (i + 1 - first_way) / (first_relation - first_way))
    if not refs:
      raise BadExtract("no roads in the extract")

    refs = np.concatenate(refs)
    needed, where = np.unique(refs, return_inverse=True)
    del refs
    latitude, longitude, found, tagged = self._points(needed, first_way, signs)
    if found < MIN_POINTS_FOUND * len(needed):
      raise BadExtract("points missing from the extract")
    offsets = np.r_[0, np.cumsum(np.concatenate(counts))].astype(np.int64)
    if signs:
      self.signs = self._facing(tagged, where, offsets, latitude, longitude)
    return Roads(np.array(forward, np.float32), np.array(backward, np.float32), np.array(oneway, np.int8), np.array(kind, np.uint8),
                 np.array(road, np.int32), offsets, latitude[where], longitude[where], np.array(way, np.int64))

  @staticmethod
  def _facing(tagged: list[tuple[int, dict[bytes, bytes]]], where: np.ndarray, offsets: np.ndarray, latitude: np.ndarray, longitude: np.ndarray) -> Signs:
    """tagged: (which point, its tags). A sign that could be for either road of a crossing is left out: it would stop the car on the wrong one."""
    arms = np.full(len(where), 2, dtype=np.int64)
    arms[offsets[:-1]] = arms[offsets[1:] - 1] = 1
    crossing = np.bincount(where, weights=arms, minlength=len(latitude)) >= 3
    points = np.array([p for p, _ in tagged], dtype=np.int64)
    uses = np.flatnonzero(np.isin(where, points))
    uses = uses[np.argsort(where[uses], kind='stable')]
    first = np.searchsorted(where[uses], points)
    last = np.searchsorted(where[uses], points, side='right')
    code = np.zeros(len(points), dtype=np.uint8)
    for k, (point, tags) in enumerate(tagged):
      if tags[b'highway'] == b'stop':
        if crossing[point]:
          faces = ALONG | AGAINST if tags.get(b'stop') == b'all' else 0
        else:
          faces = FACING.get(tags.get(b'direction', b''), 0)
          if faces not in (ALONG, AGAINST):  # not said, or both, which hardly is so beside a crossing
            faces = stop_faces(point, where, offsets, uses[first[k]:last[k]], latitude, longitude, crossing) or faces
        code[k] = STOP | faces if faces else 0
      elif tags.get(b'traffic_signals') not in NOT_AT_A_CROSSING:
        code[k] = LIGHT | (ALONG | AGAINST if crossing[point] else
                           FACING.get(tags.get(b'traffic_signals:direction') or tags.get(b'direction', b''), ALONG | AGAINST))
    good = code > 0
    return Signs(latitude[points[good]], longitude[points[good]], code[good])

  def _ways(self, data: bytes) -> Iterator[tuple[int, dict[bytes, bytes], bytes]]:
    strings: list[bytes] = []
    groups = []
    for field, a, b in _fields(data):
      if field == 1:
        strings = [data[c:d] for f, c, d in _fields(data, a, b) if f == 1]
      elif field == 2:
        groups.append((a, b))
    keys = {i: s for i, s in enumerate(strings) if s in KEYS}
    highway = next((i for i, s in keys.items() if s == b'highway'), None)
    if highway is None:
      return
    for a, b in groups:
      for field, c, d in _fields(data, a, b):
        if field != 3:
          continue
        number, tag_keys, tag_values, refs = 0, b'', b'', b''
        for f, e, g in _fields(data, c, d):
          if f == 1:
            number = e
          elif f == 2:
            tag_keys = data[e:g]
          elif f == 3:
            tag_values = data[e:g]
          elif f == 8:
            refs = data[e:g]
        if highway < 0x80 and highway not in tag_keys:
          continue  # most ways are buildings: don't unpack them
        ks, vs = self._unpack(tag_keys), self._unpack(tag_values)
        tags = {keys[k]: strings[v] for k, v in zip(ks, vs, strict=True) if k in keys}
        if tags.get(b'highway') in ROADS:
          yield number, tags, refs

  @staticmethod
  def _unpack(buf: bytes) -> list[int]:
    values, i = [], 0
    while i < len(buf):
      value, i = _varint(buf, i)
      values.append(value)
    return values

  @staticmethod
  def _tagged(strings: list[bytes], packed: bytes, start: int, end: int) -> Iterator[tuple[int, dict[bytes, bytes]]]:
    """(which point of the block, its tags) of every stop sign and traffic light."""
    highway, wanted = strings.index(b'highway'), [i for i, s in enumerate(strings) if s in SIGNS]
    numbers = read_numbers(packed[start:end]).astype(np.int64)  # of each point: key, value, key, value, 0
    ends = np.flatnonzero(numbers == 0)
    found = np.flatnonzero((numbers[:-1] == highway) & np.isin(numbers[1:], wanted))
    for i in found:
      point = int(np.searchsorted(ends, i))
      begin = int(ends[point - 1]) + 1 if point else 0
      if (i - begin) % 2 == 0 and point < len(ends):
        tags = numbers[begin:ends[point]].tolist()
        yield point, {strings[k]: strings[v] for k, v in zip(tags[::2], tags[1::2], strict=True) if strings[k] in SIGN_KEYS}

  def _points(self, needed: np.ndarray, first_way: int, signs: bool = False) -> tuple[np.ndarray, np.ndarray, int, list[tuple[int, dict[bytes, bytes]]]]:
    latitude, longitude = (np.full(len(needed), np.iinfo(np.int32).min, dtype=np.int32) for _ in range(2))
    found = 0
    tagged: list[tuple[int, dict[bytes, bytes]]] = []
    for i in range(1, first_way):
      data = self._read(i)
      granularity, offsets, dense = 100, [0, 0], []
      strings: list[bytes] = []
      for field, a, b in _fields(data):
        if field == 1 and signs:
          strings = [data[c:d] for f, c, d in _fields(data, a, b) if f == 1]
        elif field == 2:
          dense += [(c, d) for f, c, d in _fields(data, a, b) if f == 2]
          if any(f == 1 for f, *_ in _fields(data, a, b)):
            raise BadExtract("points not packed")
        elif field == 17:
          granularity = a
        elif field in (19, 20):
          offsets[field - 19] = a - (1 << 64) if a >> 63 else a
      for a, b in dense:
        parts = {f: read_numbers(data[c:d]) for f, c, d in _fields(data, a, b) if f in (1, 8, 9)}
        ids = np.cumsum(unzigzag(parts[1]))
        if not (len(ids) == len(parts[8]) == len(parts[9]) and np.all(ids[1:] > ids[:-1])):
          raise BadExtract("points out of order")
        low, high = np.searchsorted(needed, (ids[0], ids[-1] + 1))
        if low == high:
          continue
        at = np.searchsorted(ids, needed[low:high])
        hit = ids[np.minimum(at, len(ids) - 1)] == needed[low:high]
        for part, offset, out in ((8, offsets[0], latitude), (9, offsets[1], longitude)):
          values = (np.cumsum(unzigzag(parts[part])) * granularity + offset) // 100
          out[low:high][hit] = values[at[hit]]
        found += int(hit.sum())
        tags = next(((c, d) for f, c, d in _fields(data, a, b) if f == 10), None)
        if tags is not None and b'highway' in strings and any(s in strings for s in SIGNS):
          for k, what in self._tagged(strings, data, *tags):
            place = int(np.searchsorted(needed, ids[k]))
            if place < len(needed) and needed[place] == ids[k]:  # not one that is drawn beside the road
              tagged.append((place, what))
      self.progress(0.4 + 0.5 * i / first_way)
    return latitude, longitude, found, tagged
