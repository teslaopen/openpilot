"""A pre-AP car in the loop for the stalk tests: real car interface, real panda code, ten stalk
frames a second as on the car, and a stock cruise whose unknown habits can be chosen."""
import math
import time
from dataclasses import dataclass
from unittest.mock import patch

from opendbc.can import CANPacker
from opendbc.car import gen_empty_fingerprint
from opendbc.car.structs import car
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.safety.tests.libsafety import libsafety_py

IDLE, CANCEL, MAIN, UP5, DOWN5, UP, DOWN = 0, 1, 2, 4, 8, 16, 32
STANDBY, ENABLED, OVERRIDE = 1, 2, 4


@dataclass
class Habits:
  """What nobody has measured on the car."""
  snap: bool = True            # a full push goes to the next multiple of 5, else 5 exactly
  needs_idle: bool = False     # a push counts only from idle on; else every change of the lever does
  repeat_s: float = 0.0        # a held lever repeats this often, 0 = never
  same_counter: bool = False   # takes frames that repeat a counter
  gain: float = 0.30           # m/s^2 per mph
  delay_s: float = 0.2
  lag_s: float = 0.7
  regen: float = 1.0           # share of the usual


ALL_HABITS = [Habits(snap=a, needs_idle=b, repeat_s=c, same_counter=d) for a in (True, False) for b in (True, False)
              for c in (0.0, 0.25, 0.5) for d in (True, False)
              if d or not b]  # with both, engaging and our single steps would not work either, and on the car they do


