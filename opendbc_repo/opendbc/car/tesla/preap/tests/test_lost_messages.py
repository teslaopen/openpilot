"""The car's messages stop for a moment, as with a loose connector."""
import pytest

from opendbc.car.tesla.preap.tests.test_regen_drop import CANCEL, ENABLED, STANDBY, Car

STALK, DI_STATE = 0x45, 0x368


def following(monkeypatch, mph=30, maximum=55):
  c = Car(monkeypatch, mph=maximum)
  c.double_pull()
  c.speed = c.set_speed = mph  # slowed down behind somebody
  c.step(accel=0.0, frames=100)
  c.sent.clear()
  return c


def maximum(c):
  return round(c.CS.preapDriverMaxSpeed / 0.44704)


@pytest.mark.parametrize("silent", [(DI_STATE,), (STALK,), (DI_STATE, STALK)])
def test_no_taps_on_old_news(monkeypatch, silent):
  c = following(monkeypatch)
  c.silent = silent
  c.step(accel=0.5, frames=50)
  c.sent.clear()
  c.step(accel=0.5, frames=300)
  assert c.sent == []
  c.silent = ()
  c.step(accel=0.5, frames=300)  # and on as before
  assert set(c.sent) == {16} and c.set_speed > 30 and maximum(c) == 55


def test_cruise_goes_off_while_nothing_is_heard(monkeypatch):
  c = following(monkeypatch)
  c.silent = (DI_STATE, STALK)
  c.step(accel=0.5, frames=80)
  c.cruise = STANDBY
  c.sent.clear()
  c.step(accel=0.5, frames=100)
  c.silent = ()
  CS = c.step(accel=0.5, frames=300)
  assert c.sent == [] and CS.teslaCCNotArmed


def test_openpilot_off_ends_the_engagement_too(monkeypatch):
  c = following(monkeypatch)
  c.openpilot = False
  assert c.step(accel=0.5, frames=140).cruiseState.enabled  # selfdrived says it first
  CS = c.step(accel=0.5, frames=300)
  assert not CS.cruiseState.enabled and maximum(c) == 0
  assert c.sent == [] and c.cruise == ENABLED and c.set_speed == 30  # the car's own cruise is left alone
  c.openpilot = True
  c.double_pull()  # a fresh engagement
  assert c.CS.cruiseState.enabled and maximum(c) == 30


def test_a_slow_start_is_not_openpilot_off(monkeypatch):
  c = Car(monkeypatch, mph=50)
  c.openpilot = False
  for lever in (0, 2, 0, 2, 0):
    c.step(lever=lever, frames=10)
  c.step(frames=50)
  c.openpilot = True
  assert c.step(frames=300).cruiseState.enabled and c.cruise == ENABLED and maximum(c) == 50


def test_a_cancel_still_goes_out(monkeypatch):
  c = following(monkeypatch, mph=50)
  c.silent = (DI_STATE,)
  c.step(accel=-3.0, frames=200)
  assert CANCEL in c.sent
