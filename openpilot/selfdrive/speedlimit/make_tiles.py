#!/usr/bin/env python3
"""Makes the file with the small speed limit tiles of the whole US (tiles.py). Run every month by
.github/workflows/speed-limit-map.yaml. Needs numpy and curl, not a built openpilot.

  make_tiles.py out/ [--states delaware vermont] [--extracts folder] [--previous speed-limits.json]

One state after the other: download Geofabrik's extract, cut its roads into tiles, delete it. Then the tiles of all states
are put together. A tile on a border has roads from two states or more. Takes about 12 GB of downloads and 10 GB of disk at most."""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
from multiprocessing import Pool

import numpy as np

from openpilot.selfdrive.speedlimit.osm_pbf import Extract, Roads
from openpilot.selfdrive.speedlimit.tiles import FORMAT, SIDE, Place, join, pack, read_index, split, tile_hash, unpack, write_index

SERVER = 'https://download.geofabrik.de'
STATES = 51            # with the District of Columbia. Puerto Rico makes 52
MIN_SHARE = 0.9        # of the roads and limits in the map before: with less, something is wrong and the old one stays
MAX_FILE = 2_000_000_000  # GitHub takes files below 2 GiB
CREDIT = "© OpenStreetMap contributors, Open Database License 1.0, https://www.openstreetmap.org/copyright. Extracts by Geofabrik."


def fetch(url: str, path: str) -> None:
  subprocess.run(['curl', '-fsSL', '--retry', '5', '--retry-delay', '60', '-A', 'openpilot-speed-limit-map', '-o', path, url], check=True)


def us_states(index: dict) -> dict[str, str]:
  """{name: address} of the states' extracts in Geofabrik's index, without the parts of a state and the groups of states."""
  found = {}
  for feature in index['features']:
    match = re.fullmatch(r'us/([a-z-]+)', feature['properties']['id'])
    if match and 'pbf' in feature['properties'].get('urls', {}):
      found[match[1]] = feature['properties']['urls']['pbf']
  return found


def get_state(name: str, url: str, folder: str) -> str:
  assert url.startswith(SERVER + '/')
  path = os.path.join(folder, name + '.osm.pbf')
  for last in (False, True):
    fetch(url, path)
    fetch(url + '.md5', path + '.md5')
    with open(path + '.md5') as f:
      wanted = f.read().split()[0].lower()
    with open(path, 'rb') as f:
      if hashlib.file_digest(f, 'md5').hexdigest() == wanted:
        return path
    if last:
      raise RuntimeError(f"{name}: the checksum is wrong twice")  # once can be a new file in between
  raise AssertionError


def _save_part(job: tuple[str, Roads]) -> None:
  path, roads = job
  with open(path, 'wb') as f:
    f.write(pack(roads))
  assert roads.way is not None
  np.save(path + '.npy', roads.way)


def cut_state(name: str, path: str, work: str, pool) -> int:
  with Extract(path) as extract:
    roads = extract.roads(needs_unit=True)
  parts = split(roads)
  jobs = []
  for (y, x), part in parts.items():
    folder = os.path.join(work, f'{y}_{x}')
    os.makedirs(folder, exist_ok=True)
    jobs.append((os.path.join(folder, name), part))
  for _ in pool.imap_unordered(_save_part, jobs, 16):
    pass
  return len(roads.kind)


def finish_tile(folder: str) -> tuple[Place, bytes, int, int]:
  y, x = map(int, os.path.basename(folder).split('_'))
  names = sorted(n for n in os.listdir(folder) if not n.endswith('.npy'))
  parts = []
  for name in names:
    with open(os.path.join(folder, name), 'rb') as f:
      packed = f.read()
    parts.append(packed)
  if len(parts) > 1:
    several = []
    for name, part in zip(names, parts, strict=True):
      roads = unpack(part)
      roads.way = np.load(os.path.join(folder, name + '.npy'))
      several.append(roads)
    packed = pack(join(several))
  roads = unpack(packed)  # also the check that a comma can read it
  return (y, x), packed, len(roads.kind), int(((roads.forward > 0) | (roads.backward > 0)).sum())


def write_file(tiles: list[tuple[Place, bytes]], out: str, name: str) -> dict:
  tiles = sorted(tiles, key=lambda t: t[0])
  index = write_index(tiles)
  path = os.path.join(out, name)
  with open(path, 'wb') as f:
    f.write(index)
    for _, packed in tiles:
      f.write(packed)
  size = os.path.getsize(path)
  if size > MAX_FILE:
    raise RuntimeError("the file is too large for GitHub")
  # read back as a comma does
  with open(path, 'rb') as f:
    entries = read_index(f.read(len(index)))
    for entry in entries.values():
      f.seek(entry.start)
      if tile_hash(f.read(entry.size)).hex() != entry.hash:
        raise RuntimeError("the file isn't what was written")
  if len(entries) != len(tiles):
    raise RuntimeError("the file isn't what was written")
  return {'format': FORMAT, 'file': name, 'size': size, 'index_size': len(index), 'index_sha256': hashlib.sha256(index).hexdigest(),
          'tiles': len(tiles), 'tile_degrees': SIDE / 100}


def check_against(previous: dict, note: dict) -> None:
  for key in ('tiles', 'roads', 'roads_with_limit'):
    if note[key] < MIN_SHARE * previous[key]:
      raise RuntimeError(f"only {note[key]} {key}, the map before had {previous[key]}")


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  parser.add_argument('out')
  parser.add_argument('--states', nargs='*', help="only these, for a try")
  parser.add_argument('--extracts', help="a folder with NAME.osm.pbf files, in place of the download")
  parser.add_argument('--previous', help="the note of the map before, to compare with")
  args = parser.parse_args()
  work = os.path.join(args.out, 'work')
  shutil.rmtree(work, ignore_errors=True)
  os.makedirs(work)
  if args.extracts:
    states = {n.removesuffix('.osm.pbf'): '' for n in sorted(os.listdir(args.extracts)) if n.endswith('.osm.pbf')}
  else:
    fetch(SERVER + '/index-v1.json', os.path.join(work, 'index.json'))
    with open(os.path.join(work, 'index.json')) as f:
      states = us_states(json.load(f))
    if len(states) < STATES:
      raise RuntimeError(f"only {len(states)} states in Geofabrik's index")
  if args.states:
    states = {n: states[n] for n in args.states}

  cut = os.path.join(work, 'tiles')
  os.makedirs(cut)
  with Pool() as pool:
    for name, url in states.items():
      path = get_state(name, url, work) if url else os.path.join(args.extracts, name + '.osm.pbf')
      print(f"{name}: {os.path.getsize(path) / 1e6:.0f} MB, {cut_state(name, path, cut, pool)} roads", flush=True)
      if url:
        os.remove(path)
    done = list(pool.imap_unordered(finish_tile, [os.path.join(cut, n) for n in os.listdir(cut)], 16))
  today = datetime.datetime.now(datetime.UTC).strftime('%Y%m%d')
  note = write_file([(place, packed) for place, packed, *_ in done], args.out, f'speed-limits-us-{today}.map')
  note |= {'roads': sum(d[2] for d in done), 'roads_with_limit': sum(d[3] for d in done), 'credit': CREDIT}
  if args.previous and os.path.exists(args.previous):
    with open(args.previous) as f:
      check_against(json.load(f), note)
  with open(os.path.join(args.out, 'speed-limits.json'), 'w') as f:
    json.dump(note, f, indent=1, ensure_ascii=False)
  shutil.rmtree(work)
  print(json.dumps(note, indent=1, ensure_ascii=False))


if __name__ == '__main__':
  main()
