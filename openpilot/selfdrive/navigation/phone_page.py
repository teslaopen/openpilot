#!/usr/bin/env python3
"""The page on the comma that a phone opens to send it a place, and the same for the share button in the phone's maps.

What it can do is in ACTIONS and nothing else: search a place, set or end the destination, take the route to it from the phone,
keep a list of places, say what the directions are doing. It imports nothing that reaches the car, the settings, files or a shell.
Guide: docs-nap/navigation.md.

Who gets in:
- Only devices on the Wi-Fi network the comma is on. Never over a SIM card's connection.
- Only a phone that was connected with the code on the comma's screen. It then holds a random key; the comma keeps its hash.
- No other web page: it has to be asked by its own address (against names that are pointed here), from its own page, and the
  key is not sent along from other sites.
The connection itself is not encrypted: a certificate that phones accept needs a public name. The Wi-Fi's password protects it.
"""
import base64
import hashlib
import json
import math
import os
import re
import secrets
import socket
import threading
import time
import urllib.parse
from functools import cache
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import openpilot.cereal.messaging as messaging
from openpilot.common.constants import CV
from openpilot.common.hardware import HARDWARE
from openpilot.common.params import Params
from openpilot.common.realtime import set_core_affinity
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.navigation import send_destination
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.navigation.local_name import LocalName, neighbor
from openpilot.selfdrive.navigation.phone_code import PARAM_ADDRESS, PARAM_CODE, PARAM_PHONES
from openpilot.selfdrive.navigation.phone_route import PARAM_ROUTE, PARAM_ROUTE_ID, BadRoute, read_steps
from openpilot.selfdrive.navigation.route import local_meters

PARAM_PLACES = 'NavPlaces'         # {home, work, saved: [], recent: []}

PORT = 8080
MAX_PHONES = 8
MAX_SAVED, MAX_RECENT = 30, 8
MAX_BODY = 8192
MAX_ROUTE_BODY = 1_500_000  # only for a phone that is connected
MAX_CONNECTIONS = 8
MAX_WRONG = 10
COOKIE = 'phone'
COOKIE_DAYS = 400  # as long as browsers keep one, counted from the last visit
NEAR_KM = 80
SEARCH_BOX = 0.7   # degrees around the car that the search prefers
OLD_NS = 3e9
OFF_ROUTE = 'off route'  # as in navd.py

DEVICES = {'mici': ('comma 4', 'comma-4'), 'tizi': ('comma 3X', 'comma-3x'), 'tici': ('comma 3', 'comma-3')}


class Refused(Exception):
  """Its text is shown on the phone."""
  def __init__(self, text: str, status: int = HTTPStatus.BAD_REQUEST):
    super().__init__(text)
    self.status = status


def digest(secret: str) -> str:
  return hashlib.sha256(secret.encode()).hexdigest()


def link_key(key: str) -> str:
  """What the share button's shortcut holds: made from the phone's key, so it stays the same, and doesn't give that key away."""
  return digest(f'share button {key}')[:43]


def text_of(value, longest: int = 160) -> str:
  if not isinstance(value, str):
    return ''
  return ' '.join(''.join(c if c.isprintable() else ' ' for c in value).split())[:longest]


def read_place(value) -> dict:
  """A place from a phone, with nothing in it but a name, a line and a position."""
  if not isinstance(value, dict):
    raise Refused('That is not a place.')
  latitude, longitude = value.get('latitude'), value.get('longitude')
  if not all(isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in (latitude, longitude)) or \
     abs(latitude) > 90 or abs(longitude) > 180:
    raise Refused('That is not a place.')
  latitude, longitude = float(latitude), float(longitude)
  return {'id': f'{latitude:.5f},{longitude:.5f}', 'name': text_of(value.get('name')) or f'{latitude:.5f}, {longitude:.5f}',
          'detail': text_of(value.get('detail')), 'latitude': latitude, 'longitude': longitude}


