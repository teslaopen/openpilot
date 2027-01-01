"""Freeways that were made up, as the real route engine (Valhalla 3.9.3) answered for them: freeway_routes.json."""
import itertools
import json
import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

from openpilot.cereal import log
from openpilot.selfdrive.navigation.lane_words import alert_lines, say_distance, title, which_lane
from openpilot.selfdrive.navigation.lanes import EARLY, EXIT, LEFT, NOW, PASSED, RAMP, RIGHT, SHOWN, SPLIT, LaneAdvisor
from openpilot.selfdrive.navigation.navd import NO_GPS, REROUTE_COUNTER_MIN, set_lanes
from openpilot.selfdrive.navigation.osm import decode_polyline
from openpilot.selfdrive.navigation.phone_route import BadRoute, read_steps, unpack_steps
from openpilot.selfdrive.navigation.tests.test_navigation import mapbox_response, route_engine

with open(os.path.join(os.path.dirname(__file__), 'freeway_routes.json')) as f:
  ROUTES = json.load(f)
SPEED = 29.0  # m/s, 65 mph
MILE = 1609.34


def drive(name, speed=SPEED, steps=None):
  """(meters driven, call) for each second of the route."""
  steps = ROUTES[name] if steps is None else steps
  advisor = LaneAdvisor()
  advisor.set_route(steps, [np.array(decode_polyline(step['geometry'])).reshape((-1, 2)) for step in steps])
  driven = 0.0
  for i, step in enumerate(steps):
    for along in np.arange(0, step['distance'], speed):
      yield driven + along, advisor.update(i, along, speed)
    driven += step['distance']


def heard(name, **kwargs):
  """The calls that make a sound, in order."""
  calls = [call for _, call in drive(name, **kwargs) if call is not None]
  before = SimpleNamespace(number=calls[0].number - (calls[0].stage in (EARLY, NOW)))
  return [b for a, b in itertools.pairwise([before, *calls]) if b.number != a.number]


def as_message(call):
  instruction = log.NavInstruction.new_message()
  set_lanes(instruction, call)
  return instruction.as_reader()


