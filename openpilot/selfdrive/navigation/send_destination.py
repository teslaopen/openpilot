#!/usr/bin/env python3
"""Set the navigation destination from a phone, over SSH. See docs-maverick/navigation.md for the iPhone Shortcut.

Reads one shared place from standard input: an Apple Maps or Google Maps link, "latitude, longitude", an address,
or "stop". Prints one line for the phone to show.

SSH commands run without openpilot's Python environment, so this uses the standard library only and writes the params
files the way common/params.cc does.
"""
import argparse
import fcntl
import json
import os
import re
import select
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

PARAMS = '/data/params'
CLIENT_NAME = 'openpilot-navd'
SEARCH_URL = 'https://nominatim.openstreetmap.org/search'  # one search for each place sent, well inside its 1 a second
MAP_HOSTS = re.compile(r'(maps\.apple\.com|maps\.apple|maps\.app\.goo\.gl|goo\.gl|((www|maps)\.)?google(\.[a-z]{2,3}){1,2})')
MAX_REDIRECTS = 6
MAX_INPUT = 8192

NUMBER = r'[-+]?\d{1,3}(?:\.\d+)?'
PAIR = re.compile(rf'\s*(?:loc:)?({NUMBER})\s*,\s*({NUMBER})\s*')
PUBLIC_KEY = re.compile(r'(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)) [A-Za-z0-9+/]+={0,3}')


class PlaceError(Exception):
  """Its text is shown on the phone."""


class Params:
  def __init__(self, root=PARAMS):
    self.root = root
    self.directory = os.path.join(root, 'd')

  def get(self, key):
    try:
      with open(os.path.join(self.directory, key)) as f:
        return f.read()
    except FileNotFoundError:
      return None

  def put(self, key, value):
    fd, tmp = tempfile.mkstemp(prefix='.tmp_value_', dir=self.root)
    with os.fdopen(fd, 'w') as f:
      f.write(value)
      f.flush()
      os.fsync(f.fileno())
    self._locked(os.replace, tmp, os.path.join(self.directory, key))

  def remove(self, key):
    if self.get(key) is not None:
      self._locked(os.unlink, os.path.join(self.directory, key))

  def _locked(self, function, *args):
    with open(os.path.join(self.root, '.lock'), 'a') as lock:
      fcntl.flock(lock, fcntl.LOCK_EX)
      function(*args)


class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self, *args, **kwargs):
    return None


def next_url(url):
  """Where a map link redirects to, or None."""
  request = urllib.request.Request(url, headers={'User-Agent': CLIENT_NAME})
  try:
    with urllib.request.build_opener(NoRedirect).open(request, timeout=10):
      return None
  except urllib.error.HTTPError as e:
    location = e.headers.get('Location') if 300 <= e.code < 400 else None
    return urllib.parse.urljoin(url, location) if location else None


def search_map(text, **options):
  """OpenStreetMap's matches, best first, as its address search gives them."""
  query = urllib.parse.urlencode({'q': text, 'format': 'jsonv2', 'limit': 1} | options)
  request = urllib.request.Request(f'{SEARCH_URL}?{query}', headers={'User-Agent': CLIENT_NAME})
  with urllib.request.urlopen(request, timeout=10) as response:
    return json.load(response)


def search_address(text):
  """(latitude, longitude, name) of the best match in OpenStreetMap, or None."""
  results = search_map(text)
  return (float(results[0]['lat']), float(results[0]['lon']), results[0]['display_name']) if results else None


def parse_pair(text):
  match = PAIR.fullmatch(text or '')
  if match is None:
    return None
  latitude, longitude = map(float, match.groups())
  return (latitude, longitude) if abs(latitude) <= 90 and abs(longitude) <= 180 else None


def parse_link(url):
  """((latitude, longitude) or None, name or address or None) of what a full map link says."""
  parts = urllib.parse.urlsplit(url)
  query = {key: values[0] for key, values in urllib.parse.parse_qs(parts.query).items()}
  path = urllib.parse.unquote_plus(parts.path)
  place = re.search(r'/(?:place|search|dir/[^/]*)/([^/@]+)', path)
  name = query.get('name') or query.get('address')
  text = query.get('address')
  position = None
  # The pin itself first. Google's @ and Apple's center are only where the map was looking, so they come last.
  pins = re.findall(rf'!3d({NUMBER})!4d({NUMBER})', path)
  if pins:
    position = parse_pair(','.join(pins[-1]))
  for key in ('coordinate', 'destination', 'daddr', 'q', 'query', 'll'):
    value = query.get(key)
    if value is None:
      continue
    if position is None:
      position = parse_pair(value)
    if text is None and parse_pair(value) is None:
      text = value
  if text is None and place is not None:
    text = place[1]
    if position is None:
      position = parse_pair(text)
  if position is None and text is None:
    view = re.search(rf'/@({NUMBER}),({NUMBER})', path)
    position = parse_pair(','.join(view.groups()) if view else query.get('center'))
  return position, name or text