def name_result(result: dict) -> dict:
  """One match of OpenStreetMap's search as a name and a short address."""
  address = result.get('address') or {}
  street = ' '.join(filter(None, (address.get('house_number'), address.get('road'))))
  town = next((address[k] for k in ('city', 'town', 'village', 'hamlet', 'municipality', 'suburb', 'county') if address.get(k)), '')
  whole = result.get('display_name') or ''
  name = result.get('name') or street or whole.partition(',')[0]
  detail = ', '.join(dict.fromkeys(part for part in (street, town, address.get('state')) if part and part != name)) or whole
  return read_place({'latitude': float(result['lat']), 'longitude': float(result['lon']), 'name': name, 'detail': detail})


def say_distance(meters: float, metric: bool) -> str:
  if metric:
    return f'{round(meters / 10) * 10} m' if meters < 1000 else f'{meters / 1000:.1f} km' if meters < 100e3 else f'{meters / 1000:.0f} km'
  if meters < 300:
    return f'{round(meters * CV.METER_TO_FOOT / 50) * 50} ft'
  miles = meters * CV.METER_TO_MILE
  return f'{miles:.1f} mi' if miles < 100 else f'{miles:.0f} mi'


def say_minutes(seconds: float) -> str:
  minutes = max(1, round(seconds / 60))
  return f'{minutes} min' if minutes < 60 else f'{minutes // 60} h {minutes % 60} min'