class PushCar:
  def __init__(self, monkeypatch, choice=1, mph=30.0, top=None, units="MPH", habits=None, lose=None, late=None):
    monkeypatch.setattr(NAPConf, "follow_lead_enabled", property(lambda s: True))
    monkeypatch.setattr(NAPConf, "use_pedal", property(lambda s: False))
    monkeypatch.setattr(NAPConf, "stalk_push", property(lambda s: choice))
    CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)
    self.CI, self.packer = CarInterface(CP), CANPacker("tesla_preap")
    self.panda = libsafety_py.libsafety
    self.panda.init_tests()
    assert self.panda.set_safety_hooks(CP.safetyConfigs[0].safetyModel.raw, CP.safetyConfigs[0].safetyParam) == 0
    self.h, self.units = habits or Habits(), units
    self.unit = 0.44704 if units == "MPH" else 1 / 3.6   # m/s
    self.lowest = 18 if units == "MPH" else 29
    self.lose = lose or (lambda: False)                   # is this stalk frame lost?
    self.late = late or (lambda: 0.0)                     # s: our clock against the panda's, up to 9 ms either way
    self.t = self.t0 = time.time()
    self.n = self.counter = 0
    self.v, self.a, self.a_road = mph * self.unit, 0.0, 0.0
    self.cruise, self.set_speed = STANDBY, 0
    self.brake, self.pedal, self.accel = False, 0.0, None  # accel: what the planner asks, None = towards the maximum
    self.di_lever, self.di_counter, self.di_from = IDLE, -1, 0.0
    self.sets = [0.0] * 100
    self.shown = [(STANDBY, 0)] * 8
    self.log, self.sent, self.refused = [], [], []
    self.CS = None
    self.gear = 4

  @property
  def speed(self):
    return self.v / self.unit

  @property
  def maximum(self):
    return self.CS.preapDriverMaxSpeed / self.unit

  @property
  def earlier(self):
    return self.CS.preapStalkPush.earlierMax / self.unit

  @property
  def says(self):
    return str(self.CS.preapStalkPush.shown)

  # --- the car ---

  def _move(self, lever):
    if self.brake:
      return
    if self.cruise == STANDBY:
      if self.speed >= self.lowest:
        self.cruise, self.set_speed = ENABLED, round(self.speed)
      return
    if lever in (UP, DOWN):
      self.set_speed += 1 if lever == UP else -1
    elif self.h.snap:
      self.set_speed = (self.set_speed // 5 + 1) * 5 if lever == UP5 else math.ceil(self.set_speed / 5 - 1) * 5
    else:
      self.set_speed += 5 if lever == UP5 else -5
    if self.set_speed < self.lowest:
      self.cruise = STANDBY

  def drive_inverter(self, lever, counter):
    if counter == self.di_counter and not self.h.same_counter:
      return
    self.di_counter = counter
    before, self.di_lever = self.di_lever, lever
    if lever == CANCEL:
      self.cruise = STANDBY
    elif lever == MAIN and before != MAIN:
      if self.cruise == STANDBY and self.set_speed and not self.brake and self.speed >= self.lowest:
        self.cruise = ENABLED
    elif lever in (UP, DOWN, UP5, DOWN5):
      deeper = (before, lever) in ((UP, UP5), (DOWN, DOWN5))
      if before == IDLE or deeper or (before != lever and not self.h.needs_idle):
        self._move(lever)
        self.di_from = self.t + 0.5
      elif before == lever and self.h.repeat_s and self.t >= self.di_from:
        self._move(lever)
        self.di_from = self.t + self.h.repeat_s
      elif self.h.needs_idle and before == CANCEL:
        self.di_lever = CANCEL

  def _physics(self):
    self.sets = self.sets[1:] + [float(self.set_speed)]
    v = max(self.v, 1.0)
    lift = -(min(22.7 / v, 1.5) * self.h.regen + 0.06 + 0.00025 * v * v)
    if self.brake:
      want, lag = -3.0, 0.2
    elif self.pedal:
      want, lag = 1.5, 0.3
    elif self.cruise == ENABLED:
      mph = (self.sets[-1 - int(self.h.delay_s * 100)] * self.unit - self.v) / 0.44704
      want, lag = max(lift, -1.0, min(0.65, self.h.gain * mph)), self.h.lag_s
    else:
      want, lag = lift, 0.3
    self.a += (want + self.a_road - self.a) * 0.01 / lag
    self.v = max(0.0, self.v + self.a * 0.01)

  # --- the loop ---

  def step(self, lever=IDLE, frames=1):
    make = lambda name, values: self.packer.make_can_msg(name, 0, values)  # noqa: E731
    for _ in range(frames):
      self.t += 0.01
      self.n += 1
      if self.brake:
        self.cruise = STANDBY
      self._physics()
      msgs = []
      if self.n % 10 == 3:
        self.counter = (self.counter + 1) % 16
        self.drive_inverter(lever, self.counter)
        if not self.lose():
          msgs.append(make("STW_ACTN_RQ", {"SpdCtrlLvr_Stat": lever, "DTR_Dist_Rq": 255, "VSL_Enbl_Rq": 1, "MC_STW_ACTN_RQ": self.counter}))
      if self.n % 10 == 8:
        self.shown.append((OVERRIDE if self.cruise == ENABLED and self.pedal else self.cruise, self.set_speed))
      state, shown_set = self.shown[-1]
      msgs += [make("DI_state", {"DI_cruiseState": state, "DI_cruiseSet": shown_set, "DI_speedUnits": 0 if self.units == "MPH" else 1}),
               make("DI_torque1", {"DI_pedalPos": self.pedal or (20 if self.cruise == ENABLED else 0)}), make("DI_torque2", {"DI_gear": self.gear}),
               make("BrakeMessage", {"driverBrakeStatus": 2 if self.brake else 1}), make("ESP_B", {"ESP_vehicleSpeed": self.v * 3.6}),
               make("GTW_carState", {})]
      self.panda.set_timer(int((self.t - self.t0) * 1e6) + 1_000_000)
      for addr, dat, bus in msgs:
        self.panda.safety_rx_hook(libsafety_py.make_CANPacket(addr, bus, dat))
      with patch("time.time", return_value=self.t + self.late()):
        CS = self.CS = self.CI.update([(int(self.t * 1e9), msgs)])
        CC = car.CarControl.new_message(enabled=bool(CS.cruiseState.enabled), latActive=True,
                                        longActive=bool(CS.cruiseState.enabled and not CS.gasPressed))
        CC.actuators.accel = self.accel if self.accel is not None else max(-1.0, min(0.6, 0.35 * (CS.preapDriverMaxSpeed - self.v)))
        _, sends = self.CI.apply(CC.as_reader(), int(self.t * 1e9))
      for addr, dat, bus in sends:
        if addr != 0x45:
          continue
        x = dat[0] & 0x3F
        if not self.panda.safety_tx_hook(libsafety_py.make_CANPacket(addr, bus, dat)):
          self.refused.append((self.n, x))
          continue
        self.sent.append((self.n, x))
        self.drive_inverter(x, dat[6] >> 4)
      self.log.append((self.n, lever, self.cruise, self.set_speed, self.speed, self.maximum, str(CS.preapStalkPush.shown)))
    return self.CS

  def engage(self, maximum=None):
    """maximum: the driver's, with the car now slower than that, as behind slower traffic."""
    now = self.v
    if maximum:
      self.v = maximum * self.unit
    for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
      self.step(lever, 10)
    self.step(frames=400)
    assert self.cruise == ENABLED and self.CS.cruiseState.enabled
    if maximum:
      self.v, self.a, self.set_speed = now, 0.0, round(now / self.unit)
      self.sets = [float(self.set_speed)] * 100
      asked, self.accel = self.accel, 0.0
      self.step(frames=60)
      self.accel = asked
    self.clear()

  def clear(self):
    self.log, self.sent = [], []

  def push(self, lever, seconds):
    """Through the first detent, as a hand does it."""
    first = UP if lever in (UP, UP5) else DOWN
    if lever != first:
      self.step(first, 10)
    self.step(lever, max(10, round(seconds * 100)))
