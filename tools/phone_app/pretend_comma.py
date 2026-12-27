#!/usr/bin/env python3
"""A pretend comma for trying the app and the page on a computer: the real phone_page.py with stand-ins for what only a comma has.

pretend_comma.py <port> <mici|tizi>. The code is always 123456, and every destination leads to a made-up right turn. It also stands in
for the route server, at <port> + 10: one corner, wherever you go. Needs numpy.
"""
import http.server
import ipaddress
import json
import sys
import threading
import time
import types
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
port, kind = int(sys.argv[1]), sys.argv[2]


def stand_in(name, **contents):
  sys.modules[name] = types.ModuleType(name)
  sys.modules[name].__dict__.update(contents)


class Params(dict):
  def get(self, key, *_):
    return super().get(key)

  def get_bool(self, key):
    return bool(self.get(key))

  def put(self, key, value, block=False):
    self[key] = value
    if key == 'NavPhoneRoute':
      print(f"{kind}: a route from the phone, {value['steps'][0]['distance']:.0f} m to the first corner", flush=True)

  def remove(self, key):
    self.pop(key, None)


params = Params(SpeedLimitMapPosition={'latitude': 37.7749, 'longitude': -122.4194})


class Message(types.SimpleNamespace):
  maneuverType = 'turn'

  def as_builder(self):
    return self

  def to_dict(self):
    return {'maneuverType': 'turn', 'maneuverModifier': 'right', 'maneuverPrimaryText': 'Turn right onto Oak Street', 'maneuverDistance': 640,
            'timeRemaining': 738, 'distanceRemaining': 6920}


class SubMaster:
  def __init__(self, _):
    pass

  def update(self, _):
    pass

  def __getitem__(self, _):
    return Message(started=True)

  valid = property(lambda self: {'navInstruction': params.get('NavDestination') is not None, 'gpsLocation': False, 'gpsLocationExternal': False})
  logMonoTime = property(lambda self: dict.fromkeys(('deviceState', 'navInstruction'), time.monotonic_ns()))


stand_in('openpilot.cereal', messaging=None)
stand_in('openpilot.cereal.messaging', SubMaster=SubMaster)
sys.modules['openpilot.cereal'].messaging = sys.modules['openpilot.cereal.messaging']
stand_in('openpilot.common.hardware', HARDWARE=types.SimpleNamespace(get_device_type=lambda: kind))
stand_in('openpilot.common.params', Params=lambda: params)
stand_in('openpilot.common.realtime', set_core_affinity=None)
stand_in('openpilot.common.swaglog', cloudlog=types.SimpleNamespace(exception=lambda *_: __import__('traceback').print_exc()))

from openpilot.selfdrive.navigation import local_name, phone_page

local_name.own_networks = lambda *_: [ipaddress.ip_interface('127.0.0.1/8'), ipaddress.ip_interface('::1/128')]
server = phone_page.PhonePage(phone_page.Navigation(), port)


class Routes(http.server.BaseHTTPRequestHandler):
  def do_GET(self):
    places = json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)['json'][0])['locations']
    start, end = ((p['lat'], p['lon']) for p in places)
    corner = start[0], end[1]
    steps = [step(start, corner, 'turn', 'Oak Street'), step(corner, end, 'arrive', 'You have arrived'), step(end, end, None, '')]
    body = json.dumps({'code': 'Ok', 'routes': [{'legs': [{'steps': steps}]}]}).encode()
    self.send_response(200)
    self.send_header('Content-Length', str(len(body)))
    self.end_headers()
    self.wfile.write(body)

  def log_message(self, *_):
    pass


def step(a, b, turn, text):
  meters = 111195 * (abs(a[0] - b[0]) + .79 * abs(a[1] - b[1]))
  banners = [{'distanceAlongGeometry': meters, 'primary': {'text': text, 'type': turn, 'modifier': 'right'}}] if turn else []
  numbers = [round(1e6 * v) for v in (*a, b[0] - a[0], b[1] - a[1])]
  return {'distance': meters, 'duration': meters / 15, 'geometry': ''.join(map(pack, numbers)), 'bannerInstructions': banners}


def pack(number):
  value, packed = ~(number << 1) if number < 0 else number << 1, ''
  while value >= 0x20:
    packed += chr((value & 0x1f | 0x20) + 63)
    value >>= 5
  return packed + chr(value + 63)


threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', port + 10), Routes).serve_forever, daemon=True).start()
params.put('NavPhoneCode', {'code': '123456', 'until': float('inf')})
threading.Thread(target=server.serve_forever, daemon=True).start()
print(f'{server.navigation.device} on 127.0.0.1:{server.port}, code 123456', flush=True)
while True:
  time.sleep(60)