class Navigation:
  """Everything a connected phone can reach."""

  def __init__(self, params=None, sm=None):
    self.params = params if params is not None else Params()
    self.sm = sm if sm is not None else messaging.SubMaster(['navInstruction', 'deviceState', 'gpsLocation', 'gpsLocationExternal'])
    self.device, self.host = DEVICES.get(HARDWARE.get_device_type(), ('comma', 'comma'))
    self._messages = threading.Lock()
    self._changes = threading.Lock()
    self._search = threading.Lock()
    self._searched = float('-inf')
    self._position: tuple[float, float] | None = None
    self._code = None
    self._wrong = 0

  # *** phones ***

  def _phones(self) -> list[dict]:
    phones = (self.params.get(PARAM_PHONES) or {}).get('phones', [])
    return [p for p in phones if isinstance(p, dict)]

  def knows(self, key: str, what: str = 'key') -> bool:
    if not key or len(key) > 100:
      return False
    hashed = digest(key)
    return any(secrets.compare_digest(hashed, p.get(what) or '') for p in self._phones())

  def pair(self, code) -> str:
    """The key for a phone that typed the code on the comma's screen."""
    with self._changes:
      shown = self.params.get(PARAM_CODE)
      if shown is None or time.monotonic() > shown['until']:
        raise Refused('The comma shows no code right now. Open "Connect a phone" in its settings.', HTTPStatus.FORBIDDEN)
      if shown['code'] != self._code:
        self._code, self._wrong = shown['code'], 0
      if self._wrong >= MAX_WRONG:
        raise Refused('Too many wrong tries. Close the code on the comma and open it again for a new one.', HTTPStatus.FORBIDDEN)
      if not isinstance(code, str) or not secrets.compare_digest(code.encode(), shown['code'].encode()):
        self._wrong += 1
        raise Refused('That is not the code on the comma.', HTTPStatus.FORBIDDEN)
      key = secrets.token_urlsafe(32)
      phone = {'key': digest(key), 'link': digest(link_key(key)), 'since': int(time.time())}  # noqa: TID251 - a date
      self.params.put(PARAM_PHONES, {'phones': [*self._phones(), phone][-MAX_PHONES:]}, block=True)
      return key

  def leave(self, key: str):
    with self._changes:
      self.params.put(PARAM_PHONES, {'phones': [p for p in self._phones() if p.get('key') != digest(key)]}, block=True)

  # *** places ***

  def _read_places(self) -> dict:
    stored = self.params.get(PARAM_PLACES) or {}
    return {'home': stored.get('home'), 'work': stored.get('work'), 'saved': stored.get('saved') or [], 'recent': stored.get('recent') or []}

  def places(self) -> dict:
    places = self._read_places()
    kept = {p['id'] for p in (places['home'], places['work'], *places['saved']) if p}
    recent = [p for p in places['recent'] if p['id'] not in kept]
    return {'home': self._far(places['home']), 'work': self._far(places['work']),
            'saved': [self._far(p) for p in places['saved']], 'recent': [self._far(p) for p in recent]}

  def save(self, place, where):
    place = read_place(place)
    with self._changes:
      places = self._read_places()
      if where in ('home', 'work'):
        places[where] = place
      elif where == 'saved':
        places['saved'] = [place, *(p for p in places['saved'] if p['id'] != place['id'])][:MAX_SAVED]
      else:
        raise Refused('That is not a list.')
      self.params.put(PARAM_PLACES, places, block=True)

  def forget(self, place_id, where):
    with self._changes:
      places = self._read_places()
      if where in ('home', 'work'):
        places[where] = None
      else:
        for name in ('saved', 'recent'):
          places[name] = [p for p in places[name] if p['id'] != place_id]
      self.params.put(PARAM_PLACES, places, block=True)

  # *** directions ***

  def go(self, place, plans: bool = False) -> dict:
    """plans: this phone sends the route itself, see route()."""
    place = read_place(place)
    destination = {'latitude': place['latitude'], 'longitude': place['longitude']}
    with self._changes:
      places = self._read_places()
      places['recent'] = [place, *(p for p in places['recent'] if p['id'] != place['id'])][:MAX_RECENT]
      self.params.put(PARAM_PLACES, places, block=True)
      self._forget_route()
      # This order: navd drops a saved destination that isn't the current one
      self.params.put('NavDestination', destination | ({'phone': True} if plans else {}), block=True)
      self.params.put('NavDestinationSaved', destination | {'time': time.time()}, block=True)  # noqa: TID251 - compared across restarts
    return place

  def route(self, place, steps):
    """The way there as the phone worked it out, for the current destination only."""
    place = read_place(place)
    try:
      steps = read_steps(steps)
    except BadRoute as e:
      raise Refused('That is not a route.') from e
    with self._changes:
      current = self.params.get('NavDestination')
      if current is None or read_place(current)['id'] != place['id']:
        raise Refused(f'The {self.device} is going somewhere else.', HTTPStatus.CONFLICT)
      self.params.put(PARAM_ROUTE, {'latitude': current['latitude'], 'longitude': current['longitude'], 'steps': steps}, block=True)
      self.params.put(PARAM_ROUTE_ID, secrets.token_hex(8), block=True)

  def _forget_route(self):
    self.params.remove(PARAM_ROUTE_ID)
    self.params.remove(PARAM_ROUTE)

  def stop(self):
    with self._changes:
      self._forget_route()
      self.params.remove('NavDestination')
      self.params.remove('NavDestinationSaved')

  def _update(self):
    self.sm.update(0)
    source = latest_gps_source(self.sm)
    if source is not None:
      self._position = (self.sm[source].longitude, self.sm[source].latitude)

  def position(self) -> tuple[float, float] | None:
    """(longitude, latitude) of the car, or where it was last."""
    with self._messages:
      self._update()
      if self._position is None:
        last = self.params.get('SpeedLimitMapPosition')
        if last:
          self._position = (last['longitude'], last['latitude'])
        elif data := self.params.get('LastGPSPosition'):
          gps = messaging.log_from_bytes(data).gpsLocationExternal
          self._position = (gps.longitude, gps.latitude)
      return self._position

  def _far(self, place):
    if place is None or self._position is None:
      return place
    meters = math.hypot(*local_meters((place['longitude'], place['latitude']), self._position))
    return place | {'distance': say_distance(meters, self.params.get_bool('IsMetric'))}

  def going(self) -> dict | None:
    destination = self.params.get('NavDestination')
    started = False
    with self._messages:
      self._update()
      sm = self.sm
      now = time.monotonic_ns()
      started = now - sm.logMonoTime['deviceState'] < OLD_NS and sm['deviceState'].started
      fresh = started and sm.valid['navInstruction'] and now - sm.logMonoTime['navInstruction'] < OLD_NS
      instruction = sm['navInstruction'].as_builder().to_dict() if fresh else None
      lost = started and now - sm.logMonoTime['navInstruction'] < OLD_NS and sm['navInstruction'].maneuverType == OFF_ROUTE
    if destination is None and not started:  # the car is off: the next drive goes on to it, see navd
      saved = self.params.get('NavDestinationSaved')
      destination = saved if saved and time.time() - saved['time'] < 4 * 3600 else None  # noqa: TID251 - compared across restarts
    if destination is None:
      return None
    place = read_place(destination)
    places = self._read_places()
    place = next((p for p in (*places['recent'], places['home'], places['work'], *places['saved']) if p and p['id'] == place['id']), place)
    going = {'name': place['name'], 'latitude': place['latitude'], 'longitude': place['longitude'], 'turn': None,
             'route': self.params.get(PARAM_ROUTE_ID) is not None}  # a phone that plans the route sends it again when this is False
    if instruction is None:
      return going | {'state': 'Finding a new route.' if lost else 'Finding the route.' if started else 'The comma has it. Directions start with the car.'}
    metric = self.params.get_bool('IsMetric')
    way = 'there' if instruction['maneuverType'] == 'arrive' else instruction['maneuverModifier']
    going['turn'] = {'way': way, 'text': instruction['maneuverPrimaryText'], 'distance': say_distance(max(0, instruction['maneuverDistance']), metric)}
    return going | {'state': f"{say_minutes(instruction['timeRemaining'])}, {say_distance(max(0, instruction['distanceRemaining']), metric)}"}

  # *** search ***

  def _lookup(self, function, *args, **kwargs):
    """One question at a time and at most one a second to OpenStreetMap's search, as its rules ask."""
    if not self._search.acquire(timeout=15):
      raise Refused('Still busy with the last search. Try again in a moment.', HTTPStatus.SERVICE_UNAVAILABLE)
    try:
      time.sleep(max(0.0, self._searched + 1.1 - time.monotonic()))
      return function(*args, **kwargs)
    except send_destination.PlaceError as e:
      raise Refused(str(e)) from e
    except (OSError, ValueError, KeyError) as e:
      raise Refused("The comma couldn't reach the map search. Does it have internet?", HTTPStatus.BAD_GATEWAY) from e
    finally:
      self._searched = time.monotonic()
      self._search.release()

  def find(self, text) -> dict:
    """The one place a map app shared."""
    latitude, longitude, name = self._lookup(send_destination.find_place, text)
    name, _, detail = name.partition(', ') if send_destination.parse_pair(name) is None else (name, '', '')
    return read_place({'latitude': latitude, 'longitude': longitude, 'name': name, 'detail': detail})

  def search(self, text, language: str = '') -> list[dict]:
    if not isinstance(text, str) or not text.strip():
      raise Refused('Type a place or an address.')
    if re.search(r'https?://', text) or send_destination.parse_pair(text) is not None:
      return [self._far(self.find(text))]
    options = {'limit': 10, 'addressdetails': 1}
    if re.fullmatch(r'[A-Za-z0-9,;=.\- ]{1,100}', language):
      options['accept-language'] = language
    position = self.position()
    if position is not None:
      longitude, latitude = position
      options['viewbox'] = f'{longitude - SEARCH_BOX:.2f},{latitude - SEARCH_BOX:.2f},{longitude + SEARCH_BOX:.2f},{latitude + SEARCH_BOX:.2f}'
    results = self._lookup(send_destination.search_map, ' '.join(text.split())[:200], **options)
    places = list({p['id']: p for p in map(name_result, results)}.values())
    if position is not None:  # near ones first, otherwise in the search's own order
      places.sort(key=lambda p: math.hypot(*local_meters((p['longitude'], p['latitude']), position)) > NEAR_KM * 1000)
    return [self._far(p) for p in places]

  def share(self, text) -> str:
    """For the share button: set what was shared, or "stop". One line to show on the phone."""
    if not isinstance(text, str) or not text.strip():
      return 'Nothing was shared.'
    if text.strip().lower() in ('stop', 'cancel', 'clear'):
      self.stop()
      return 'Directions ended.'
    return f"Sent to the {self.device}: {self.go(self.find(text))['name']}"

  def summary(self) -> str:
    going = self.going()
    return 'No destination.' if going is None else f"{going['name']}. {going['state']}"

  def status(self) -> dict:
    near = self.position()  # for the app's own search
    return {'going': self.going(), 'places': self.places(), 'near': {'longitude': near[0], 'latitude': near[1]} if near else None}