class TestLanes(unittest.TestCase):
  def test_side_and_lanes(self):
    for name, kind, side, lanes, cross in (('shared', EXIT, RIGHT, '...x', 3), ('exit_only', EXIT, RIGHT, '...x', 3), ('left', EXIT, LEFT, 'x...', 3),
                                           ('two_lanes', EXIT, RIGHT, '...xx', 3), ('unknown', EXIT, RIGHT, '', 0), ('bends_away', EXIT, RIGHT, '', 0),
                                           ('left_bends_away', EXIT, LEFT, '', 0), ('split_left', SPLIT, LEFT, 'xx..', 2), ('split_right', SPLIT, RIGHT, '..xx', 2),
                                           ('split_unknown', SPLIT, LEFT, '', 0), ('left_after_entrance', EXIT, LEFT, 'x...', 3)):
      with self.subTest(name):
        calls = heard(name)
        self.assertEqual({(c.choice.kind, c.choice.side, ''.join('x' if lane.good else '.' for lane in c.choice.lanes), c.choice.cross) for c in calls},
                         {(kind, side, lanes, cross)})
        self.assertTrue(all(c.choice.outer for c in calls))

  def test_early_enough(self):
    """Twice, and at the first one there is time for every lane."""
    for name in ('shared', 'left', 'unknown', 'two_lanes', 'split_left', 'split_unknown'):
      for speed in (20.0, 25.0, SPEED, 36.0):
        with self.subTest(name, speed=speed):
          early, now = heard(name, speed=speed)
          self.assertEqual((early.stage, now.stage), (EARLY, NOW))
          lanes = early.choice.cross or 3
          self.assertGreaterEqual(early.distance / speed, 20 * lanes + 20)
          self.assertGreaterEqual(now.distance / speed, 10 * lanes)
          self.assertLess(early.distance, 2.3 * MILE)

  def test_quiet_at_the_end(self):
    """No word about changing lanes in the last seconds: then missing the exit is the safe way."""
    for name in ('shared', 'left', 'unknown'):
      last = [c for _, c in drive(name) if c is not None and c.choice.kind == EXIT and c.distance < 8 * SPEED]
      self.assertTrue(last)
      self.assertEqual({c.stage for c in last}, {SHOWN})

  def test_soon_after_the_entrance(self):
    calls = heard('left_after_entrance')
    self.assertEqual([c.stage for c in calls], [NOW])
    self.assertAlmostEqual(calls[0].distance, 1205, delta=SPEED)

  def test_exits_before_it(self):
    """The right lane leaves at the exit before: only after that is it the lane to be in."""
    calls = [c for _, c in drive('passes_two') if c is not None]
    passing = [c for c in calls if c.choice.kind == PASSED]
    self.assertEqual({(c.stage, c.choice.side, ''.join('x' if lane.good else '.' for lane in c.choice.lanes)) for c in passing}, {(SHOWN, LEFT, 'xxx.')})
    self.assertLess(max(c.distance for c in passing), 801)
    self.assertEqual({c.stage for c in calls if c.earlier_exits}, {SHOWN})
    first = heard('passes_two')[0]
    self.assertEqual((first.stage, first.earlier_exits), (EARLY, 0))
    self.assertGreater(first.distance, 1.1 * MILE)

  def test_fork_on_the_ramp(self):
    calls = [c for _, c in drive('ramp_forks') if c is not None]
    self.assertEqual({c.then_side for c in calls if c.choice.kind == EXIT}, {LEFT})
    self.assertEqual({(c.stage, c.choice.side) for c in calls if c.choice.kind == RAMP}, {(SHOWN, LEFT)})
    self.assertEqual(len(heard('ramp_forks')), 2)

  def test_map_that_contradicts_itself(self):
    steps = json.loads(json.dumps(ROUTES['exit_only']))
    junction = steps[1]['intersections'][0]
    junction['lanes'].reverse()  # the exit lane on the left, of an exit on the right
    for c in heard('', steps=steps):
      self.assertEqual((c.choice.side, c.choice.lanes), (RIGHT, ()))
    for lane in junction['lanes']:
      lane['active'] = lane['valid'] = True  # every lane goes there
    self.assertFalse([c for _, c in drive('', steps=steps) if c is not None])

  def test_who_is_believed(self):
    """Words, angle and lanes: two against one, and no side at all when it is one against one."""
    for words, turned, name, side, lanes in (('slight left', False, 'exit_only', RIGHT, 4), ('slight right', True, 'exit_only', RIGHT, 4),
                                             ('slight left', True, 'exit_only', LEFT, 0), ('slight left', False, 'unknown', '', 0),
                                             ('slight right', True, 'unknown', '', 0), ('straight', True, 'unknown', LEFT, 0)):
      with self.subTest(words=words, turned=turned, name=name):
        steps = json.loads(json.dumps(ROUTES[name]))
        steps[1]['maneuver']['modifier'] = words
        if turned:
          steps[1]['intersections'][0]['bearings'][1] = 350
        choice = heard('', steps=steps)[0].choice
        self.assertEqual((choice.side, len(choice.lanes)), (side, lanes))

  def test_side_not_known(self):
    steps = json.loads(json.dumps(ROUTES['unknown']))
    steps[1]['maneuver'] = {'type': 'off ramp', 'modifier': 'straight'}
    del steps[1]['intersections'][0]['bearings']
    call = heard('', steps=steps)[0]
    self.assertEqual((call.choice.side, call.choice.outer), ('', False))
    message = as_message(call)
    self.assertEqual(alert_lines(message.laneCall, message.lanes, False, True, False, False), ('Your Exit In 1.6 mi', "The map doesn't say which lane"))

  def test_route_without_junctions(self):
    """As an older phone app sends it: the side is in the banner, and the freeway only becoming a ramp is no choice to know of."""
    steps = [{k: v for k, v in step.items() if k in ('distance', 'duration', 'geometry', 'bannerInstructions')} for step in ROUTES['left']]
    self.assertEqual([(c.stage, c.choice.side, c.choice.lanes) for c in heard('', steps=steps)], [(EARLY, LEFT, ()), (NOW, LEFT, ())])

  def test_only_becomes_a_ramp(self):
    """The freeway ends in a ramp without a junction: nothing to choose at 'Take the exit'."""
    self.assertEqual(len(heard('split_left')), 2)
    self.assertFalse([c for at, c in drive('split_left') if c is not None and at > 6100])

  def test_same_exit_after_a_new_route(self):
    steps = ROUTES['shared']
    paths = [np.array(decode_polyline(step['geometry'])).reshape((-1, 2)) for step in steps]
    advisor = LaneAdvisor()
    advisor.set_route(steps, paths)
    number = advisor.update(0, 3300, SPEED).number
    advisor.set_route(steps, paths)
    self.assertEqual(advisor.update(0, 3400, SPEED).number, number)
    advisor.clear()  # another destination
    self.assertIsNone(advisor.update(0, 3400, SPEED))
    self.assertGreater(LaneAdvisor().number, 0)  # navd that started again doesn't repeat a number


