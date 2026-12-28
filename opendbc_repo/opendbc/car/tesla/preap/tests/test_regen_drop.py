"""Hard slowdown through the real car interface: CAN in, stalk frames out."""
import math
import time
from unittest.mock import patch  # noqa: TID251

from opendbc.can import CANPacker
from opendbc.car import gen_empty_fingerprint
from opendbc.car.structs import car
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.preap.nap_conf import NAPConf

IDLE, CANCEL, MAIN, UP, DOWN = 0, 1, 2, 16, 32
STANDBY, ENABLED, OVERRIDE = 1, 2, 4


class Car:
  """100 Hz loop with a stock cruise that obeys the stalk."""
  def __init__(self, monkeypatch, mph=60, units="MPH", echo=True):
    monkeypatch.setattr(NAPConf, "follow_lead_enabled", property(lambda self: True))
    monkeypatch.setattr(NAPConf, "use_pedal", property(lambda self: False))
    CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)
    self.CI, self.packer = CarInterface(CP), CANPacker("tesla_preap")
    self.speed, self.units, self.echo = mph, units, echo
    self.cruise, self.set_speed, self.t, self.sent, self.pending = STANDBY, 0, time.time(), [], []
    self.brake, self.body = False, {}  # body: GTW_carState signals
    self.gear = 4  # Drive
    self.gas, self.stop_ahead = False, False
    self.targets = []
    self.follow_speed = 0.0  # m/s, holds the chosen gap
    self.pedal_now = None  # percent, instead of gas
    self.refuses_under_foot = False
    self.deaf = False  # cruise stays on and takes no step
    self.openpilot, self.silent = True, ()  # selfdrived is on; messages of the car that are missing
    self.refuses, self.esp_kph = False, None  # stock cruise never comes on; ESP_B speed if not the real one

  def step(self, accel=0.0, lever=IDLE, frames=1):
    for _ in range(frames):
      self.t += 0.01
      if self.brake:
        self.cruise = STANDBY
      kph = self.speed * (1.609344 if self.units == "MPH" else 1.0)
      # our own frame comes back on the bus, as the car's gateway may do
      levers = [lever] + (self.pending if self.echo else [])
      self.pending = []
      msgs = [self.packer.make_can_msg("STW_ACTN_RQ", 0, {"SpdCtrlLvr_Stat": x, "DTR_Dist_Rq": 255, "MC_STW_ACTN_RQ": i}) for i, x in enumerate(levers)]
      msgs += [self.packer.make_can_msg("DI_state", 0, {"DI_cruiseState": OVERRIDE if self.cruise == ENABLED and self.foot_over_cruise() else self.cruise, "DI_cruiseSet": self.set_speed,
                                                       "DI_speedUnits": 0 if self.units == "MPH" else 1, "DI_digitalSpeed": round(self.speed)}),
               self.packer.make_can_msg("DI_torque1", 0, {"DI_pedalPos": self._pedal()}),
               self.packer.make_can_msg("DI_torque2", 0, {"DI_gear": self.gear, "DI_vehicleSpeed": kph / 1.609344}),
               self.packer.make_can_msg("BrakeMessage", 0, {"driverBrakeStatus": 2 if self.brake else 1}),
               self.packer.make_can_msg("ESP_B", 0, {"ESP_vehicleSpeed": kph if self.esp_kph is None else self.esp_kph}),
               self.packer.make_can_msg("GTW_carState", 0, self.body)]
      msgs = [m for m in msgs if m[0] not in self.silent]
      with patch("time.time", return_value=self.t):
        CS = self.CI.update([(int(self.t * 1e9), msgs)])
        CC = car.CarControl.new_message(enabled=self.openpilot, latActive=self.openpilot, longActive=bool(self.openpilot and CS.cruiseState.enabled and not CS.gasPressed))
        CC.preapStopAhead = self.stop_ahead
        CC.preapStopTargets = self.targets
        CC.preapFollowSpeed = self.follow_speed
        CC.actuators.accel = accel
        _, sends = self.CI.apply(CC.as_reader(), int(self.t * 1e9))
      for addr, dat, bus in sends:
        if addr == 0x45:
          x = dat[0] & 0x3F
          self.sent.append(x)
          self.pending.append(x)
          if x == CANCEL:
            self.cruise = STANDBY
          elif x == UP and self.cruise == STANDBY:
            if not self.refuses and not (self.foot_over_cruise() and self.refuses_under_foot) and self.speed * (1.0 if self.units == "MPH" else 0.6214) >= 18:
              self.cruise, self.set_speed = ENABLED, round(self.speed)
          elif self.cruise == ENABLED and not self.deaf:
            self.set_speed += 1 if x == UP else -1
    self.CS = CS
    return CS

  def foot_over_cruise(self):
    return self.pedal_now is not None and self.pedal_now > 2

  def _pedal(self):
    if self.pedal_now is not None and (self.cruise != ENABLED or self.foot_over_cruise()):
      return self.pedal_now
    return 20 if self.gas or self.cruise == ENABLED else 0

  def double_pull(self):
    for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
      self.step(lever=lever, frames=10)
    self.step(frames=100)
    assert self.cruise == ENABLED and self.CS.cruiseState.enabled
    self.sent.clear()


