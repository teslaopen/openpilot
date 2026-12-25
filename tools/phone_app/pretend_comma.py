#!/usr/bin/env python3
"""A pretend comma for trying the app and the page on a computer: the real phone_page.py with stand-ins for what only a comma has.

pretend_comma.py <port> <mici|tizi>. The code is always 123456, and every destination leads to a made-up right turn. Needs numpy.
"""
import ipaddress
import sys
import threading
import time
import types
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

  def remove(self, key):
    self.pop(key, None)


params = Params(SpeedLimitMapPosition={'latitude': 37.7749, 'longitude': -122.4194})


class Message(types.SimpleNamespace):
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
params.put('NavPhoneCode', {'code': '123456', 'until': float('inf')})
threading.Thread(target=server.serve_forever, daemon=True).start()
print(f'{server.navigation.device} on 127.0.0.1:{server.port}, code 123456', flush=True)
while True:
  time.sleep(60)