class TestWords(unittest.TestCase):
  def test_words(self):
    def lines(name, i=0, metric=False, steering=True, by_itself=False, at_edge=False, small=False, **changes):
      message = as_message(heard(name)[i]).as_builder()
      for key, value in changes.items():
        setattr(message.laneCall, key, value)
      return alert_lines(message.laneCall, message.lanes, metric, steering, by_itself, at_edge, small)

    self.assertEqual(lines('shared'), ('Exit Right In 1.6 mi', 'Up to 3 lanes right. Signal and nudge for each when clear'))
    self.assertEqual(lines('shared', by_itself=True)[1], 'Up to 3 lanes right. Signal for each when clear')
    self.assertEqual(lines('shared', steering=False)[1], 'Up to 3 lanes right')
    self.assertEqual(lines('shared', at_edge=True)[1], 'Right lane')
    self.assertEqual(lines('shared', earlierExits=1)[1], 'Right lane, not the next exit. Signal and nudge when clear')
    self.assertEqual(lines('left', 1, metric=True)[0], 'Exit Left In 1.3 km')
    self.assertEqual(lines('unknown')[1], 'Keep right, lane not on the map. Signal and nudge when clear')
    self.assertEqual(lines('split_right')[0], 'Keep Right In 1.2 mi')
    self.assertEqual(lines('shared', small=True), ('Exit right, 1.6 mi', 'right lane, signal and nudge when clear'))
    self.assertEqual(lines('unknown', small=True, steering=False), ('Exit right, 1.6 mi', ''))

  def test_middle_lanes(self):
    instruction = log.NavInstruction.new_message()
    instruction.lanes = [{'active': i in (1, 2)} for i in range(5)]
    self.assertEqual(which_lane(instruction.laneCall, instruction.lanes), 'Lanes 2 to 3 of 5 from the left')
    instruction.laneCall.kind, instruction.laneCall.side = 'passed', 'left'
    self.assertEqual((title(instruction.laneCall), which_lane(instruction.laneCall, instruction.lanes)), ('Right lane exits', 'Stay left'))

  def test_distances(self):
    self.assertEqual([say_distance(m, False) for m in (3218, 805, 240, 60, 5)], ['2.0 mi', '0.5 mi', '800 ft', '200 ft', '100 ft'])
    self.assertEqual([say_distance(m, True) for m in (3218, 805, 240, 5)], ['3.2 km', '800 m', '200 m', '100 m'])


