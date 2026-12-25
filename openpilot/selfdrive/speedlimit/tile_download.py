"""Gets the small speed limit tiles (tiles.py) around the car, also over a phone's hotspot and in a drive.

They are parts of one file that teslaopen's GitHub gives out: openpilot/selfdrive/speedlimit/make_tiles.py makes it every
month. First a note of 1 KB that names the newest file, then the index in front of that file, then only the tiles."""
import hashlib
import json
import os
import re
import time
from collections.abc import Callable
from urllib.parse import urlsplit

import requests

from openpilot.selfdrive.speedlimit.tiles import FORMAT, Entry, Place, file_name, read_index, tile_at, tile_hash, tiles_in

BASE_URL = 'https://github.com/teslaopen/openpilot/releases/download/speed-limit-map/'
NOTE = 'speed-limits.json'
FILE = re.compile(r'speed-limits-us-(\d{8})\.map')
HEADERS = {'User-Agent': 'openpilot-speed-limit-map', 'Accept-Encoding': 'identity'}
TIMEOUT = 20
DAY = 24 * 3600
NOTE_AGE = 7 * DAY         # how often to look for a newer map
NONE_AGE = DAY / 4         # and for the first one, where the server has none
OLD_DAYS = 60              # over a phone a tile is only renewed when it is this old
AROUND_PHONE = 2           # tiles on each side of the one the car is in: at least 50 km north and south, 40 km east and west
AROUND_WIFI = 6            # and at least 160 and 120 km
PHONE_MONTH = 100_000_000  # bytes. Never reached by driving around: it is there for a fault, and for a month of long trips
MAX_NOTE, MAX_INDEX, MAX_TILE = 10_000, 5_000_000, 20_000_000
MAX_SPAN = 4_000_000       # asked for at once
CHUNK = 64 * 1024
LINK_S = 600               # github.com leads each request to another server, by a link that is good for an hour, and refuses many in a row

Say = Callable[[int, int], None]  # bytes so far, of how many


class NotThere(Exception):
  """No small tiles for this place, or none this software can read: a whole state's map is the other way."""


class Damaged(Exception):
  """What came isn't what the index says."""


class PhoneLimit(Exception):
  """Enough of the phone's data used this month."""


