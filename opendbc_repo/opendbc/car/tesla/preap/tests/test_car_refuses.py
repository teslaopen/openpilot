"""What the driver is told when the car's own cruise or speed fails (seen on the car 2026-12-24)."""
import pytest

from opendbc.car.tesla.preap.tests.test_regen_drop import ENABLED, IDLE, MAIN, STANDBY, UP, Car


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


@pytest.mark.parametrize("state", [5, 6])  # FAULT, PRE_FAULT
def test_nothing_is_pressed_while_cruise_has_a_fault(monkeypatch, state):
  c = Car(monkeypatch)
  c.double_pull()
  c.step(accel=-2.5, frames=70)  # we cancelled, and would switch it on again
  c.refuses, c.cruise = True, state
  c.sent.clear()
  CS = c.step(accel=0.5, frames=1500)
  assert c.sent == [] and CS.cruiseState.enabled
  assert CS.preapCruiseRefused and CS.preapCarCruise == state and str(CS.preapCruiseReturn) == "none" and not CS.preapCruiseDropped
  for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
    c.cruise = state
    c.step(lever=lever, frames=10)
  c.cruise = state
  c.step(frames=300)
  assert UP not in c.sent


def test_after_a_fault_only_the_driver_switches_cruise_on(monkeypatch):
  c = Car(monkeypatch)
  c.double_pull()
  c.step(accel=-2.5, frames=70)
  c.refuses, c.cruise = True, 5
  c.step(accel=-0.5, frames=100)
  c.refuses, c.cruise = False, STANDBY
  c.sent.clear()
  CS = c.step(accel=0.5, frames=1500)
  assert c.sent == [] and CS.teslaCCNotArmed and not CS.preapCruiseRefused and str(CS.preapCruiseReturn) == "none"
  c.double_pull()
  c.step(accel=-2.5, frames=70)
  assert c.cruise == STANDBY
  c.step(accel=0.5, frames=500)
  assert c.cruise == ENABLED


def test_the_brake_alarm_works_during_a_fault(monkeypatch):
  c = Car(monkeypatch)
  c.double_pull()
  c.step(accel=-2.5, frames=70)
  c.refuses, c.cruise = True, 5
  assert c.step(accel=-2.5, frames=100).preapBrakeNow


def test_the_brake_alarm_watches_on_when_cruise_faults_on_the_highway(monkeypatch):
  c = Car(monkeypatch)
  c.double_pull()
  c.refuses, c.cruise = True, 5
  assert not c.step(accel=0.0, frames=100).preapBrakeNow
  assert c.step(accel=-2.5, frames=100).preapBrakeNow
  assert UP not in c.sent and not c.CS.preapCruiseDropped and c.CS.preapCruiseRefused


@pytest.mark.parametrize("units, low, enough", [("MPH", 12, 19), ("KPH", 20, 30)])
def test_no_set_below_what_cruise_can_hold(monkeypatch, units, low, enough):
  c = Car(monkeypatch, mph=low, units=units)
  pull_twice(c)
  c.step(frames=100)
  assert UP not in c.sent and c.CS.cruiseState.enabled
  c = Car(monkeypatch, mph=enough, units=units)
  c.double_pull()