@cache
def icon(host: str) -> bytes:
  """The picture on the phone's Home Screen, one for each comma so that two can be told apart."""
  icons = json.loads(Path(__file__).with_name('phone_icons.json').read_text())
  return base64.b64decode(icons.get(host, icons['comma']))


@cache
def page(device: str, name: str) -> tuple[bytes, str]:
  """The page and the rule that lets only its own script and style run."""
  html = Path(__file__).with_name('phone_page.html').read_text().replace('@DEVICE@', device).replace('@NAME@', name)
  allow = {tag: base64.b64encode(hashlib.sha256(re.search(f'<{tag}>(.*?)</{tag}>', html, re.DOTALL)[1].encode()).digest()).decode()
           for tag in ('script', 'style')}
  rule = f"default-src 'none'; script-src 'sha256-{allow['script']}'; style-src 'sha256-{allow['style']}'; img-src 'self'; " + \
         f"connect-src 'self' http://{name}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
  return html.encode(), rule


class Handler(BaseHTTPRequestHandler):
  server: 'PhonePage'
  timeout = 5  # seconds for the phone to say what it wants

  def version_string(self):
    return 'comma'

  def log_message(self, format, *args):  # noqa: A002 - its name in the parent. Nothing is written down about who asked for what
    pass

  def _send(self, status: int, body: bytes = b'', kind: str = 'application/json', headers: dict | None = None):
    self.send_response(status)
    for name, value in ({'Content-Type': kind, 'Content-Length': str(len(body)), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                         'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin'} | (headers or {})).items():
      self.send_header(name, value)
    self.end_headers()
    if self.command != 'HEAD':
      self.wfile.write(body)

  def _json(self, data: dict, status: int = HTTPStatus.OK, headers: dict | None = None):
    self._send(status, json.dumps(data).encode(), headers=headers)

  def _line(self, text: str, status: int = HTTPStatus.OK):
    self._send(status, text.encode(), 'text/plain; charset=utf-8')

  def _key(self) -> str:
    if key := self.headers.get('X-Phone-Key'):  # from the app: no web page of another site can send this without being asked first
      return key
    try:
      found = SimpleCookie(self.headers.get('Cookie') or '').get(COOKIE)
    except CookieError:
      return ''
    return found.value if found is not None else ''

  def _keep(self, key: str, days: int = COOKIE_DAYS) -> dict:
    return {'Set-Cookie': f'{COOKIE}={key}; Path=/; Max-Age={days * 86400}; HttpOnly; SameSite=Strict'}

  def _asked_by_own_address(self) -> bool:
    return (self.headers.get('Host') or '').lower() in self.server.own_hosts(self.connection)

  def _body(self, longest: int = MAX_BODY) -> str:
    try:
      length = int(self.headers.get('Content-Length') or 0)
    except ValueError:
      length = -1
    if not 0 <= length <= longest:
      raise Refused('Too long.', HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    return self.rfile.read(length).decode(errors='replace')

  def _guard(self, function):
    try:
      if not self._asked_by_own_address():
        raise Refused('Wrong address.', HTTPStatus.MISDIRECTED_REQUEST)
      function(urllib.parse.urlsplit(self.path).path)
    except Refused as e:
      if self.path.startswith('/s/'):
        self._line(str(e), e.status)
      else:
        self._json({'error': str(e)}, e.status)
    except (ConnectionError, TimeoutError):
      self.close_connection = True
    except Exception:
      cloudlog.exception('phone page')
      self._json({'error': 'Something went wrong on the comma.'}, HTTPStatus.INTERNAL_SERVER_ERROR)

  def do_GET(self):
    self._guard(self._get)

  def do_POST(self):
    self._guard(self._post)

  def _get(self, path: str):
    navigation = self.server.navigation
    if path == '/':
      html, rule = page(navigation.device, self.server.name)
      key = self._key()
      self._send(HTTPStatus.OK, html, 'text/html; charset=utf-8',
                 {'Content-Security-Policy': rule, 'X-Frame-Options': 'DENY'} | (self._keep(key) if navigation.knows(key) else {}))
    elif path in ('/icon.png', '/apple-touch-icon.png', '/apple-touch-icon-precomposed.png'):
      self._send(HTTPStatus.OK, icon(navigation.host), 'image/png', {'Cache-Control': 'max-age=86400'})
    elif path == '/hello':  # for anyone on the Wi-Fi: the app looks for commas with it, the page sees whether the fixed name works from this phone
      self._json({'comma': navigation.device, 'name': self.server.name}, headers={'Cross-Origin-Resource-Policy': 'cross-origin'})
    elif path.startswith('/s/'):
      self._shared(path, None)
    elif path == '/api/status':
      if not navigation.knows(self._key()):
        raise Refused('Connect this phone first.', HTTPStatus.UNAUTHORIZED)
      self._json(navigation.status())
    else:
      raise Refused('Not here.', HTTPStatus.NOT_FOUND)

  def _shared(self, path: str, body: str | None):
    navigation = self.server.navigation
    if not navigation.knows(path.removeprefix('/s/'), 'link'):
      raise Refused('The comma does not know this link. Copy it again from its page.', HTTPStatus.FORBIDDEN)
    if body is None:
      return self._line(navigation.summary())
    kind = (self.headers.get('Content-Type') or '').partition(';')[0].strip().lower()
    text = body
    if kind == 'application/json':
      try:
        data = json.loads(body)
      except (ValueError, RecursionError) as e:
        raise Refused('That could not be read.') from e
      text = data.get('place') if isinstance(data, dict) else data
      if isinstance(text, list):  # a map app can share several things at once
        text = '\n'.join(t for t in text if isinstance(t, str))
    elif kind == 'application/x-www-form-urlencoded':
      text = (urllib.parse.parse_qs(body).get('place') or [''])[0]
    self._line(navigation.share(text))

  def _post(self, path: str):
    navigation = self.server.navigation
    body = self._body(MAX_ROUTE_BODY if path == '/api/route' and navigation.knows(self._key()) else MAX_BODY)
    if path.startswith('/s/'):
      return self._shared(path, body)
    # A browser says which page asks, and asks first before another site's page may send JSON, which is never allowed here
    origin = self.headers.get('Origin')
    if (origin is not None and origin.lower() != f"http://{self.headers['Host'].lower()}") or \
       (self.headers.get('Content-Type') or '').partition(';')[0].strip().lower() != 'application/json':
      raise Refused('Only its own page may do that.', HTTPStatus.FORBIDDEN)
    try:
      data = json.loads(body)
    except (ValueError, RecursionError):
      data = None
    if not isinstance(data, dict):
      raise Refused('That could not be read.')
    if path == '/api/pair':
      key = navigation.pair(data.get('code'))
      if data.get('app') is True:  # keeps the key itself, because the comma's address can change. The page never sees its key
        return self._json({'key': key, 'comma': navigation.device, 'name': self.server.name, 'places': navigation.places()})
      return self._json({}, headers=self._keep(key))
    key = self._key()
    if not navigation.knows(key):
      raise Refused('Connect this phone first.', HTTPStatus.UNAUTHORIZED)
    if path == '/api/leave':
      navigation.leave(key)
      return self._json({}, headers=self._keep('', 0))
    if path == '/api/link':
      return self._json({'link': f"http://{self.headers['Host']}/s/{link_key(key)}"})
    action = ACTIONS.get(path.removeprefix('/api/'))
    if action is None or not path.startswith('/api/'):
      raise Refused('Not here.', HTTPStatus.NOT_FOUND)
    self._json(action(navigation, data, self.headers.get('Accept-Language') or ''))


def _search(navigation: Navigation, data: dict, language: str) -> dict:
  return {'results': navigation.search(data.get('text'), language)}


def _go(navigation: Navigation, data: dict, _) -> dict:
  navigation.go(data.get('place'), plans=data.get('plans') is True)
  return navigation.status()


def _route(navigation: Navigation, data: dict, _) -> dict:
  navigation.route(data.get('place'), data.get('steps'))
  return navigation.status()


def _share(navigation: Navigation, data: dict, _) -> dict:
  return {'said': navigation.share(data.get('text'))} | navigation.status()


def _stop(navigation: Navigation, *_) -> dict:
  navigation.stop()
  return navigation.status()


def _save(navigation: Navigation, data: dict, _) -> dict:
  navigation.save(data.get('place'), data.get('as'))
  return {'places': navigation.places()}


def _forget(navigation: Navigation, data: dict, _) -> dict:
  navigation.forget(data.get('id'), data.get('as'))
  return {'places': navigation.places()}


ACTIONS = {'search': _search, 'go': _go, 'route': _route, 'share': _share, 'stop': _stop, 'save': _save, 'forget': _forget}


class PhonePage(ThreadingHTTPServer):
  daemon_threads = True
  address_family = socket.AF_INET6
  request_queue_size = 16

  def __init__(self, navigation: Navigation, port: int = PORT, interface: str | None = None):
    self.navigation = navigation
    self._places = threading.BoundedSemaphore(MAX_CONNECTIONS)
    self.local_name = LocalName(navigation.host, *([interface] if interface else []), on_change=self._moved)
    try:
      super().__init__(('::', port), Handler)
    except OSError:  # no IPv6 on this device
      self.address_family = socket.AF_INET
      super().__init__(('', port), Handler)

  def server_bind(self):
    if self.address_family == socket.AF_INET6:
      self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    super().server_bind()

  @property
  def port(self) -> int:
    return self.server_address[1]

  @property
  def name(self) -> str:
    return f'{self.local_name.name}:{self.port}'

  def _moved(self):
    number = next((n.ip for n in self.local_name.networks if n.version == 4), None)
    if number is None:
      self.navigation.params.remove(PARAM_ADDRESS)
    else:
      self.navigation.params.put(PARAM_ADDRESS, {'number': f'{number}:{self.port}', 'name': self.name}, block=True)

  def own_hosts(self, connection) -> tuple[str, ...]:
    own = connection.getsockname()[0].partition('%')[0].removeprefix('::ffff:')
    return self.name, f'[{own}]:{self.port}' if ':' in own else f'{own}:{self.port}'

  def verify_request(self, request, client_address):
    return neighbor(client_address[0], request.getsockname()[0], self.local_name.networks)

  def process_request(self, request, client_address):
    if not self._places.acquire(blocking=False):
      return self.shutdown_request(request)
    try:
      super().process_request(request, client_address)
    except Exception:
      self._places.release()
      raise

  def process_request_thread(self, request, client_address):
    try:
      super().process_request_thread(request, client_address)
    finally:
      self._places.release()

  def handle_error(self, request, client_address):
    cloudlog.exception('phone page')

  def get_request(self):
    request, address = super().get_request()
    request.settimeout(Handler.timeout)
    return request, address


def main():
  set_core_affinity([0, 1, 2, 3])  # the slow cores, behind everything that drives
  os.nice(10)
  server = PhonePage(Navigation())
  server.local_name.start()
  server.serve_forever(poll_interval=5)


if __name__ == '__main__':
  main()