class TestInNavd(unittest.TestCase):
  """The whole route program in a drive, one fix a second."""
  def setUp(self):
    self.pm = MagicMock()
    self.route('exit_only')
    self.sm = MagicMock(frame=1)
    self.sm.valid = dict.fromkeys(('gpsLocation', 'gpsLocationExternal'), True)
    self.sm.logMonoTime = dict.fromkeys(self.sm.valid, 1)
    self.gps = SimpleNamespace(hasFix=True, latitude=38.0, longitude=-121.0, bearingDeg=0, speed=SPEED)
    self.sm.__getitem__.return_value = self.gps
    self.values = {'NavDestination': {'latitude': 38.058456, 'longitude': -120.93}, 'LanguageSetting': 'en'}
    self.engine = route_engine(self.sm, self.pm, self.values)

  def route(self, name):
    self.steps = ROUTES[name]
    self.path = np.array(decode_polyline(self.steps[0]['geometry']))
    self.response = mapbox_response(self.steps)

  def at(self, along, east=0.0, gps=True):
    distance = np.r_[0, np.cumsum(np.hypot(*np.diff(self.path, axis=0).T * [[np.cos(np.radians(38))], [1]]) * 111195)]
    self.gps.longitude = float(np.interp(along, distance, self.path[:, 0])) + east / 87620
    self.gps.latitude = float(np.interp(along, distance, self.path[:, 1]))
    self.sm.recv_time = dict.fromkeys(self.sm.valid, time.monotonic() if gps else -100.)
    with patch('requests.get', return_value=self.response):
      self.engine.update()
    return next(call.args[1] for call in reversed(self.pm.send.call_args_list) if call.args[0] == 'navInstruction')

  def test_drive(self):
    self.assertEqual(self.at(100).navInstruction.laneCall.stage, 'none')
    message = self.at(3500)
    call = message.navInstruction.laneCall
    self.assertEqual((str(call.stage), str(call.kind), str(call.side), call.lanesToCross, call.outerLane), ('early', 'exit', 'right', 3, True))
    self.assertAlmostEqual(call.distance, message.navInstruction.maneuverDistance, delta=1)
    self.assertEqual([lane.active for lane in message.navInstruction.lanes], [False, False, False, True])
    self.assertEqual([str(d) for d in message.navInstruction.lanes[3].directions], ['slightRight'])
    self.assertEqual(self.at(4700).navInstruction.laneCall.stage, 'now')
    self.assertEqual(self.at(5700).navInstruction.laneCall.stage, 'shown')

  def test_lost(self):
    """Off the route, or without GPS, nothing says to change lanes any more."""
    self.assertEqual(self.at(3500).navInstruction.laneCall.stage, 'early')
    self.assertEqual(self.at(3530, east=60).navInstruction.laneCall.stage, 'none')
    for _ in range(REROUTE_COUNTER_MIN + 1):
      message = self.at(3600, east=60)
    self.assertFalse(message.valid)
    self.assertEqual(message.navInstruction.laneCall.stage, 'none')

    self.assertEqual(self.at(3700).navInstruction.laneCall.stage, 'early')
    stages = [str(self.at(3700, gps=False).navInstruction.laneCall.stage) for _ in range(NO_GPS + 1)]
    self.assertEqual(stages, ['early'] * (NO_GPS - 1) + ['none'] * 2)
    self.assertEqual(self.at(3900).navInstruction.laneCall.stage, 'early')

  def test_another_route(self):
    before = self.at(3500).navInstruction.laneCall.number
    self.values['NavDestination'] = {'latitude': 38.058456, 'longitude': -120.9}
    self.route('left')
    call = self.at(3500).navInstruction.laneCall
    self.assertEqual(str(call.side), 'left')
    self.assertGreater(call.number, before)
    self.values.pop('NavDestination')
    self.assertFalse(self.at(3600).valid)

  def test_lanes_never_end_the_directions(self):
    self.steps = json.loads(json.dumps(self.steps))
    self.steps[0]['intersections'] = [None, 5]
    self.response = mapbox_response(self.steps)
    message = self.at(3500)
    self.assertTrue(message.valid)
    self.assertEqual(message.navInstruction.laneCall.stage, 'none')


class TestFromAPhone(unittest.TestCase):
  def test_keeps_the_lanes(self):
    for name, route in ROUTES.items():
      with self.subTest(name):
        steps = unpack_steps(read_steps(route))
        advisors = [LaneAdvisor(), LaneAdvisor()]
        for advisor, some in zip(advisors, (steps, route), strict=True):
          advisor.set_route(some, [np.array(step['geometry']['coordinates']) for step in steps])
          advisor.number = 0
        for i, step in enumerate(steps):
          for along in np.arange(0, step['distance'], 100):
            self.assertEqual(*(advisor.update(i, along, SPEED) for advisor in advisors))

  def test_refuses(self):
    step = ROUTES['shared'][1]
    junction = step['intersections'][0]
    for bad in ({'location': None}, {'location': [1]}, {'location': [float('nan'), 1]}, {'location': [500, 1]}, {'bearings': 'x'}, {'bearings': [900]},
                {'out': 9}, {'out': -1}, {'out': True}, {'lanes': [5]}, {'lanes': [{}] * 17}, {'lanes': [{'indications': [5]}]}, {'entry': [True] * 17}):
      with self.subTest(str(bad)[:60]), self.assertRaises(BadRoute):
        read_steps([step | {'intersections': [junction | bad]}])
    read = read_steps([step | {'intersections': [junction | {'classes': ['motorway', 'x'], 'more': 1}]}])[0]['intersections'][0]
    self.assertEqual((read['classes'], 'more' in read), (['motorway'], False))


if __name__ == '__main__':
  unittest.main()
