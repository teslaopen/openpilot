"""Where the map has no limit: the last one is held, and what ends that."""
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.speedlimit.hold import Driver, Hold
from openpilot.selfdrive.speedlimit.matcher import Status
MPH = 0.44704
UNKNOWN = (Status.noLimit, Status.noRoad, Status.noGps, Status.noMap)
class Road:
  def __init__(self, limit=35, maximum=70, offset=0, enabled=True):
    self.hold, self.maximum, self.offset, self.enabled, self.taps = Hold(), maximum, offset, enabled, 0
    for _ in range(4):
      assert self.on(limit) == ("known", limit)

  def on(self, limit=None, status=Status.noLimit, v=35.0, gas=False, park=False):
    """(status, mph) half a second further on a road with this limit, or without one."""
    d = Driver(v * MPH, gas, (self.maximum or 0) * MPH, park, None if self.taps is None else self.taps * MPH)
    status, speed = self.hold.update(Status.known if limit else status, (limit or 0) * MPH, self.enabled, self.offset * MPH, d)
    return status.name, round(speed / MPH, 1)

  def tap(self, step, top=75, **kw):
    """The stalk, as the car's side does it: the maximum moves too, and is published up to the top speed setting."""
    self.taps += step
    self.maximum = min(self.maximum + step, top)
    return self.on(**kw)


class TestHold(OpenpilotTestCase):
  def test_holds_for_any_reason_and_for_as_long_as_it_takes(self):
    for status in UNKNOWN:
      r = Road()
      assert {r.on(status=status, v=v) for v in (35.0, 34.0, 36.0, 20.0, 0.0) for _ in range(4000)} == {("held", 35.0)}  # hours, and stops

  def test_the_next_known_limit_counts_at_once_higher_or_lower(self):
    for limit in (25, 55):
      r = Road()
      assert r.on() == ("held", 35.0) and r.on(limit) == ("known", limit) and r.on() == ("held", limit)

  def test_the_accelerator_takes_the_hold_along(self):
    r = Road()
    r.on()
    assert r.on(v=35.8, gas=True) == ("held", 35.0)     # a touch of the pedal is not a wish
    assert [r.on(v=v, gas=True)[1] for v in (38, 44, 49)] == [38.0, 44.0, 49.0]
    assert r.on(v=50) == ("held", 50.0)                 # let go: the speed the car has
    assert r.on(v=52) == ("held", 50.0) and r.on(v=40) == ("held", 50.0)  # downhill, or behind a car
    assert r.on(v=45, gas=True) == ("held", 50.0)       # never lower
    assert r.on(45) == ("known", 45)                    # and a known limit takes over

  def test_the_accelerator_with_an_offset(self):
    r = Road(offset=5)
    assert r.on(v=40.5, gas=True) == ("held", 35.0)     # 35 + 5 is the speed being held
    assert r.on(v=50, gas=True) == ("held", 45.0)       # 45 + 5 from now on

  def test_up_to_the_maximum_there_is_nothing_to_hold(self):
    r = Road(maximum=60)
    assert r.on(v=60, gas=True) == ("noLimit", 0.0) and r.on(v=60) == ("noLimit", 0.0)

  def test_a_tap_moves_the_held_speed_by_that_tap(self):
    r = Road(limit=25)
    assert r.on() == ("held", 25.0)
    assert r.tap(1) == ("held", 26.0) and r.maximum == 71   # not to MAX
    assert r.tap(5) == ("held", 31.0) and r.tap(-1) == ("held", 30.0) and r.tap(-5) == ("held", 25.0)
    assert {r.on() for _ in range(1000)} == {("held", 25.0)}  # and it stays there
    assert r.on(45) == ("known", 45) and r.on() == ("held", 45.0)

  def test_a_tap_counts_with_max_at_the_top_speed_setting(self):
    r = Road(limit=25, maximum=75)
    r.on()
    assert r.tap(1) == ("held", 26.0) and r.maximum == 75

  def test_taps_never_go_above_max_or_below_what_cruise_can_hold(self):
    r = Road(limit=70, maximum=75)
    r.on()
    assert [r.tap(5)[1] for _ in range(3)] == [75.0] * 3
    assert r.tap(-1) == ("held", 74.0)
    r = Road(limit=25)
    r.on()
    assert [r.tap(-5)[1] for _ in range(3)] == [20.0, 18.0, 18.0]
    r = Road(limit=15)
    r.on()
    assert r.tap(-1) == ("held", 15.0) and r.tap(1) == ("held", 16.0)

  def test_a_tap_with_max_below_the_held_speed_moves_max(self):
    r = Road(limit=45, maximum=35)
    r.on()
    assert r.tap(-1) == ("held", 45.0) and r.tap(1) == ("held", 45.0) and r.maximum == 35  # cruise goes by MAX
    assert r.tap(5) == ("held", 45.0)
    assert r.tap(5) == ("held", 45.0) and r.maximum == 45
    assert r.tap(1) == ("held", 46.0)

  def test_taps_with_an_offset(self):
    r = Road(limit=35, offset=5, maximum=43)
    r.on()
    assert r.tap(1) == ("held", 36.0)                         # cruise 40 to 41
    assert r.tap(5, top=44) == ("held", 39.0)                 # 39 + 5 is MAX

  def test_a_maximum_that_moves_without_a_tap_doesn_t_count(self):
    r = Road()
    r.on()
    for maximum in (None, 70, 75, None, 30, 65):              # cruise off and on, another top speed setting
      r.maximum = maximum
      assert r.on() == ("held", 35.0)
    # a new pull at 35: that speed is the maximum now, and the same as the held one
    r.maximum = 35
    assert r.on(v=35) == ("held", 35.0) and r.tap(1) == ("held", 36.0)

  def test_only_taps_made_while_it_holds_count(self):
    r = Road()
    for _ in range(3):
      assert r.tap(1, limit=35) == ("known", 35)
    assert r.on() == ("held", 35.0)
    taps, r.taps = r.taps, None                               # no carState for a while, then again
    maximum, r.maximum = r.maximum, None
    assert r.on() == ("held", 35.0)
    r.taps, r.maximum = taps, maximum
    assert r.on() == ("held", 35.0)
    r.taps, r.maximum = 0, None                               # the car's process started over
    assert r.on() == ("held", 35.0)
    r.maximum = 70
    assert r.on() == ("held", 35.0)

  def test_park_and_the_switch_end_it(self):
    r = Road()
    assert r.on(park=True) == ("noLimit", 0.0) and r.on() == ("noLimit", 0.0)
    r = Road()
    r.enabled = False
    assert r.on() == ("noLimit", 0.0)
    r.enabled = True
    assert r.on() == ("noLimit", 0.0)   # switched on again: there is no last limit

  def test_switched_off_it_passes_the_map_on_unchanged(self):
    r = Road(enabled=False)
    for status in UNKNOWN:
      assert r.on(status=status, v=50, gas=True) == (status.name, 0.0)
    assert r.tap(1) == ("noLimit", 0.0)
    assert r.on(45) == ("known", 45)
