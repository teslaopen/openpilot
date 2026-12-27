"""A route that a phone worked out: checked by phone_page.py, taken by navd.py. It only ever becomes directions on the screen.

It has the steps of OpenStreetMap's route server as the phone got them, with the lines still packed."""
import math

from openpilot.selfdrive.navigation.osm import decode_polyline

PARAM_ROUTE = 'NavPhoneRoute'       # {latitude, longitude, steps}
PARAM_ROUTE_ID = 'NavPhoneRouteId'  # written after the route, so a small look each second tells whether there is a new one

MAX_STEPS = 2000
MAX_POINTS = 200_000
MAX_BANNERS = 8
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
  return read


def unpack_steps(steps: list[dict]) -> list[dict]:
  """As navd wants them."""
  return [step | {'geometry': {'coordinates': decode_polyline(step['geometry'])}} for step in steps]
