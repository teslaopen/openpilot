"""The driver's maximum over a stop, in the car's code and the panda's: 55 set, a stop, a double pull at 20 is 55 again."""
import pytest

from opendbc.car.tesla.preap.tests.push_rig import CANCEL, DOWN, ENABLED, IDLE, MAIN, STANDBY, PushCar

CHOICES = [0, 1]  # a full push counts 5 as the car does it, or 1


def pull_twice(c):
  for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
    c.step(lever, 10)


def brake_to(c, mph):
  c.brake = True
  while c.speed > mph:
    c.step()


def drive_to(c, mph):
  c.pedal = 20.0
  while c.speed < mph:
    c.step()
  c.pedal = 0.0


def climbs_to(c, want, seconds):
  c.refused = []
  c.step(frames=seconds * 100)
  assert c.cruise == ENABLED and round(c.maximum) == want
  assert c.set_speed == want and not c.refused  # the panda agrees about the maximum


@pytest.mark.parametrize("choice", CHOICES)
@pytest.mark.parametrize("red_s", [5, 150])
def test_a_double_pull_after_a_stop_keeps_the_maximum(monkeypatch, choice, red_s):
  c = PushCar(monkeypatch, choice=choice, mph=45.0)
  c.engage()
  brake_to(c, 0)
  c.step(frames=red_s * 100)
  c.brake = False
  drive_to(c, 20)
  pull_twice(c)
  climbs_to(c, 45, 60)


@pytest.mark.parametrize("choice", CHOICES)
def test_a_double_pull_after_slowing_down_keeps_the_maximum(monkeypatch, choice):
  c = PushCar(monkeypatch, choice=choice, mph=45.0)
  c.engage()
  brake_to(c, 30)
  c.brake = False
  c.step(frames=50)
  pull_twice(c)
  climbs_to(c, 45, 45)


@pytest.mark.parametrize("choice", CHOICES)
@pytest.mark.parametrize("how", ["pushed away", "out of drive", "long drive"])
def test_what_forgets_the_maximum(monkeypatch, choice, how):
  c = PushCar(monkeypatch, choice=choice, mph=45.0)
  c.engage()
  brake_to(c, 25)
  c.brake = False
  if how == "pushed away":
    c.step(CANCEL, 20)
  elif how == "out of drive":
    c.gear = 3
    c.step(frames=50)
    c.gear = 4
  else:
    for _ in range(95):  # longer than it is kept, at a speed cruise could hold
      c.v = 25 * c.unit
      c.step(frames=100)
  c.v = 25 * c.unit
  c.step(frames=50)
  pull_twice(c)
  c.step(frames=1500)
  assert round(c.maximum) <= 26 and c.set_speed <= 26


@pytest.mark.parametrize("choice", CHOICES)
def test_a_lower_maximum_after_the_stop_stays_lower(monkeypatch, choice):
  c = PushCar(monkeypatch, choice=choice, mph=45.0)
  c.engage()
  brake_to(c, 0)
  c.brake = False
  drive_to(c, 25)
  pull_twice(c)
  c.step(frames=300)
  for _ in range(3):
    c.step(DOWN, 10)
    c.step(IDLE, 60)
  climbs_to(c, 42, 60)


def test_tap_down_just_before_the_brake_takes_no_later_set_speed(monkeypatch):
  # the 3 s in which the maximum follows the set speed ran on after the brake
  c = PushCar(monkeypatch, choice=0, mph=45.0)
  c.engage()
  c.step(DOWN, 10)
  c.step(IDLE, 20)
  brake_to(c, 42)
  c.set_speed = 20
  c.step(frames=400)
  assert c.cruise == STANDBY and round(c.maximum) == 44
