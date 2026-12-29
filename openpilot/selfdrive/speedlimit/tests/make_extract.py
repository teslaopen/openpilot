"""Writes small map extracts (.osm.pbf), for the tests."""
import struct
import zlib


def varint(value: int) -> bytes:
  out = bytearray()
  value &= (1 << 64) - 1
  while value >= 0x80:
    out.append(value & 0x7f | 0x80)
    value >>= 7
  return bytes(out) + bytes([value])


def number(field: int, value: int) -> bytes:
  return varint(field << 3) + varint(value)


def data(field: int, value: bytes) -> bytes:
  return varint(field << 3 | 2) + varint(len(value)) + value


def packed(values, deltas=False) -> bytes:
  if deltas:
    values = [b - a for a, b in zip([0, *values], values, strict=False)]
    values = [v << 1 ^ v >> 63 for v in values]  # zigzag
  return b''.join(map(varint, values))


def block(kind: bytes, content: bytes) -> bytes:
  blob = number(2, len(content)) + data(3, zlib.compress(content))
  header = data(1, kind) + number(3, len(blob))
  return struct.pack('>I', len(header)) + header + blob


def extract(roads: list[tuple[dict[str, str], list[tuple[float, float]]]], features=(b'Sort.Type_then_ID',), per_block=50, ways_from=1,
            signs: dict[tuple[float, float], dict[str, str]] | None = None) -> bytes:
  """roads: (tags, [(longitude, latitude), ...]). Equal points are one point, so roads can cross. signs: the tags of points."""
  signs = signs or {}
  ids: dict[tuple[float, float], int] = {}
  for points in [points for _, points in roads] + [list(signs)]:
    for p in points:
      ids.setdefault(p, 1000 + 7 * len(ids))
  out = [block(b'OSMHeader', b''.join(data(4, f) for f in (b'OsmSchema-V0.6', b'DenseNodes')) + b''.join(data(5, f) for f in features))]
  nodes = sorted((i, p) for p, i in ids.items())
  for k in range(0, len(nodes), per_block):
    part = nodes[k:k + per_block]
    dense = (data(1, packed([i for i, _ in part], deltas=True)) + data(8, packed([round(p[1] * 1e7) for _, p in part], deltas=True)) +
             data(9, packed([round(p[0] * 1e7) for _, p in part], deltas=True)))
    strings = [b'', *dict.fromkeys(x.encode() for _, p in part for pair in signs.get(p, {}).items() for x in pair)]
    if len(strings) > 1:
      dense += data(10, packed([n for _, p in part for n in [*(strings.index(x.encode()) for pair in signs.get(p, {}).items() for x in pair), 0]]))
    out.append(block(b'OSMData', data(1, b''.join(data(1, s) for s in strings)) + data(2, data(2, dense))))
  for k in range(0, len(roads), per_block):
    strings = [b'']
    ways = b''
    for n, (tags, points) in enumerate(roads[k:k + per_block]):
      strings += [s for s in dict.fromkeys(x.encode() for pair in tags.items() for x in pair) if s not in strings]
      ways += data(3, number(1, ways_from + k + n) + data(2, packed([strings.index(t.encode()) for t in tags])) +
                   data(3, packed([strings.index(t.encode()) for t in tags.values()])) + data(8, packed([ids[p] for p in points], deltas=True)))
    out.append(block(b'OSMData', data(1, b''.join(data(1, s) for s in strings)) + data(2, ways)))
  out.append(block(b'OSMData', data(1, data(1, b'')) + data(2, data(4, number(1, 5)))))
  return b''.join(out)