def _days(day: str) -> int:
  return int(time.mktime(time.strptime(day, '%Y%m%d')) // DAY)


def _write(path: str, content: bytes) -> None:
  with open(path + '.new', 'wb') as f:
    f.write(content)
    f.flush()
    os.fsync(f.fileno())
  os.replace(path + '.new', path)


class TileDownload:
  def __init__(self, folder: str):
    self.folder = folder
    self.http = requests.Session()
    self.index: dict[Place, Entry] = {}
    self.index_of = ''
    self.done: tuple | None = None
    self._none_until = 0.0
    self._link = ('', '', 0.0)  # file, where github.com led to, until when to go straight there

  # *** the server ***

  def _get(self, name: str, start: int, size: int) -> requests.Response:
    """Asks for a part. An answer with anything else is closed unread: it could be the whole 600 MB."""
    headers = HEADERS | {'Range': f'bytes={start}-{start + size - 1}'}
    linked, link, until = self._link
    if linked == name and time.monotonic() < until:
      response = self.http.get(link, headers=headers, stream=True, timeout=TIMEOUT)
      if response.status_code != 206:  # ask github.com again
        response.close()
        self._link = ('', '', 0.0)
        return self._get(name, start, size)
    else:
      response = self.http.get(BASE_URL + name, headers=headers, stream=True, timeout=TIMEOUT)
    host = urlsplit(response.url)
    trusted = host.scheme == 'https' and host.hostname is not None and (host.hostname == 'github.com' or host.hostname.endswith('.githubusercontent.com'))
    if not trusted or (response.status_code == 200 and int(response.headers.get('Content-Length', 1 << 40)) > size):
      response.close()
      raise Damaged("not the part that was asked for")
    if response.status_code == 404:
      response.close()
      raise FileNotFoundError(name)
    if response.status_code >= 400:
      response.close()
      raise requests.HTTPError(f"{response.status_code} for {name}")
    first = f'bytes {start}-' if response.status_code == 206 else 'bytes 0-'
    if not response.headers.get('Content-Range', 'bytes 0-').startswith(first) or not first.startswith(f'bytes {start}-'):
      response.close()
      raise Damaged("not the part that was asked for")
    if self._link[0] != name and host.hostname != 'github.com':
      self._link = (name, response.url, time.monotonic() + LINK_S)
    return response

  def _read(self, name: str, start: int, size: int, phone: bool, on_chunk: Callable[[bytes], None]) -> None:
    with self._get(name, start, size) as response:
      got = 0
      try:
        for chunk in response.iter_content(CHUNK):
          got += len(chunk)
          if got > size:
            raise Damaged("more than was asked for")
          on_chunk(chunk)
      finally:
        if phone:
          self._count(got)

  def _all(self, name: str, size: int, phone: bool) -> bytes:
    data = bytearray()
    self._read(name, 0, size, phone, data.extend)
    return bytes(data)

  # *** the phone's data this month ***

  def _used(self) -> dict:
    month = time.strftime('%Y%m')
    try:
      with open(os.path.join(self.folder, 'phone.json')) as f:
        used = json.load(f)
      if used['month'] == month:
        return {'month': month, 'bytes': int(used['bytes'])}
    except (OSError, ValueError, KeyError, TypeError):
      pass
    return {'month': month, 'bytes': 0}

  def _count(self, size: int) -> None:
    used = self._used()
    used['bytes'] += size
    _write(os.path.join(self.folder, 'phone.json'), json.dumps(used).encode())

  # *** which map is the newest ***

  def _saved_note(self) -> tuple[dict | None, bool]:
    """(the note, is it time for another look)."""
    path = os.path.join(self.folder, NOTE)
    try:
      with open(path, 'rb') as f:
        note = self._checked(f.read())
      return note, not 0 <= time.time() - os.path.getmtime(path) < NOTE_AGE  # noqa: TID251 - compared across restarts
    except (OSError, NotThere, Damaged):
      return None, True

  @staticmethod
  def _checked(content: bytes) -> dict:
    try:
      note = json.loads(content)
      if note['format'] != FORMAT:
        raise NotThere("made for newer software")
      ok = FILE.fullmatch(note['file']) and 0 < int(note['index_size']) <= MAX_INDEX and re.fullmatch('[0-9a-f]{64}', note['index_sha256'])
    except (ValueError, KeyError, TypeError) as e:
      raise Damaged("note can't be read") from e
    if not ok:
      raise Damaged("note makes no sense")
    return note

  def _newest(self, phone: bool) -> dict:
    try:
      content = self._all(NOTE, MAX_NOTE, phone)
    except FileNotFoundError as e:
      raise NotThere("no small maps on the server") from e
    note = self._checked(content)
    _write(os.path.join(self.folder, NOTE), content)
    return note

  def _load_index(self, note: dict, phone: bool) -> None:
    if self.index_of == note['file']:
      return
    path = os.path.join(self.folder, 'index')

    def good(data: bytes) -> bool:
      return hashlib.sha256(data).hexdigest() == note['index_sha256']
    try:
      with open(path, 'rb') as f:
        data = f.read()
    except OSError:
      data = b''
    if not good(data):
      data = self._all(note['file'], note['index_size'], phone)
      if len(data) < note['index_size']:
        raise requests.ConnectionError("connection broke off")
      if not good(data):
        raise Damaged("index doesn't match")
      _write(path, data)
    self.index, self.index_of = read_index(data), note['file']

  # *** the tiles ***

  def has(self, position: tuple[float, float]) -> str | None:
    """The day of the map at this place, YYYYMMDD, if there is one on the device."""
    tile = tiles_in(self.folder).get(tile_at(*position))
    return tile.day if tile is not None and tile.hash != 'none' else None

  def update(self, position: tuple[float, float], phone: bool, asked: bool = False, say: Say = lambda done, size: None) -> None:
    """Gets what is missing around (longitude, latitude), nearest first. Every tile counts as soon as it is there, so a
    connection that breaks off costs nothing but the tile that was on its way."""
    os.makedirs(self.folder, exist_ok=True)
    note, look = self._saved_note()
    key = (tile_at(*position), phone, note and note['file'])
    if self.done == key and not look and not asked and self.has(position):
      return
    if phone and not asked and self._used()['bytes'] >= PHONE_MONTH:
      raise PhoneLimit
    if time.monotonic() < self._none_until and not asked:
      raise NotThere("no small maps on the server")
    if look or asked or note is None:
      try:
        note = self._newest(phone)
      except NotThere:
        self._none_until = time.monotonic() + NONE_AGE
        raise
    try:
      self._load_index(note, phone)
      self._fill(note, tile_at(*position), phone, asked, say)
    except FileNotFoundError:  # a newer map took its place
      note = self._newest(phone)
      self._load_index(note, phone)
      self._fill(note, tile_at(*position), phone, asked, say)
    self.done = (tile_at(*position), phone, note['file'])

  def _fill(self, note: dict, here: Place, phone: bool, asked: bool, say: Say) -> None:
    day = FILE.fullmatch(note['file'])[1]  # type: ignore[index]
    around = AROUND_PHONE if phone else AROUND_WIFI
    have = tiles_in(self.folder)
    rings: list[list[Place]] = [[] for _ in range(around + 1)]
    for y in range(here[0] - around, here[0] + around + 1):
      for x in range(here[1] - around, here[1] + around + 1):
        entry, tile = self.index.get((y, x)), have.get((y, x))
        content = entry.hash if entry is not None else 'none'
        if tile is not None and tile.hash == content:
          if tile.day != day:
            self._put(have, (y, x), content, day)
        elif entry is None:
          self._put(have, (y, x), 'none', day)
        elif tile is None or asked or not phone or _days(day) - _days(tile.day) >= OLD_DAYS or tile.hash == 'none':
          rings[max(abs(y - here[0]), abs(x - here[1]))].append((y, x))
    spans = [span for ring in ([*rings[0], *rings[1]], *rings[2:]) for span in self._spans(ring)]
    size = sum(self.index[p].size for span in spans for p in span)
    done = 0

    def save(place: Place, packed: bytes) -> None:
      nonlocal done
      self._put(have, place, self.index[place].hash, day, packed)
      done += len(packed)
      say(done, size)
    for span in spans:
      if phone and not asked and self._used()['bytes'] + sum(self.index[p].size for p in span) > PHONE_MONTH:
        raise PhoneLimit
      say(done, size)
      self._tiles(note['file'], span, phone, save)
    if here not in self.index:
      raise NotThere("outside the small maps")

  def _spans(self, places: list[Place]) -> list[list[Place]]:
    """Tiles that follow each other in the file, to ask for together."""
    spans: list[list[Place]] = []
    end = size = 0
    for place in sorted(places, key=lambda p: self.index[p].start):
      entry = self.index[place]
      if spans and entry.start == end and size + entry.size <= MAX_SPAN:
        spans[-1].append(place)
        size += entry.size
      else:
        spans.append([place])
        size = entry.size
      end = entry.start + entry.size
    return spans

  def _tiles(self, name: str, span: list[Place], phone: bool, save: Callable[[Place, bytes], None]) -> None:
    """Each tile is checked and saved as soon as it is whole."""
    entries = [self.index[p] for p in span]
    if any(e.size > MAX_TILE for e in entries):
      raise Damaged("tile too large")
    buffer, at = bytearray(), 0

    def take(chunk: bytes) -> None:
      nonlocal at
      buffer.extend(chunk)
      while at < len(entries) and len(buffer) >= entries[at].size:
        packed = bytes(buffer[:entries[at].size])
        del buffer[:entries[at].size]
        if tile_hash(packed).hex() != entries[at].hash:
          raise Damaged("tile doesn't match")
        save(span[at], packed)
        at += 1
    self._read(name, entries[0].start, sum(e.size for e in entries), phone, take)
    if at < len(entries):
      raise requests.ConnectionError("connection broke off")

  def _put(self, have: dict, place: Place, content: str, day: str, packed: bytes | None = None) -> None:
    """A new tile, or the same one in a newer map: then only its name changes."""
    path = os.path.join(self.folder, file_name(place, content, day))
    old = have.get(place)
    if packed is not None or old is None or old.hash != content:
      _write(path, packed or b'')
    else:
      os.replace(os.path.join(self.folder, old.name), path)
      return
    if old is not None and old.name != os.path.basename(path):
      os.remove(os.path.join(self.folder, old.name))
