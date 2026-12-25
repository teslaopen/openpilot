"""Stoplights: cruise goes off, steering stays, and cruise comes back by itself after the stop."""
import pytest

from opendbc.car.tesla.preap.tests.test_regen_drop import CANCEL, ENABLED, MAIN, STANDBY, UP, Car


def drive_up_to_a_light(monkeypatch, mph=45, brake=True, units="MPH"):
  """Slowing for a light until the car stands, the driver finishing the stop."""
  c = Car(monkeypatch, mph=mph, units=units)
  c.double_pull()
  c.stop_ahead = True
  k = 1.0 if units == "MPH" else 1.609344
  while c.speed > 0:
    if brake and c.speed < 20 * k:
      c.brake = True
    c.step(accel=-1.2, frames=10)
    if c.cruise == STANDBY:
      c.speed = max(0, c.speed - 0.3 * k)
  c.brake = brake
  assert c.cruise == STANDBY
  return c


def drive_off(c, to=30, gas=True):
  """The light turns green: the driver accelerates, then lets go of the pedal."""
  c.stop_ahead, c.brake, c.gas = False, False, gas
  seen = set()
  while c.speed < to:
    c.speed += 0.1
    seen.add(str(c.step(accel=0.0, frames=2).preapCruiseReturn))
  c.gas = False
  return seen


def test_cruise_goes_off_for_a_light_and_steering_stays(monkeypatch):
  c = Car(monkeypatch, mph=45)
  c.double_pull()
  c.stop_ahead = True
  CS = c.step(accel=-1.0, frames=300)
  assert CANCEL in c.sent and c.cruise == STANDBY
  assert CS.cruiseState.enabled and str(CS.preapCruiseReturn) == "slowingStop" and not CS.teslaCCNotArmed


def test_a_short_false_stop_keeps_cruise(monkeypatch):
  c = Car(monkeypatch, mph=60)
  c.double_pull()
  c.stop_ahead = True
  c.step(accel=-0.9, frames=120)
  c.stop_ahead = False
  c.step(accel=0.3, frames=300)
  assert CANCEL not in c.sent and c.cruise == ENABLED


@pytest.mark.parametrize("units, mph, to", [("MPH", 45, 30), ("KPH", 72, 48)])
def test_cruise_comes_back_after_the_light(monkeypatch, units, mph, to):
  c = drive_up_to_a_light(monkeypatch, mph=mph, units=units)
  CS = c.step(accel=-2.0, frames=20000)     # more than three minutes of red
  assert CS.cruiseState.enabled and str(CS.preapCruiseReturn) == "waiting"
  c.sent.clear()
  seen = drive_off(c, to)
  assert seen >= {"waiting", "ready"} and c.sent == []  # nothing is sent while the driver accelerates
  states = [str(c.step(accel=0.5).preapCruiseReturn) for _ in range(100)]
  assert c.cruise == ENABLED and round(c.set_speed) == round(to)  # holds the speed it had
  assert "back" in states and states[-1] == "none"
  for _ in range(3000):                      # and back up to the speed from before the light, not past it
    c.speed += (c.set_speed - c.speed) * 0.01
    CS = c.step(accel=0.5)
  assert c.set_speed == mph and CANCEL not in c.sent and CS.cruiseState.enabled


def test_steps_down_again_behind_a_slow_car_after_the_light(monkeypatch):
  c = drive_up_to_a_light(monkeypatch)
  drive_off(c)
  c.step(accel=-0.2, frames=60)
  assert c.cruise == ENABLED and c.set_speed in (29, 30)
  c.step(accel=-0.6, frames=300)
  assert c.set_speed < 30


def test_not_below_18_mph(monkeypatch):
  c = drive_up_to_a_light(monkeypatch)
  c.sent.clear()
  drive_off(c, to=17)
  c.step(accel=0.5, frames=1000)
  assert c.sent == [] and c.cruise == STANDBY


def test_creeping_up_and_braking_again_keeps_waiting(monkeypatch):
  c = drive_up_to_a_light(monkeypatch)
  for _ in range(3):
    drive_off(c, to=10)
    c.brake, c.stop_ahead = True, True
    c.step(accel=-1.0, frames=400)
    c.speed = 0
  drive_off(c)
  c.step(accel=0.5, frames=60)
  assert c.cruise == ENABLED