def test_hard_slowdown_cancels_cruise_and_keeps_steering(monkeypatch):
  c = Car(monkeypatch)
  c.double_pull()
  CS = c.step(accel=-2.5, frames=70)
  assert c.sent[-1] == CANCEL and c.cruise == STANDBY
  assert CS.cruiseState.enabled               # our cancel echoed back is not the driver's: steering stays
  assert CS.preapCruiseDropped and CS.preapBrakeNow
  sent = len(c.sent)
  CS = c.step(accel=-2.5, frames=500)
  assert len(c.sent) == sent and c.cruise == STANDBY  # nothing switches cruise back on
  assert CS.cruiseState.enabled and CS.preapBrakeNow
  assert not CS.teslaCCNotArmed               # "cruise is off" must not compete with it
  c.brake = True
  CS = c.step(accel=-2.5, frames=5)
  assert not CS.preapBrakeNow and not CS.preapCruiseDropped and CS.cruiseState.enabled
  c.brake = False
  assert c.step(frames=5).teslaCCNotArmed     # now say how to resume
  c.double_pull()
  assert not c.CS.preapCruiseDropped


def test_alarm_goes_by_the_distance_when_regen_slows_the_car(monkeypatch):
  c = Car(monkeypatch, mph=30)
  c.double_pull()
  c.targets = [150.0, 0.0, 0.0, 0.0]
  c.step(accel=-2.5, frames=70)
  assert c.cruise == STANDBY
  c.speed = 18
  loud = []
  while c.speed > 6 and c.targets[0] > 5:
    c.speed -= 0.01 * 2.0  # about 0.9 m/s^2, less than the plan asks
    c.targets[0] -= c.speed * 0.447 * 0.01
    loud.append(c.step(accel=-1.6).preapBrakeNow)
  assert not any(loud)
  assert c.CS.preapCruiseDropped and c.CS.cruiseState.enabled
  c.targets = [8.0, 0.0, 0.0, 0.0]  # too close for regen: now it shouts
  c.speed = 15
  assert c.step(accel=-1.6, frames=20).preapBrakeNow
  c.targets = [math.nan, 0.0, 0.0, 0.0]  # nothing usable: as before, by the missing slowdown
  assert c.step(accel=-1.6, frames=300).preapBrakeNow


def test_the_speed_that_holds_the_gap_reaches_cruise(monkeypatch):
  for units, to_units in (("MPH", 2.23694), ("KPH", 3.6)):
    c = Car(monkeypatch, mph=60 if units == "MPH" else 96, units=units)
    c.double_pull()
    before = c.set_speed
    c.follow_speed = (before - 3) / to_units
    c.step(frames=300)  # this car doesn't change its speed: longer, and that would count as its own way of keeping a speed
    assert c.set_speed == before - 3 and c.cruise == ENABLED


def test_no_step_after_the_cancel(monkeypatch):
  c = Car(monkeypatch)
  c.double_pull()
  c.step(accel=-1.6, frames=300)
  assert DOWN in c.sent[:-1] or c.sent == [CANCEL]
  assert c.sent.count(CANCEL) == 1 and c.sent[-1] == CANCEL


def test_planner_can_ask_for_more_than_regen(monkeypatch):
  c = Car(monkeypatch)
  assert CarInterface.get_pid_accel_limits(c.CI.CP, 20.0, 30.0)[0] == -3.5
  monkeypatch.setattr(NAPConf, "use_pedal", property(lambda self: True))
  CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)
  assert CarInterface.get_pid_accel_limits(CP, 20.0, 30.0)[0] == -1.5  # the pedal really sends it
