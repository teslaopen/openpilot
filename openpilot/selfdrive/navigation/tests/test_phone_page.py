"""The phone page: who gets in, what a connected phone can do, and that it is no more than that."""
import base64
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import struct
import threading
import time
import unittest
from unittest.mock import patch

import openpilot.cereal.messaging as messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.navigation import local_name, phone_code, phone_page, send_destination
from openpilot.selfdrive.navigation.local_name import answer, encode_name, neighbor, record, taken_by
from openpilot.selfdrive.navigation.phone_route import PARAM_ROUTE, PARAM_ROUTE_ID
from openpilot.selfdrive.navigation.phone_page import Navigation, PhonePage, Refused, name_result, read_place

FERRY = {'name': 'Ferry Building', 'detail': 'San Francisco', 'latitude': 37.7955, 'longitude': -122.3937}
MATCH = {'lat': '37.7955', 'lon': '-122.3937', 'name': 'Ferry Building', 'display_name': 'Ferry Building, 1, The Embarcadero, San Francisco, United States',
         'address': {'house_number': '1', 'road': 'The Embarcadero', 'city': 'San Francisco', 'state': 'California'}}
STEPS = [{'distance': 835.0, 'duration': 86.0, 'geometry': '__lhkAnbov}D?_kH?owH',
          'bannerInstructions': [{'distanceAlongGeometry': 835.0, 'primary': {'text': 'Cedar Ave', 'type': 'turn', 'modifier': 'left'}}]}]


class TestNetwork(unittest.TestCase):
  def test_only_the_wifi_network(self):
    wifi = [ipaddress.ip_interface(n) for n in ('172.20.10.5/28', 'fe80::1:2/64')]
    for peer, own, allowed in [
      ('172.20.10.1', '172.20.10.5', True),
      ('::ffff:172.20.10.1', '::ffff:172.20.10.5', True),
      ('fe80::99%wlan0', 'fe80::1:2%wlan0', True),
      ('172.20.10.17', '172.20.10.5', False),   # beyond this network
      ('10.40.3.9', '10.40.3.8', False),        # a SIM card's connection, also when both numbers are private
      ('10.40.3.9', '172.20.10.5', False),
      ('2600:1::5', '2600:1::6', False),
      ('127.0.0.1', '127.0.0.1', False),
      ('nonsense', '172.20.10.5', False),
    ]:
      with self.subTest(peer=peer, own=own):
        self.assertEqual(neighbor(peer, own, wifi), allowed)
    self.assertFalse(neighbor('172.20.10.1', '172.20.10.5', []))

  def test_answers_for_one_name(self):
    addresses = [ipaddress.ip_address('172.20.10.5'), ipaddress.ip_address('fe80::1')]
    def ask(name, kind=1, flags=0):
      return struct.pack('!HHHHHH', 7, flags, 1, 0, 0, 0) + encode_name(name) + struct.pack('!HH', kind, 1)
    for kind in (1, 28, 255):
      self.assertEqual(taken_by(answer(ask('Comma-4.local', kind), 'comma-4.local', addresses), 'comma-4.local'), {a.packed for a in addresses})
    for query in (ask('comma-3x.local'), ask('comma-4.local', kind=12), ask('comma-4.local', flags=0x8400)):
      self.assertIsNone(answer(query, 'comma-4.local', addresses))
    plain = answer(ask('comma-4.local'), 'comma-4.local', addresses, legacy=True)
    self.assertEqual(struct.unpack_from('!HHHH', plain), (7, 0x8400, 1, 2))
    self.assertEqual(taken_by(plain, 'comma-4.local'), {a.packed for a in addresses})

  def test_damaged_questions(self):
    good = struct.pack('!HHHHHH', 0, 0, 1, 0, 0, 0) + encode_name('comma-4.local') + struct.pack('!HH', 1, 1)
    loop = good[:12] + b'\xc0\x0c' + good[-4:]
    for query in (b'', good[:5], good[:-3], good[:20], loop):
      with self.subTest(query=query), self.assertRaises((ValueError, IndexError, struct.error)):
        answer(query, 'comma-4.local', [])

  def test_takes_another_name_when_it_is_taken(self):
    name = local_name.LocalName('comma-4', 'lo')
    name.networks = [ipaddress.ip_interface('127.0.0.1/8')]
    other = ipaddress.ip_address('127.0.0.9')

    class Net:
      asked = ''
      def sendto(self, data, _):
        self.asked = local_name.read_name(data, 12)[0]
      def recvfrom(self, _):
        return struct.pack('!HHHHHH', 0, 0x8400, 0, 1, 0, 0) + record('comma-4.local', other), ('127.0.0.9', 5353)
    with patch.object(local_name.select, 'select', side_effect=lambda r, *_: (r, [], [])), \
         patch.object(local_name.time, 'monotonic', side_effect=(i * .1 for i in range(1000)).__next__):
      name._pick_name(Net())
    self.assertEqual(name.name, 'comma-4-2.local')


