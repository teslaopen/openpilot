"""A route that a phone worked out: checked by phone_page.py, taken by navd.py. It only ever becomes directions on the screen.

It has the steps of OpenStreetMap's route server as the phone got them, with the lines still packed."""
import math

from openpilot.selfdrive.navigation.osm import decode_polyline

PARAM_ROUTE = 'NavPhoneRoute'       # {latitude, longitude, steps}
PARAM_ROUTE_ID = 'NavPhoneRouteId'  # written after the route, so a small look each second tells whether there is a new one

MAX_STEPS = 2000
MAX_POINTS = 200_000
MAX_BANNERS = 8
MAX_JUNCTIONS = 4000  # in one step
MAX_BRANCHES = 16
MAX_LANES = 16
CLASSES = ('motorway',)
MAX_METERS = 20e6


class BadRoute(Exception):
  pass


def _number(value, most: float = MAX_METERS) -> float:
  if not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= most:
    raise BadRoute
  return float(value)


def _words(value) -> str:
  if value is None:
    return ''
  if not isinstance(value, str):
    raise BadRoute
  return ''.join(c if c.isprintable() else ' ' for c in value)[:160]


def _banner(value) -> dict:
  if not isinstance(value, dict) or not isinstance(value.get('primary'), dict):
    raise BadRoute
  banner = {'distanceAlongGeometry': _number(value.get('distanceAlongGeometry')),
            'primary': {key: _words(value['primary'].get(key)) for key in ('text', 'type', 'modifier')}}
  if isinstance(value.get('secondary'), dict):
    banner['secondary'] = {'text': _words(value['secondary'].get('text'))}
  return banner


def _list(value, most: int) -> list:
  if value is None:
    return []
  if not isinstance(value, list) or len(value) > most:
    raise BadRoute
  return value


def _lane(value) -> dict:
  if not isinstance(value, dict):
    raise BadRoute
  return {'indications': [_words(i) for i in _list(value.get('indications'), MAX_BRANCHES)], 'valid_indication': _words(value.get('valid_indication')),
          'valid': value.get('valid') is True, 'active': value.get('active') is True}


def _junction(value) -> dict:
  if not isinstance(value, dict):
    raise BadRoute
  bearings, entry = _list(value.get('bearings'), MAX_BRANCHES), _list(value.get('entry'), MAX_BRANCHES)
  location, out = _list(value.get('location'), 2), value.get('out')
  if len(location) != 2 or any(isinstance(x, bool) or not isinstance(x, int | float) or not abs(x) <= 180 for x in location) or \
     not (out is None or (isinstance(out, int) and not isinstance(out, bool) and 0 <= out < len(bearings))):
    raise BadRoute
  junction = {'location': [float(x) for x in location], 'bearings': [_number(b, 360) for b in bearings], 'entry': [e is True for e in entry],
              'classes': [c for c in _list(value.get('classes'), MAX_BRANCHES) if c in CLASSES]}
  if out is not None:
    junction['out'] = out
  lanes = [_lane(lane) for lane in _list(value.get('lanes'), MAX_LANES)]
  return junction | ({'lanes': lanes} if lanes else {})


def _junctions(value) -> list[dict]:
  """The first and the last of a step, and those between them where a lane or another road could take the car elsewhere."""
  read = [_junction(junction) for junction in _list(value, MAX_JUNCTIONS)]
  return [j for i, j in enumerate(read) if i in (0, len(read) - 1) or 'lanes' in j or sum(j['entry']) > 1]


def read_steps(steps) -> list[dict]:
  """The steps of a route from a phone, with nothing in them but what the directions need. Raises BadRoute."""
  if not isinstance(steps, list) or not 0 < len(steps) <= MAX_STEPS or not all(isinstance(step, dict) for step in steps):
    raise BadRoute
  read, points = [], 0
  for step in steps:
    line, banners = step.get('geometry'), step.get('bannerInstructions')
    if not isinstance(line, str) or not isinstance(banners, list) or len(banners) > MAX_BANNERS:
      raise BadRoute
    try:
      path = decode_polyline(line)
    except (ValueError, OverflowError) as e:
      raise BadRoute from e
    points += len(path)
    if len(path) < 2 or points > MAX_POINTS or any(abs(longitude) > 180 or abs(latitude) > 90 for longitude, latitude in path):
      raise BadRoute
    read.append({'distance': _number(step.get('distance')), 'duration': _number(step.get('duration')), 'geometry': line,
                 'bannerInstructions': [_banner(banner) for banner in banners]})
    if step.get('intersections') is not None:  # for the lanes (lanes.py), an older app doesn't send them
      read[-1]['intersections'] = _junctions(step['intersections'])
    if isinstance(step.get('maneuver'), dict):
      read[-1]['maneuver'] = {key: _words(step['maneuver'].get(key)) for key in ('type', 'modifier')}
  return read


def unpack_steps(steps: list[dict]) -> list[dict]:
  """As navd wants them."""
  return [step | {'geometry': {'coordinates': decode_polyline(step['geometry'])}} for step in steps]
