"""Steering stays engaged in every gear; speed control works in Drive only.

Through the real car interface: CAN in, steering, EPAS and stalk frames out."""
import pytest

from opendbc.can import CANPacker
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.tests.test_regen_drop import CANCEL, ENABLED, IDLE, MAIN, STANDBY, Car

INVALID, PARK, REVERSE, NEUTRAL, DRIVE, SNA = 0, 1, 2, 3, 4, 7
GEARS = (PARK, REVERSE, NEUTRAL, DRIVE)


class SteerCar(Car):
  """Also records the steering commands, and turns the wheel where they say."""
  def __init__(self, monkeypatch, **kwargs):
    super().__init__(monkeypatch, **kwargs)
    self.want, self.wheel, self.hands, self.steer = 0.0, 0.0, 0, []
    real_update, real_apply = self.CI.update, self.CI.apply

    def update(can):
      t, msgs = can[0]
      epas = CANPacker("tesla_preap").make_can_msg("EPAS_sysStatus", 0, {"EPAS_internalSAS": -self.wheel, "EPAS_handsOnLevel": self.hands,
                                                                         "EPAS_eacStatus": 1})
      return real_update([(t, msgs + [epas])])

    def apply(CC, t):
      CC = CC.as_builder()
      CC.actuators.steeringAngleDeg = self.want
      act, sends = real_apply(CC.as_reader(), t)
      out = {addr: dat for addr, dat, _ in sends}
      if 0x488 in out:
        d = out[0x488]
        self.steer.append((d[2] >> 6, out[0x214][0] & 7, act.steeringAngleDeg))
      return act, sends
    self.CI.update, self.CI.apply = update, apply


@pytest.mark.parametrize("gear", GEARS)
def test_engages_in_every_gear(monkeypatch, gear):
  c = SteerCar(monkeypatch, mph=0 if gear == PARK else 5)
  c.gear = gear
  for lever in (IDLE, MAIN, IDLE):
    CS = c.step(lever=lever, frames=10)
  assert CS.cruiseState.enabled
  c.steer.clear()
  c.step(frames=20)
  steers = gear != REVERSE
  assert all((control, epas) == (steers, steers) for control, epas, _ in c.steer)


@pytest.mark.parametrize("gear", [PARK, REVERSE, NEUTRAL, INVALID, SNA])
def test_gear_change_keeps_steering_on_and_drops_cruise(monkeypatch, gear):
  c = SteerCar(monkeypatch)
  c.double_pull()
  c.gear = gear
  CS = c.step(accel=-1.5, frames=300)
  assert CS.cruiseState.enabled and not CS.accFaulted
  assert set(c.sent) <= {CANCEL}  # no speed step and no SET outside Drive
  known = gear in GEARS
  assert (c.cruise == STANDBY) == known
  assert (CS.preapDriverMaxSpeed == 0) == known
  # and the driver's cancel still ends all of it
  assert not c.step(lever=CANCEL, frames=40).cruiseState.enabled


@pytest.mark.parametrize("gear", GEARS)
def test_steering_override_still_ends_it(monkeypatch, gear):
  c = SteerCar(monkeypatch)
  c.double_pull()
  c.gear = gear
  assert c.step(frames=5).cruiseState.enabled
  c.hands = 3
  assert not c.step(frames=5).cruiseState.enabled
  c.hands = 0
  assert not c.step(frames=50).cruiseState.enabled


def test_unknown_gear_does_not_start_steering(monkeypatch):
  c = SteerCar(monkeypatch)
  c.gear = SNA
  for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
    assert not c.step(lever=lever, frames=10).cruiseState.enabled


@pytest.mark.parametrize("gear", [REVERSE, SNA])
def test_no_steering_command_in_reverse_and_smooth_resume(monkeypatch, gear):
  c = SteerCar(monkeypatch, mph=3)
  c.step(lever=MAIN, frames=10)
  c.step(frames=60)
  c.gear, c.wheel, c.want = gear, 0.0, 200.0
  c.step(frames=2)
  c.steer.clear()
  c.wheel = -120.0  # the driver turns the wheel to park
  c.step(frames=100)
  assert all((control, epas) == (0, 0) for control, epas, _ in c.steer)
  assert c.steer[-1][2] == pytest.approx(-120.0, abs=0.2)
  c.gear = DRIVE
  c.steer.clear()
  c.step(frames=40)
  angles = [-120.0] + [a for control, _, a in c.steer if control]
  assert len(angles) > 10
  assert max(abs(b - a) for a, b in zip(angles, angles[1:], strict=False)) <= 5.1  # starts from the wheel, no jump
  assert angles[-1] > angles[0]


def test_steering_limits_hold_in_park(monkeypatch):
  c = SteerCar(monkeypatch, mph=0)
  c.gear = PARK
  c.step(lever=MAIN, frames=10)
  c.want = 1000.0
  c.steer.clear()
  c.step(frames=300)
  angles = [a for _, _, a in c.steer]
  assert max(b - a for a, b in zip(angles, angles[1:], strict=False)) <= 5.1
  assert max(angles) <= 360.0


@pytest.mark.parametrize("gear", [PARK, REVERSE, NEUTRAL])
def test_double_pull_outside_drive_is_steering_only(monkeypatch, gear):
  c = SteerCar(monkeypatch)
  c.gear = gear
  for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
    CS = c.step(lever=lever, frames=10)
  CS = c.step(frames=200)
  assert CS.cruiseState.enabled and c.cruise == STANDBY and set(c.sent) <= {CANCEL}
  # shifting into Drive does not start cruise by itself; the next double pull does
  c.gear = DRIVE
  c.step(frames=200)
  assert c.cruise == STANDBY and set(c.sent) <= {CANCEL}
  c.double_pull()
  assert c.cruise == ENABLED


def test_cruise_fault_ends_cruise_only(monkeypatch):
  c = SteerCar(monkeypatch)
  c.double_pull()
  c.cruise = 5  # FAULT
  CS = c.step(frames=200)
  assert CS.cruiseState.enabled and not CS.accFaulted and CS.teslaCCNotArmed


def test_pedal_only_in_drive(monkeypatch):
  c = SteerCar(monkeypatch)
  monkeypatch.setattr(NAPConf, "use_pedal", property(lambda self: True))
  c.gear = NEUTRAL
  for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
    c.step(lever=lever, frames=10)
  assert c.CS.cruiseState.enabled and not c.CI.CS.enableLongControl
  c.gear = DRIVE
  c.step(frames=60)
  for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
    c.step(lever=lever, frames=10)
  assert c.CI.CS.enableLongControl
  c.gear = NEUTRAL
  CS = c.step(frames=5)
  assert CS.cruiseState.enabled and not c.CI.CS.enableLongControl