def test_brake_after_the_light_keeps_cruise_off(monkeypatch):
  c = drive_up_to_a_light(monkeypatch)
  c.step(accel=-1.0, frames=500)
  drive_off(c, to=28)
  c.gas, c.brake = False, True
  c.step(accel=0.0, frames=400)
  c.brake = False
  c.sent.clear()
  CS = c.step(accel=0.5, frames=1000)
  assert c.sent == [] and c.cruise == STANDBY and str(CS.preapCruiseReturn) == "none" and CS.teslaCCNotArmed


@pytest.mark.parametrize("how", ["cancel", "single pull", "out of Drive", "steering"])
def test_what_else_ends_the_wait(monkeypatch, how):
  c = drive_up_to_a_light(monkeypatch)
  if how == "cancel":
    c.step(lever=CANCEL, frames=10)
  elif how == "single pull":
    c.step(lever=MAIN, frames=10)
  elif how == "out of Drive":
    c.gear = 1
    c.step(frames=10)
    c.gear = 4
  else:
    c.CI.CS.engagement.handle_steering_disengage(True)
  c.step(frames=100)
  drive_off(c)
  c.sent.clear()
  c.step(accel=0.5, frames=1000)
  assert UP not in c.sent and c.cruise == STANDBY


def test_ordinary_braking_still_needs_a_pull(monkeypatch):
  c = Car(monkeypatch, mph=60)
  c.double_pull()
  c.brake = True
  c.step(accel=0.0, frames=100)
  c.brake = False
  c.sent.clear()
  CS = c.step(accel=0.5, frames=2000)
  assert c.sent == [] and c.cruise == STANDBY and CS.teslaCCNotArmed


def test_accelerator_after_a_hard_slowdown_only_pauses(monkeypatch):
  # no stop planned: our own cancel in a hard slowdown, then the driver's foot
  c = Car(monkeypatch, mph=60)
  c.double_pull()
  c.step(accel=-2.5, frames=70)
  assert c.cruise == STANDBY
  c.gas = True
  c.step(accel=0.0, frames=50)
  assert c.cruise == STANDBY
  c.gas = False
  c.step(accel=0.5, frames=30)
  assert c.cruise == ENABLED


def test_brake_first_and_the_light_seen_later(monkeypatch):
  c = Car(monkeypatch, mph=45)
  c.double_pull()
  c.brake = True
  c.step(accel=0.0, frames=500)
  c.stop_ahead, c.speed = True, 5
  c.step(accel=-1.0, frames=100)
  c.speed = 0
  c.step(accel=-1.0, frames=3000)
  drive_off(c)
  c.step(accel=0.5, frames=60)
  assert c.cruise == ENABLED


def test_two_short_false_stops_near_regen_distance_keep_cruise(monkeypatch):
  # a stop where regen would be needed soon: 1.2 s of it, twice, took the car from 54 to 24 mph
  c = Car(monkeypatch, mph=54)
  c.double_pull()
  for _ in range(2):
    c.stop_ahead, c.targets = True, [220.0, 0.0, 0.0, 0.0]
    c.step(accel=-1.0, frames=120)
    c.stop_ahead, c.targets = False, []
    c.step(accel=0.3, frames=600)
  assert CANCEL not in c.sent and c.cruise == ENABLED and c.set_speed >= 52


def test_a_real_stop_still_ends_cruise_soon(monkeypatch):
  c = Car(monkeypatch, mph=54)
  c.double_pull()
  c.stop_ahead, c.targets = True, [220.0, 0.0, 0.0, 0.0]
  c.step(accel=-1.0, frames=220)
  assert CANCEL in c.sent and c.cruise == STANDBY


def test_cruise_is_back_soon_after_a_false_stop(monkeypatch):
  c = Car(monkeypatch, mph=54)
  c.double_pull()
  c.stop_ahead, c.targets = True, [220.0, 0.0, 0.0, 0.0]
  c.step(accel=-1.0, frames=300)
  assert c.cruise == STANDBY
  c.speed = 50
  c.stop_ahead, c.targets = False, []
  c.step(accel=0.3, frames=120)
  assert c.cruise == ENABLED


def test_a_stop_the_model_never_planned(monkeypatch):
  # the driver brakes to a stand behind something the model did not see: cruise comes back after it all the same
  c = Car(monkeypatch, mph=45)
  c.double_pull()
  c.brake = True
  while c.speed > 0:
    c.speed = max(0, c.speed - 0.05)
    c.step(accel=0.0)
  c.step(frames=1000)
  drive_off(c)
  c.step(accel=0.5, frames=100)
  assert c.cruise == ENABLED and round(c.set_speed) == 30
  assert round(c.CS.preapDriverMaxSpeed / 0.44704) == 45
