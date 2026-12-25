"""After a tap down the maximum moves by the tap, not by whatever else the car's set speed does (NAPStalkPush 0)."""
import pytest

from opendbc.car.tesla.preap.tests.push_rig import DOWN, DOWN5, ENABLED, IDLE, UP, Habits, PushCar


def start(monkeypatch, **kw):
  c = PushCar(monkeypatch, choice=0, mph=55.0, **kw)
  c.engage()
  return c


def climbs_to(c, want):
  """The panda agrees: our steps go up to there and none is refused."""
  c.refused = []
  c.step(frames=4000)
  assert c.cruise == ENABLED and c.set_speed == want == round(c.maximum) and not c.refused


@pytest.mark.parametrize("after", [30, 100, 250])
def test_another_change_of_the_set_speed_is_not_the_tap(monkeypatch, after):
  c = start(monkeypatch)
  c.step(DOWN, 10)
  c.step(IDLE, after)
  c.set_speed = 30  # the car itself, nobody pressed anything
  c.step(IDLE, 300)
  assert round(c.maximum) == 54
  climbs_to(c, 54)


def test_two_taps_and_a_full_push(monkeypatch):
  c = start(monkeypatch)
  for _ in range(2):
    c.step(DOWN, 10)
    c.step(IDLE, 40)
  c.set_speed = 30
  c.step(IDLE, 350)
  assert round(c.maximum) == 53
  climbs_to(c, 53)
  c.push(DOWN5, 0.1)
  c.step(IDLE, 60)
  assert round(c.maximum) == c.set_speed == 50  # what the car did with it, 53 to 50


@pytest.mark.parametrize("repeat", [0.25, 0.5])
def test_held_down_goes_as_far_as_the_car_does(monkeypatch, repeat):
  c = start(monkeypatch, habits=Habits(repeat_s=repeat))
  c.step(DOWN, 450 if repeat == 0.5 else 250)
  c.step(IDLE, 100)
  low = c.set_speed
  assert low < 52 and round(c.maximum) == low
  c.set_speed = 30  # well after the release
  c.step(IDLE, 200)
  assert round(c.maximum) == low


def test_a_tap_up_after_it(monkeypatch):
  c = start(monkeypatch)
  c.step(DOWN, 10)
  c.step(IDLE, 40)
  c.step(UP, 10)
  c.step(IDLE, 40)
  assert round(c.maximum) == 55


@pytest.mark.parametrize("choice", [0, 1])
def test_a_quick_tap_down_while_following_steps_up_counts(monkeypatch, choice):
  c = PushCar(monkeypatch, choice=choice, mph=35.0)
  c.engage(maximum=55)
  for wait in range(0, 110, 10):  # at any moment around our own steps
    before = round(c.maximum)
    c.step(IDLE, 200 + wait)
    c.step(DOWN, 10)
    c.step(IDLE, 60)
    assert round(c.maximum) == before - 1, wait
