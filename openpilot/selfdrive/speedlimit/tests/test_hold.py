"""Where the map has no limit: the last one is held, and what ends that."""
import pytest

from openpilot.selfdrive.speedlimit.hold import Driver, Hold
from openpilot.selfdrive.speedlimit.matcher import Status

MPH = 0.44704
UNKNOWN = (Status.noLimit, Status.noRoad, Status.noGps, Status.noMap)


class Road:
  def __init__(self, limit=35, maximum=70, offset=0, enabled=True):
    self.hold, self.maximum, self.offset, self.enabled = Hold(), maximum, offset, enabled
    for _ in range(4):
      assert self.on(limit) == ("known", limit)

  def on(self, limit=None, status=Status.noLimit, v=35.0, gas=False, park=False):
    """(status, mph) half a second further on a road with this limit, or without one."""
    d = Driver(v * MPH, gas, (self.maximum or 0) * MPH, park)
    status, speed = self.hold.update(Status.known if limit else status, (limit or 0) * MPH, self.enabled, self.offset * MPH, d)
    return status.name, round(speed / MPH, 1)


@pytest.mark.parametrize("status", UNKNOWN)
def test_holds_for_any_reason_and_for_as_long_as_it_takes(status):
  r = Road()
  assert {r.on(status=status, v=v) for v in (35.0, 34.0, 36.0, 20.0, 0.0) for _ in range(4000)} == {("held", 35.0)}  # hours, and stops


def test_the_next_known_limit_counts_at_once_higher_or_lower():
  for limit in (25, 55):
    r = Road()
    assert r.on() == ("held", 35.0) and r.on(limit) == ("known", limit) and r.on() == ("held", limit)


def test_the_accelerator_takes_the_hold_along():
  r = Road()
  r.on()
  assert r.on(v=35.8, gas=True) == ("held", 35.0)     # a touch of the pedal is not a wish
  assert [r.on(v=v, gas=True)[1] for v in (38, 44, 49)] == [38.0, 44.0, 49.0]
  assert r.on(v=50) == ("held", 50.0)                 # let go: the speed the car has
  assert r.on(v=52) == ("held", 50.0) and r.on(v=40) == ("held", 50.0)  # downhill, or behind a car
  assert r.on(v=45, gas=True) == ("held", 50.0)       # never lower
  assert r.on(45) == ("known", 45)                    # and a known limit takes over


def test_the_accelerator_with_an_offset():
  r = Road(offset=5)
  assert r.on(v=40.5, gas=True) == ("held", 35.0)     # 35 + 5 is the speed being held
  assert r.on(v=50, gas=True) == ("held", 45.0)       # 45 + 5 from now on


def test_up_to_the_maximum_there_is_nothing_to_hold():
  r = Road(maximum=60)
  assert r.on(v=60, gas=True) == ("noLimit", 0.0) and r.on(v=60) == ("noLimit", 0.0)


def test_a_raised_maximum_ends_it_and_a_lowered_one_doesn_t():
  r = Road()
  r.on()
  r.maximum = 65
  assert r.on() == ("held", 35.0)
  r.maximum = 66  # one tap up
  assert r.on() == ("noLimit", 0.0) and r.on() == ("noLimit", 0.0)


def test_cruise_off_and_on_again_is_not_a_raised_maximum():
  r = Road()
  r.on()
  for maximum in (None, 70, None, 30):
    r.maximum = maximum
    assert r.on() == ("held", 35.0)
  # a new pull at 45: that speed is the maximum now
  r.maximum = 45
  assert r.on(v=45) == ("noLimit", 0.0)


def test_park_and_the_switch_end_it():
  r = Road()
  assert r.on(park=True) == ("noLimit", 0.0) and r.on() == ("noLimit", 0.0)
  r = Road()
  r.enabled = False
  assert r.on() == ("noLimit", 0.0)
  r.enabled = True
  assert r.on() == ("noLimit", 0.0)   # switched on again: there is no last limit


def test_switched_off_it_passes_the_map_on_unchanged():
  r = Road(enabled=False)
  for status in UNKNOWN:
    assert r.on(status=status, v=50, gas=True) == (status.name, 0.0)
  assert r.on(45) == ("known", 45)