class TestPlaces(unittest.TestCase):
  def test_reads_only_a_place(self):
    place = read_place(FERRY | {'evil': 1, 'name': ' Ferry\nBuilding\x00 ' + 'x' * 500})
    self.assertEqual(set(place), {'id', 'name', 'detail', 'latitude', 'longitude'})
    self.assertTrue(place['name'].startswith('Ferry Building x'))
    self.assertEqual(len(place['name']), 160)
    for bad in (None, [], 'x', {}, FERRY | {'latitude': '1'}, FERRY | {'latitude': 91}, FERRY | {'longitude': float('nan')},
                FERRY | {'longitude': float('inf')}, FERRY | {'latitude': True}):
      with self.subTest(bad=bad), self.assertRaises(Refused):
        read_place(bad)

  def test_names_of_matches(self):
    self.assertEqual(name_result(MATCH)['detail'], '1 The Embarcadero, San Francisco, California')
    house = name_result(MATCH | {'name': ''})
    self.assertEqual((house['name'], house['detail']), ('1 The Embarcadero', 'San Francisco, California'))
    self.assertEqual(name_result({'lat': '1', 'lon': '2', 'display_name': 'Somewhere, Far'})['name'], 'Somewhere')


class TestPhonePage(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    self.params = Params()
    self.searches = []
    self.enterContext(patch.object(send_destination, 'search_map', self.search))
    self.navigation = Navigation(self.params)
    self.server = PhonePage(self.navigation, 0, 'lo')
    self.addCleanup(self.server.server_close)
    self.addCleanup(self.server.shutdown)
    threading.Thread(target=self.server.serve_forever, args=(.05,), daemon=True).start()
    self.host = f'127.0.0.1:{self.server.port}'

  def search(self, text, **options):
    self.searches.append((text, options))
    return [] if text == 'nowhere' else [MATCH]

  def ask(self, method, path, body=None, headers=None, host=None):
    c = http.client.HTTPConnection('127.0.0.1', self.server.port, timeout=10)
    self.addCleanup(c.close)
    data = body if isinstance(body, bytes | None) else json.dumps(body).encode()
    c.request(method, path, data, {'Host': host or self.host, 'Content-Type': 'application/json'} | (headers or {}))
    r = c.getresponse()
    text = r.read().decode()
    return r.status, json.loads(text) if r.headers['Content-Type'] == 'application/json' else text, r.headers

  def pair(self, **extra):
    return self.ask('POST', '/api/pair', {'code': phone_code.show_code(self.params)} | extra)

  def connected(self):
    return {'Cookie': self.pair()[2]['Set-Cookie'].partition(';')[0]}

  def test_nothing_without_the_code(self):
    for path in ('status', 'search', 'go', 'route', 'share', 'stop', 'save', 'forget', 'link', 'leave'):
      for headers in ({}, {'Cookie': 'phone=x'}, {'Cookie': 'phone='}, {'X-Phone-Key': 'x'}, {'Cookie': 'phone="' + 'x' * 500}):
        with self.subTest(path=path, headers=headers):
          method = 'GET' if path == 'status' else 'POST'
          self.assertEqual(self.ask(method, f'/api/{path}', None if method == 'GET' else {'place': FERRY, 'text': 'stop'}, headers)[0], 401)
    self.assertEqual(self.ask('POST', '/s/x', {'place': 'stop'})[0], 403)
    self.assertIsNone(self.params.get('NavDestination'))
    self.assertEqual(self.searches, [])

  def test_the_code(self):
    self.assertEqual(self.ask('POST', '/api/pair', {'code': '000000'})[0], 403)  # none on the screen
    code = phone_code.show_code(self.params)
    wrong = f'{(int(code) + 1) % 10**6:06}'
    for bad in (wrong, int(code), None, code + '0', ''):
      self.assertEqual(self.ask('POST', '/api/pair', {'code': bad})[0], 403)
    status, answered, headers = self.ask('POST', '/api/pair', {'code': code})
    self.assertEqual((status, answered), (200, {}))  # the page's own script never sees the key
    for part in ('HttpOnly', 'SameSite=Strict', 'Path=/'):
      self.assertIn(part, headers['Set-Cookie'])
    key = headers['Set-Cookie'].partition(';')[0].partition('=')[2]
    self.assertNotIn(key, json.dumps(self.params.get(phone_code.PARAM_PHONES)))
    phone_code.hide_code(self.params)
    self.assertEqual(self.ask('POST', '/api/pair', {'code': code})[0], 403)

  def test_guessing_the_code(self):
    code = phone_code.show_code(self.params)
    for i in range(phone_page.MAX_WRONG):
      self.ask('POST', '/api/pair', {'code': f'x{i}'})
    self.assertEqual(self.ask('POST', '/api/pair', {'code': code})[0], 403)
    self.assertEqual(self.pair()[0], 200)  # a new code on the screen

  def test_an_old_code(self):
    code = phone_code.show_code(self.params)
    self.params.put(phone_code.PARAM_CODE, {'code': code, 'until': time.monotonic() - 1}, block=True)
    self.assertEqual(self.ask('POST', '/api/pair', {'code': code})[0], 403)

  def test_go_and_stop_write_what_the_ssh_script_writes(self):
    phone = self.connected()
    status, answered, _ = self.ask('POST', '/api/go', {'place': FERRY}, phone)
    self.assertEqual(status, 200)
    self.assertEqual((answered['going']['name'], answered['going']['turn']), ('Ferry Building', None))
    self.assertEqual(self.params.get('NavDestination'), {'latitude': 37.7955, 'longitude': -122.3937})
    self.assertEqual(set(self.params.get('NavDestinationSaved')), {'latitude', 'longitude', 'time'})
    self.assertEqual(self.ask('GET', '/api/status', headers=phone)[1]['places']['recent'][0]['name'], 'Ferry Building')
    self.assertIsNone(self.ask('POST', '/api/stop', {}, phone)[1]['going'])
    self.assertIsNone(self.params.get('NavDestination'))
    self.assertIsNone(self.params.get('NavDestinationSaved'))

  def test_changes_nothing_else(self):
    def everything():
      return {k: self.params.get(k) for k in self.params.all_keys()}
    phone = self.connected()
    link = self.ask('POST', '/api/link', {}, phone)[1]['link']
    before = everything()
    allowed = {'NavDestination', 'NavDestinationSaved', PARAM_ROUTE, PARAM_ROUTE_ID, phone_page.PARAM_PLACES}
    for path, body in (('save', {'place': FERRY, 'as': 'home'}), ('search', {'text': 'ferry'}), ('share', {'text': '1, 2'}),
                       ('go', {'place': FERRY}), ('route', {'place': FERRY, 'steps': STEPS, 'as': 'x'}),
                       ('forget', {'id': 'x', 'as': 'home'}), ('params', {}), ('../params', {}),
                       ('save', {'place': FERRY, 'as': 'NAPStalkPush'})):
      self.ask('POST', f'/api/{path}', body, phone)
    after = everything()
    self.assertEqual({k.decode() for k in after if after[k] != before[k]}, allowed)
    self.ask('POST', link.removeprefix(f'http://{self.host}'), {'place': '1, 2'})
    after = everything()
    self.assertLessEqual({k.decode() for k in after if after[k] != before[k]}, allowed)
    for path in ('/etc/passwd', '/../phone_page.py', '/phone_page.py', '/api/', '/s/', '/api/status/..'):
      self.assertIn(self.ask('GET', path, headers=phone)[0], (403, 404), path)

  def test_other_pages_and_names(self):
    phone = self.connected()
    go = ('POST', '/api/go', {'place': FERRY})
    for headers in ({'Origin': 'http://evil.example'}, {'Origin': 'null'},
                    {'Content-Type': 'text/plain'}, {'Content-Type': 'application/x-www-form-urlencoded'}):
      with self.subTest(headers=headers):
        self.assertEqual(self.ask(*go, phone | headers)[0], 403)
    for host in ('evil.example', 'evil.example:' + self.host.partition(':')[2], '127.0.0.1', '192.168.0.1:8080', ''):
      with self.subTest(host=host):
        self.assertEqual(self.ask('GET', '/api/status', None, phone, host=host or ' ')[0], 421)
    self.assertEqual(self.ask('OPTIONS', '/api/go', None, {'Origin': 'http://evil.example'})[0], 501)
    self.assertIsNone(self.params.get('NavDestination'))
    self.assertEqual(self.ask(*go, phone | {'Origin': f'http://{self.host}'})[0], 200)
    name = self.server.name
    self.assertEqual(self.ask(*go, phone | {'Origin': f'http://{name}'}, host=name)[0], 200)

  def test_the_app(self):
    _, answered, headers = self.pair(app=True)
    self.assertIsNone(headers['Set-Cookie'])
    app = {'X-Phone-Key': answered['key']}
    self.assertEqual(self.ask('GET', '/api/status', headers=app)[0], 200)
    status, answered, _ = self.ask('POST', '/api/share', {'text': 'https://maps.apple.com/place?coordinate=1.5,2.5&name=Harbor'}, app)
    self.assertEqual((status, answered['said'], answered['going']['name']), (200, 'Sent to the comma: Harbor', 'Harbor'))
    self.assertEqual(self.ask('GET', '/hello')[1], {'comma': 'comma', 'name': self.server.name})

  def test_the_share_button(self):
    phone = self.connected()
    link = self.ask('POST', '/api/link', {}, phone)[1]['link']
    self.assertEqual(self.ask('POST', '/api/link', {}, phone)[1]['link'], link)  # opening the page again doesn't break the shortcut
    path = link.removeprefix(f'http://{self.host}')
    apple = 'https://maps.apple.com/place?address=1%20Embarcadero&coordinate=37.7955,-122.3937&name=Ferry%20Building'
    for body, kind in ((json.dumps({'place': apple}).encode(), 'application/json'), (json.dumps({'place': [apple]}).encode(), 'application/json'),
                       (('place=' + send_destination.urllib.parse.quote(apple)).encode(), 'application/x-www-form-urlencoded'), (apple.encode(), 'text/plain')):
      with self.subTest(kind=kind):
        self.params.remove('NavDestination')
        self.assertEqual(self.ask('POST', path, body, {'Content-Type': kind})[:2], (200, 'Sent to the comma: Ferry Building'))
        self.assertEqual(self.params.get('NavDestination'), {'latitude': 37.7955, 'longitude': -122.3937})
    self.assertTrue(self.ask('GET', path)[1].startswith('Ferry Building. '))
    self.assertEqual(self.ask('POST', path, {'place': 'https://evil.example/'})[:2], (400, 'That link is not from Apple Maps or Google Maps.'))
    self.assertEqual(self.ask('POST', path, {'place': ''})[1], 'Nothing was shared.')
    self.assertEqual(self.ask('POST', path, {'place': 'stop'})[1], 'Directions ended.')
    self.assertEqual(self.ask('GET', '/api/status', headers={'X-Phone-Key': path.removeprefix('/s/')})[0], 401)  # it is no key to the page
    self.ask('POST', '/api/leave', {}, phone)
    self.assertEqual(self.ask('POST', path, {'place': apple})[0], 403)
    self.assertEqual(self.ask('GET', '/api/status', headers=phone)[0], 401)

  def test_off_forgets_every_phone(self):
    phone = self.connected()
    phone_code.switch(self.params, False)
    self.assertEqual(self.ask('GET', '/api/status', headers=phone)[0], 401)
    self.assertFalse(self.params.get_bool(phone_code.PARAM_ON))

  def test_places(self):
    phone = self.connected()
    for where in ('home', 'saved'):
      self.ask('POST', '/api/save', {'place': FERRY, 'as': where}, phone)
    self.ask('POST', '/api/go', {'place': FERRY}, phone)
    for i in range(12):
      places = self.ask('POST', '/api/go', {'place': {'latitude': i, 'longitude': 0}}, phone)[1]['places']
    self.assertEqual((places['home']['name'], len(places['saved']), len(places['recent'])), ('Ferry Building', 1, phone_page.MAX_RECENT))
    places = self.ask('POST', '/api/forget', {'as': 'home'}, phone)[1]['places']
    self.assertIsNone(places['home'])
    places = self.ask('POST', '/api/forget', {'id': places['saved'][0]['id'], 'as': 'list'}, phone)[1]['places']
    self.assertEqual(places['saved'], [])

  def test_search(self):
    phone = self.connected()
    self.params.put('SpeedLimitMapPosition', {'latitude': 37.77, 'longitude': -122.42}, block=True)
    started = time.monotonic()
    found = self.ask('POST', '/api/search', {'text': ' ferry  building '}, phone | {'Accept-Language': 'en-US,en;q=0.9'})[1]['results']
    self.assertEqual((found[0]['name'], found[0]['distance']), ('Ferry Building', '2.3 mi'))
    self.assertEqual(self.searches[0][0], 'ferry building')
    self.assertEqual((self.searches[0][1]['accept-language'], self.searches[0][1]['viewbox']), ('en-US,en;q=0.9', '-123.12,37.07,-121.72,38.47'))
    self.assertEqual(self.ask('POST', '/api/search', {'text': 'nowhere'}, phone)[1]['results'], [])
    self.assertGreater(time.monotonic() - started, 1.0)  # OpenStreetMap's rule: one a second
    self.assertEqual(self.ask('POST', '/api/search', {'text': ''}, phone)[0], 400)

  def test_the_route_from_the_phone(self):
    phone = self.connected()
    route = {'place': FERRY, 'steps': STEPS}
    self.assertEqual(self.ask('POST', '/api/route', route, phone)[0], 409)  # no destination
    self.assertFalse(self.ask('POST', '/api/go', {'place': FERRY, 'plans': True}, phone)[1]['going']['route'])
    self.assertEqual(self.params.get('NavDestination'), {'latitude': 37.7955, 'longitude': -122.3937, 'phone': True})
    self.assertTrue(self.ask('POST', '/api/route', route, phone)[1]['going']['route'])
    first = self.params.get(PARAM_ROUTE_ID)
    self.assertEqual(self.params.get(PARAM_ROUTE), {'latitude': 37.7955, 'longitude': -122.3937, 'steps': STEPS})
    self.assertEqual(self.ask('POST', '/api/route', route | {'steps': [{}]}, phone)[0], 400)
    self.assertEqual(self.ask('POST', '/api/route', route | {'place': FERRY | {'latitude': 1}}, phone)[0], 409)
    self.assertEqual(self.params.get(PARAM_ROUTE_ID), first)
    self.ask('POST', '/api/route', route, phone)
    self.assertNotEqual(self.params.get(PARAM_ROUTE_ID), first)
    long = json.dumps(route | {'steps': STEPS * 1000}).encode()
    self.assertGreater(len(long), 10 * phone_page.MAX_BODY)
    self.assertEqual(self.ask('POST', '/api/route', long, phone)[0], 200)
    self.assertEqual(self.ask('POST', '/api/go', long, phone)[0], 413)  # only a route may be long
    self.assertIn(self.long_from_a_stranger(long), (401, 413))
    self.assertFalse(self.ask('POST', '/api/go', {'place': FERRY}, phone)[1]['going']['route'])  # sent again: the comma plans
    self.assertIsNone(self.params.get(PARAM_ROUTE))
    self.ask('POST', '/api/route', route, phone)
    self.ask('POST', '/api/stop', {}, phone)
    self.assertIsNone(self.params.get(PARAM_ROUTE_ID))

  def long_from_a_stranger(self, body):
    with socket.create_connection(('127.0.0.1', self.server.port), 5) as s:  # answered before the body comes
      s.sendall(f'POST /api/route HTTP/1.1\r\nHost: {self.host}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n'.encode())
      return int(s.recv(100).split()[1])

  def test_what_the_directions_say(self):
    pm = messaging.PubMaster(['navInstruction', 'deviceState'])
    phone = self.connected()
    self.ask('POST', '/api/go', {'place': FERRY}, phone)
    self.assertIn('start with the car', self.ask('GET', '/api/status', headers=phone)[1]['going']['state'])
    device = messaging.new_message('deviceState')
    device.deviceState.started = True
    pm.send('deviceState', device)
    pm.send('navInstruction', messaging.new_message('navInstruction', valid=False))
    self.assertEqual(self.ask('GET', '/api/status', headers=phone)[1]['going']['state'], 'Finding the route.')
    lost = messaging.new_message('navInstruction', valid=False)
    lost.navInstruction.maneuverType = 'off route'
    pm.send('navInstruction', lost)
    self.assertEqual(self.ask('GET', '/api/status', headers=phone)[1]['going']['state'], 'Finding a new route.')
    message = messaging.new_message('navInstruction', valid=True)
    for key, value in {'maneuverPrimaryText': 'Oak Street', 'maneuverType': 'turn', 'maneuverModifier': 'right', 'maneuverDistance': 640,
                       'timeRemaining': 4400, 'distanceRemaining': 69200}.items():
      setattr(message.navInstruction, key, value)
    pm.send('navInstruction', message)
    going = self.ask('GET', '/api/status', headers=phone)[1]['going']
    self.assertEqual(going, {'name': 'Ferry Building', 'state': '1 h 13 min, 43.0 mi', 'turn': {'way': 'right', 'text': 'Oak Street', 'distance': '0.4 mi'},
                             'latitude': 37.7955, 'longitude': -122.3937, 'route': False})

  def test_the_page_runs_only_its_own_script(self):
    status, html, headers = self.ask('GET', '/')
    self.assertEqual(status, 200)
    for tag in ('script', 'style'):
      text = re.search(f'<{tag}>(.*?)</{tag}>', html, re.DOTALL)[1]
      self.assertIn(f"{tag}-src 'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'", headers['Content-Security-Policy'])
    self.assertNotIn('@', re.sub(r'@(media|DEVICE)', '', html.partition('<body>')[0]))
    self.assertEqual(len(re.findall('innerHTML', html)), 1)  # the dots of one button, a fixed drawing
    self.assertEqual(self.ask('GET', '/', headers=self.connected())[2]['Set-Cookie'].partition('=')[0], 'phone')  # kept for longer at each visit

  def test_too_much(self):
    phone = self.connected()
    self.assertEqual(self.ask('POST', '/api/go', b'x' * (phone_page.MAX_BODY + 1), phone)[0], 413)
    for body in (b'', b'[]', b'{', b'\xff\xfe', b'[' * 5000):
      self.assertEqual(self.ask('POST', '/api/go', body, phone)[0], 400, body[:9])
    idle = []
    for _ in range(30):  # connections that say nothing don't use up the comma
      s = socket.create_connection(('127.0.0.1', self.server.port))
      self.addCleanup(s.close)
      idle.append(s)
    time.sleep(.3)
    self.assertLessEqual(sum(t.name.startswith('Thread') and 'process_request' in t.name for t in threading.enumerate()), phone_page.MAX_CONNECTIONS)
    for s in idle:
      s.close()
    time.sleep(.3)
    self.assertEqual(self.ask('GET', '/api/status', headers=phone)[0], 200)


class TestCodeOnTheScreen(OpenpilotTestCase):
  def test_the_screens_side(self):
    params, clock = Params(), [100.0]
    with patch.object(phone_code.time, 'monotonic', lambda: clock[0]):
      phone = phone_code.ConnectPhone(params)
      phone.open()
      self.assertTrue(re.fullmatch(r'\d{6}', phone.code))
      phone.update()
      self.assertIsNone(phone.link)  # no Wi-Fi yet
      params.put(phone_code.PARAM_ADDRESS, {'number': '172.20.10.5:8080', 'name': 'comma-4.local:8080'}, block=True)
      clock[0] += 1.5
      self.assertTrue(phone.update())
      self.assertEqual(phone.link, f'http://172.20.10.5:8080/?code={phone.code}')
      params.put(phone_code.PARAM_PHONES, {'phones': [{}]}, block=True)
      clock[0] += 1.5
      self.assertTrue(phone.update())
      self.assertTrue(phone.connected)
      first = phone.code
      clock[0] += phone_code.CODE_S
      phone.update()
      self.assertEqual(params.get(phone_code.PARAM_CODE)['until'], clock[0] + phone_code.CODE_S)
      self.assertNotEqual(first, '')
      phone.close()
      self.assertIsNone(params.get(phone_code.PARAM_CODE))


if __name__ == '__main__':
  unittest.main()
