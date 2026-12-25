"""The car's cruise is on and takes no step from us: the screen says why the speed does not change."""
import pytest

from opendbc.car.tesla.preap.tests.test_regen_drop import CANCEL, IDLE, MAIN, UP, Car


def following(monkeypatch, mph=30, maximum=55):
  c = Car(monkeypatch, mph=maximum)
  c.double_pull()
  c.speed = c.set_speed = mph  # slowed down behind somebody
  c.step(accel=0.0, frames=100)
  return c


@pytest.mark.parametrize("accel", [0.5, -0.45])
def test_says_so_until_the_set_speed_moves(monkeypatch, accel):
  c = following(monkeypatch)
  c.deaf = True
  said = [c.step(accel=accel).preapNotAnswering for _ in range(1500)]
  first = said.index(True)
  assert 100 < first < 800 and all(said[first:])  # through the pause and the next tries, without a flicker
  c.deaf = False
  c.step(accel=accel, frames=700)
  assert c.set_speed != 30 and not c.CS.preapNotAnswering


def test_quiet_while_the_car_answers(monkeypatch):
  c = following(monkeypatch)
  for _ in range(4000):
    c.speed += (c.set_speed - c.speed) * 0.01
    assert not c.step(accel=0.5).preapNotAnswering
  assert c.set_speed == 55


def test_quiet_one_below_the_maximum(monkeypatch):
  c = following(monkeypatch, mph=54)
  c.deaf = True
  assert not any(c.step(accel=0.5).preapNotAnswering for _ in range(1500))


@pytest.mark.parametrize("how", ["brake", "gas", "cancel", "pull"])
def test_the_driver_ends_it(monkeypatch, how):
  c = following(monkeypatch)
  c.deaf = True
  assert c.step(accel=0.5, frames=1000).preapNotAnswering
  if how == "brake":
    c.brake = True
  elif how == "gas":
    c.pedal_now = 30.0
  c.step(lever={"cancel": CANCEL, "pull": MAIN}.get(how, IDLE), frames=20)
  assert not c.step(frames=20).preapNotAnswering


def test_it_goes_on_trying(monkeypatch):
  c = following(monkeypatch)
  c.deaf = True
  c.step(accel=0.5, frames=1000)
  c.sent.clear()
  c.step(accel=0.5, frames=1000)
  assert 2 <= c.sent.count(UP) <= 8
