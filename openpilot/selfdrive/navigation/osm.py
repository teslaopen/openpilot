"""Routes made from OpenStreetMap data, for a device without comma prime.

They come from the Valhalla server that FOSSGIS runs for the public. Its rules: at most one request a second, no heavy
use, a client name that says which program asks, and a visible credit to OpenStreetMap. It sees both ends of the route.
"""
import json

import requests

ROUTE_URL = 'https://valhalla1.openstreetmap.de/route'
CLIENT_NAME = 'openpilot-navd'


def decode_polyline(encoded: str, precision: int = 6) -> list[list[float]]:
  """[[longitude, latitude], ...] from Valhalla's encoded line, which holds latitude first."""
  values, value, shift = [], 0, 0
  for char in encoded:
    chunk = ord(char) - 63
    value |= (chunk & 0x1f) << shift
    shift += 5
    if chunk < 0x20:
      values.append(~(value >> 1) if value & 1 else value >> 1)
      value = shift = 0
  points, latitude, longitude = [], 0, 0
  for dlat, dlon in zip(values[::2], values[1::2], strict=True):
    latitude, longitude = latitude + dlat, longitude + dlon
    points.append([longitude / 10**precision, latitude / 10**precision])
  return points


def get_route_steps(start, end, bearing=None, language=None) -> list[dict]:
  """The steps from start to end, both (longitude, latitude), as Mapbox's directions would give them; empty without a route."""
  locations = [{'lon': lon, 'lat': lat} for lon, lat in (start, end)]
  if bearing is not None:
    locations[0] |= {'heading': round(bearing) % 360, 'heading_tolerance': 90}
  query = {'locations': locations, 'costing': 'auto', 'format': 'osrm', 'banner_instructions': True, 'language': language or 'en-US'}
  compact = json.dumps(query, separators=(',', ':'))  # requests writes a space as +, and Valhalla refuses that
  resp = requests.get(ROUTE_URL, params={'json': compact}, headers={'User-Agent': CLIENT_NAME, 'X-Client-Id': CLIENT_NAME}, timeout=10)
  resp.raise_for_status()
  routes = resp.json()['routes']
  if not routes:
    return []
  return [step | {'geometry': {'coordinates': decode_polyline(step['geometry'])}} for step in routes[0]['legs'][0]['steps']]

