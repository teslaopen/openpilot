import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpilot.selfdrive.navigation import send_destination
from openpilot.selfdrive.navigation.send_destination import Params, PlaceError, add_key, find_place, send

KEY = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAYUdWziyEZOtrEb8l7N/2gRmZ92yw6q5u+cEUUqHJKq'


class TestFindPlace(unittest.TestCase):
  def setUp(self):
    self.redirects, self.addresses, self.searched = {}, {}, []
    self.enterContext(patch.object(send_destination, 'next_url', lambda url: self.redirects.get(url)))
    self.enterContext(patch.object(send_destination, 'search_address', self.search))
    self.enterContext(patch.object(send_destination.time, 'sleep'))

  def search(self, text):
    self.searched.append(text)
    return self.addresses.get(text)

  def test_places(self):
    met = (40.779092, -73.962932)
    pin = '!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d40.779092!4d-73.962932'
    for text, position, name in [
      ('40.779092, -73.962932', met, '40.77909, -73.96293'),
      ('https://maps.apple.com/place?address=1000%20Fifth%20Ave&coordinate=40.779092,-73.962932&name=The%20Met&place-id=I1', met, 'The Met'),
      ('https://maps.apple.com/?address=1000%20Fifth%20Ave&ll=40.779092,-73.962932&q=The%20Met', met, '1000 Fifth Ave'),
      ('https://maps.apple.com/?q=40.779092,-73.962932', met, '40.77909, -73.96293'),
      # the pin wins over the part of the map that was on screen
      (f'The Met\nhttps://www.google.com/maps/place/The+Met/@40.7,-73.9,17z/data={pin}?entry=ttu', met, 'The Met'),
      ('https://www.google.com/maps/place/40.779092,-73.962932/@40.7,-73.9,17z', met, '40.779092,-73.962932'),
      ('https://www.google.com/maps/search/?api=1&query=40.779092%2C-73.962932', met, '40.77909, -73.96293'),
      ('https://www.google.com/maps/@40.779092,-73.962932,15z', met, '40.77909, -73.96293'),
    ]:
      with self.subTest(text):
        self.assertEqual(find_place(text), (*position, name))
    self.assertFalse(self.searched)

  def test_short_links(self):
    self.redirects = {
      'https://maps.apple/p/abc': 'https://maps.apple.com/place?coordinate=37.8199,-122.4783&name=Golden%20Gate%20Bridge',
      'https://maps.app.goo.gl/abc?g_st=ic': 'https://maps.google.com?q=Golden+Gate+Bridge,+San+Francisco,+CA&ftid=0x0:0x0&entry=gps',
      'https://maps.app.goo.gl/evil': 'http://172.20.10.1/admin',
    }
    self.assertEqual(find_place('https://maps.apple/p/abc'), (37.8199, -122.4783, 'Golden Gate Bridge'))
    # Google's app gives only a name and an address; the search may know only the address
    self.addresses = {'San Francisco, CA': (37.78, -122.42, 'San Francisco')}
    self.assertEqual(find_place('https://maps.app.goo.gl/abc?g_st=ic'), (37.78, -122.42, 'San Francisco'))
    self.assertEqual(self.searched, ['Golden Gate Bridge, San Francisco, CA', 'San Francisco, CA'])
    for link in ('https://maps.app.goo.gl/evil', 'https://maps.app.goo.gl/gone', 'https://example.com/?q=1,2', 'https://maps.google.com.example.com/?q=1,2'):
      with self.subTest(link), self.assertRaises(PlaceError):
        find_place(link)

  def test_addresses(self):
    with self.assertRaisesRegex(PlaceError, 'No match'):
      find_place('1 Nowhere St')
    with self.assertRaisesRegex(PlaceError, 'Nothing'):
      find_place(' \n')
    with self.assertRaises(PlaceError):
      find_place('140.5, 10')  # not a latitude, so it is searched for


class TestParams(unittest.TestCase):
  def setUp(self):
    directory = tempfile.TemporaryDirectory()
    self.addCleanup(directory.cleanup)
    self.root = Path(directory.name)
    (self.root / 'd').mkdir()
    self.params = Params(directory.name)

  def test_send_and_stop(self):
    self.assertIn('turn it on', send('1.5, 2.5', self.params))
    self.params.put('NavigationEnabled', '1')
    self.assertEqual(send('1.5, 2.5', self.params), 'Sent to the comma: 1.50000, 2.50000')
    self.assertEqual(json.loads(self.params.get('NavDestination')), {'latitude': 1.5, 'longitude': 2.5})
    self.assertEqual(set(json.loads(self.params.get('NavDestinationSaved'))), {'latitude', 'longitude', 'time'})
    send('Stop\n', self.params)
    send('stop', self.params)  # nothing left to stop
    self.assertEqual([p.name for p in (self.root / 'd').iterdir()], ['NavigationEnabled'])
    self.assertEqual({p.name for p in self.root.iterdir()}, {'d', '.lock'})  # no temporary files

  def test_openpilot_reads_it(self):
    from openpilot.common.params import Params as OpenpilotParams
    from openpilot.common.prefix import OpenpilotPrefix
    with OpenpilotPrefix():
      params = OpenpilotParams()
      written = Params(os.path.dirname(params.get_param_path()))
      written.directory = params.get_param_path()
      send('1.5, 2.5', written)
      self.assertEqual(params.get('NavDestination'), {'latitude': 1.5, 'longitude': 2.5})
      self.assertEqual(params.get('NavDestinationSaved')['longitude'], 2.5)

  def test_add_key(self):
    self.params.put('GithubSshKeys', 'ssh-rsa AAAAold')  # without a line end, as the settings page saves it
    add_key(f'{KEY} iPhone\n', self.params)
    add_key(KEY, self.params)
    old, new = self.params.get('GithubSshKeys').splitlines()
    self.assertEqual(old, 'ssh-rsa AAAAold')
    options = r'no-port-forwarding,no-agent-forwarding,no-X11-forwarding,command="/usr/bin/env python3 /\S+/send_destination\.py"'
    self.assertRegex(new, f'^{options} ssh-ed25519 ')
    with self.assertRaises(PlaceError):
      add_key('hello', self.params)

  def test_runs_without_openpilot(self):
    """SSH commands on the device get the system's Python, without openpilot's packages or paths."""
    script = send_destination.__file__
    for given, command in [('nothing here\nhttps://example.com', ''), ('', 'https://example.com')]:
      result = subprocess.run([sys.executable, '-I', '-S', script], input=given, env={'SSH_ORIGINAL_COMMAND': command},
                              capture_output=True, text=True, timeout=20)
      self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'That link is not from Apple Maps or Google Maps.\n', ''))


if __name__ == '__main__':
  unittest.main()
