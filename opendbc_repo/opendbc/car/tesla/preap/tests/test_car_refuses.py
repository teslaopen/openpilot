"""What the driver is told when the car's own cruise or speed fails (seen on the car 2026-12-24)."""
import pytest

from opendbc.car.tesla.preap.tests.test_regen_drop import IDLE, MAIN, STANDBY, Car


def pull_twice(c):
  for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
    c.step(lever=lever, frames=10)


def test_car_refuses_cruise(monkeypatch):
  c = Car(monkeypatch)
  c.refuses = True
  pull_twice(c)
  CS = c.step(frames=50)
  assert not CS.preapCruiseRefused  # still trying
  CS = c.step(frames=200)
  assert c.cruise == STANDBY and CS.preapCruiseRefused and CS.teslaCCNotArmed
  assert CS.cruiseState.enabled  # steering stays
  c.refuses = False
  c.double_pull()
  assert not c.CS.preapCruiseRefused


def test_faulted_cruise_is_refused(monkeypatch):
  c = Car(monkeypatch)
  c.refuses, c.cruise = True, 5  # FAULT
  pull_twice(c)
  c.cruise = 5
  assert c.step(frames=50).preapCruiseRefused


def test_cruise_lost_later_is_not_refused(monkeypatch):
  c = Car(monkeypatch)
  c.double_pull()
  c.cruise = STANDBY
  CS = c.step(frames=200)
  assert CS.teslaCCNotArmed and not CS.preapCruiseRefused


@pytest.mark.parametrize("mph, brake", [(10, False), (60, True)])
def test_a_pull_the_car_should_refuse(monkeypatch, mph, brake):
  c = Car(monkeypatch, mph=mph)
  c.brake = brake
  pull_twice(c)
  c.brake = False
  c.speed = 60
  assert not c.step(frames=300).preapCruiseRefused


@pytest.mark.parametrize("units", ["MPH", "KPH"])
def test_no_speed_from_the_car(monkeypatch, units):
  c = Car(monkeypatch, mph=45, units=units)
  assert not c.step(frames=300).preapNoSpeed
  c.esp_kph = 0
  assert not c.step(frames=150).preapNoSpeed
  assert c.step(frames=100).preapNoSpeed
  c.esp_kph = None
  assert not c.step(frames=5).preapNoSpeed


def test_standing_still_is_not_missing_speed(monkeypatch):
  c = Car(monkeypatch, mph=0)
  assert not c.step(frames=400).preapNoSpeed


def test_the_foot_over_cruise_is_not_cruise_off(monkeypatch):
  c = Car(monkeypatch)
  c.double_pull()
  c.pedal_now = 30.0  # the car says OVERRIDE: its cruise stays on
  for _ in range(50):
    CS = c.step()
    assert CS.gasPressed and not CS.teslaCCNotArmed