def find_place(text):
  """(latitude, longitude, name) of what the phone shared."""
  text = text.strip()
  link = re.search(r'https?://[^\s<>"]+', text)
  if link is not None:
    url = link[0]
    for _ in range(MAX_REDIRECTS):
      if MAP_HOSTS.fullmatch((urllib.parse.urlsplit(url).hostname or '').lower()) is None:
        raise PlaceError('That link is not from Apple Maps or Google Maps.')
      position, name = parse_link(url)
      if position is not None:
        return *position, name or f'{position[0]:.5f}, {position[1]:.5f}'
      if name is not None:
        break
      url = next_url(url)
      if url is None:
        raise PlaceError('That link has no place in it. Share the place itself.')
    else:
      raise PlaceError('That link has no place in it. Share the place itself.')
    text = name
  position = parse_pair(text)
  if position is not None:
    return *position, f'{position[0]:.5f}, {position[1]:.5f}'
  text = ' '.join(text.split())
  if not text:
    raise PlaceError('Nothing was shared.')
  # Google puts the business name before the address, and the search often knows only the address
  for query in dict.fromkeys((text, text.partition(',')[2].strip())):
    if query:
      found = search_address(query)
      if found is not None:
        return found
      time.sleep(1)  # the search service allows one request a second
  raise PlaceError(f'No match for "{text[:80]}". Try sharing it from Apple Maps.')


def send(text, params):
  if text.strip().lower() in ('stop', 'cancel', 'clear'):
    params.remove('NavDestination')
    params.remove('NavDestinationSaved')
    return 'Navigation stopped.'
  latitude, longitude, name = find_place(text)
  destination = {'latitude': latitude, 'longitude': longitude}
  # This order: navd drops a saved destination that isn't the current one.
  params.put('NavDestination', json.dumps(destination))
  params.put('NavDestinationSaved', json.dumps(destination | {'time': time.time()}))  # noqa: TID251 - compared across restarts
  message = f'Sent to the comma: {name}'
  if params.get('NavigationEnabled') != '1':
    message += '. Navigation is off: turn it on in Settings, Developer.'
  return message


def add_key(text, params):
  """Let a phone's SSH key send places, and nothing else. The Developer page's key setup replaces all keys, this one too."""
  key = PUBLIC_KEY.search(text)
  if key is None:
    raise PlaceError('That is not an SSH public key. Tap Copy Public Key in the Shortcut again.')
  keys = (params.get('GithubSshKeys') or '').splitlines()
  if any(key[0] in line for line in keys):
    return 'The comma already has that key.'
  script = os.path.abspath(__file__)
  # A terminal stays allowed, in case the phone's SSH client asks for one: it only ever holds this script.
  keys.append(f'no-port-forwarding,no-agent-forwarding,no-X11-forwarding,command="/usr/bin/env python3 {script}" {key[0]} phone-navigation')
  params.put('GithubSshKeys', '\n'.join(filter(None, keys)) + '\n')
  return 'Key added. It can only send places to navigation.'


def read_input(stream, timeout=5):
  """What was piped in, or what was typed as the script on the phone when nothing was piped in."""
  data = b''
  while len(data) < MAX_INPUT and select.select([stream], [], [], timeout)[0]:
    chunk = os.read(stream.fileno(), MAX_INPUT)
    if not chunk:
      break
    data += chunk
  return data.decode(errors='replace').strip() or os.environ.get('SSH_ORIGINAL_COMMAND', '')


def main():
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  parser.add_argument('--add-key', action='store_true', help='read an SSH public key and let it send places, nothing else')
  args = parser.parse_args()
  try:
    print((add_key if args.add_key else send)(read_input(sys.stdin), Params()))
  except PlaceError as e:
    print(e)
  except (OSError, ValueError, KeyError) as e:
    print(f'Not sent, the comma could not look that place up: {type(e).__name__}')


if __name__ == '__main__':
  main()
