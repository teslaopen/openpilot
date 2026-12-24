"""Automatic wipes and dipped beams: real car interface and real panda code, CAN in, frames out."""
import random
import time
from unittest.mock import patch

import pytest

from opendbc.can import CANPacker, CANParser
from opendbc.car import gen_empty_fingerprint
from opendbc.car.structs import car
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.teslacan import TeslaCANPreAP, _crc8_1d
from opendbc.car.tesla.values import CANBUS
from opendbc.safety.tests.libsafety import libsafety_py

IDLE, CANCEL, MAIN, UP, DOWN = 0, 1, 2, 16, 32
STANDBY, ENABLED = 1, 2


class Rig:
  """100 Hz. The stalk module sends ten frames a second, each with the next counter, as on the car."""
  def __init__(self, monkeypatch, wipers=True, beams=True, report=True):
    monkeypatch.setattr(NAPConf, "follow_lead_enabled", property(lambda s: True))
    monkeypatch.setattr(NAPConf, "use_pedal", property(lambda s: False))
    monkeypatch.setattr(NAPConf, "auto_wipers", property(lambda s: self.wipers))
    monkeypatch.setattr(NAPConf, "auto_beams", property(lambda s: self.beams_on))
    self.wipers, self.beams_on, self.report = wipers, beams, report
    CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)
    self.CI, self.packer = CarInterface(CP), CANPacker("tesla_preap")
    self.parser = CANParser("tesla_preap", [("STW_ACTN_RQ", 0), ("DAS_bodyControls", 0)], 0)
    self.panda = libsafety_py.libsafety
    self.panda.init_tests()
    assert self.panda.set_safety_hooks(CP.safetyConfigs[0].safetyModel.raw, CP.safetyConfigs[0].safetyParam) == 0
    self.t = self.t0 = time.time()
    self.n, self.counter = 0, 0
    self.speed, self.cruise, self.set_speed, self.gear = 60, STANDBY, 0, 4
    self.stalk = {"DTR_Dist_Rq": 255, "VSL_Enbl_Rq": 1, "WprSw6Posn": 2}
    self.lamp_high = False
    self.wipe_count, self.beams = 0, "none"
    self.wipes, self.cruise_frames, self.beam_frames, self.refused = [], [], [], []

  def rx(self, msgs):
    self.panda.set_timer(int((self.t - self.t0) * 1e6) + 1_000_000)
    for addr, dat, bus in msgs:
      self.panda.safety_rx_hook(libsafety_py.make_CANPacket(addr, bus, dat))

  def step(self, lever=IDLE, frames=1, accel=0.0):
    for _ in range(frames):
      self.t += 0.01
      self.n += 1

      def make(name, values):
        return self.packer.make_can_msg(name, 0, values)

      msgs = []
      if self.n % 10 == 3:
        self.counter = (self.counter + 1) % 16
        msgs.append(make("STW_ACTN_RQ", {**self.stalk, "SpdCtrlLvr_Stat": lever, "MC_STW_ACTN_RQ": self.counter}))
        self.last_stalk = msgs[-1][1]
      if self.report and self.n % 20 == 0:
        msgs.append(make("BODY_R1", {"HiBm_On": self.lamp_high}))
      msgs += [make("DI_state", {"DI_cruiseState": self.cruise, "DI_cruiseSet": self.set_speed}),
               make("DI_torque1", {"DI_pedalPos": 20 if self.cruise == ENABLED else 0}), make("DI_torque2", {"DI_gear": self.gear}),
               make("BrakeMessage", {"driverBrakeStatus": 1}), make("ESP_B", {"ESP_vehicleSpeed": self.speed * 1.609344}), make("GTW_carState", {})]
      self.rx(msgs)
      with patch("time.time", return_value=self.t):
        CS = self.CI.update([(int(self.t * 1e9), msgs)])
        CC = car.CarControl.new_message(enabled=True, latActive=True, longActive=bool(CS.cruiseState.enabled and not CS.gasPressed))
        CC.actuators.accel, CC.preapWipeCount, CC.preapBeams = accel, self.wipe_count, self.beams
        _, sends = self.CI.apply(CC.as_reader(), int(self.t * 1e9))
      for addr, dat, bus in sends:
        if addr not in (0x45, 0x3E9):
          continue
        if not self.panda.safety_tx_hook(libsafety_py.make_CANPacket(addr, bus, dat)):
          self.refused.append((self.n, addr, dat.hex()))
          continue
        if addr == 0x3E9:
          self.beam_frames.append((self.n, dat))
          continue
        assert _crc8_1d(dat[:7]) == dat[7]
        x = dat[0] & 0x3F
        if x == IDLE:
          self.wipes.append((self.n, dat))
          continue
        self.cruise_frames.append((self.n, x, dat))
        if x == CANCEL:
          self.cruise = STANDBY
        elif x == UP and self.cruise == STANDBY:
          self.cruise, self.set_speed = ENABLED, round(self.speed)
        elif self.cruise == ENABLED:
          self.set_speed += 1 if x == UP else -1
      self.CS = CS

  def wipe(self):
    self.wipe_count = (self.wipe_count + 1) % 256

  def double_pull(self):
    for lever in (IDLE, MAIN, IDLE, MAIN, IDLE):
      self.step(lever, 10)
    self.step(frames=100)
    assert self.cruise == ENABLED and self.CS.cruiseState.enabled


# --- wipers ---

def test_one_wipe_is_the_drivers_frame_with_the_button_pressed(monkeypatch):
  r = Rig(monkeypatch)
  r.step(frames=150)
  r.wipe()
  r.step(frames=300)
  assert len(r.wipes) == 1 and not r.refused and not r.cruise_frames
  dat, real = r.wipes[0][1], bytes.fromhex("40ff000000000200")
  assert dat[0] == 0x40 and dat[2] == real[2] | 0x10 and dat[1] == 0xFF and dat[3:6] == b"\0\0\0" and dat[6] & 0xF == 2
  assert r.CS.preapBody.ourWipes == 1 and r.CS.preapBody.driverWipes == 0


def test_logged_stalk_frame_is_copied_bit_for_bit():
  # a frame logged on the car: lever idle, 0xff follow dial, beam lever 1, wiper switch 2
  real = bytes.fromhex("40ff04000000c267")
  parser = CANParser("tesla_preap", [("STW_ACTN_RQ", 0)], 0)
  parser.update([(1, [(0x45, real, 0)])])
  dat = TeslaCANPreAP({CANBUS.party: CANPacker("tesla_preap")}).create_wipe_request(0, dict(parser.vl["STW_ACTN_RQ"]))[1]
  assert dat[:7].hex() == "40ff14000000d2"


def test_no_wipe_when_off_parked_or_the_driver_is_wiping(monkeypatch):
  for change in ({"wipers": False}, {"gear": 1}, {"stalk": {"WprSw6Posn": 5}}, {"stalk": {"WprWashSw_Psd": 2}}):
    r = Rig(monkeypatch)
    for k, v in change.items():
      setattr(r, k, {**r.stalk, **v} if k == "stalk" else v)
    r.step(frames=150)
    r.wipe()
    r.step(frames=300)
    assert not r.wipes and not r.refused, change


def test_restarted_camera_process_does_not_wipe(monkeypatch):
  r = Rig(monkeypatch)
  r.wipe_count = 9
  r.step(frames=150)
  r.wipe_count = 0
  r.step(frames=300)
  assert not r.wipes


def test_wipe_waits_for_the_cruise_lever_and_is_dropped_after_a_second(monkeypatch):
  r = Rig(monkeypatch)
  r.step(frames=100)
  r.step(MAIN, 20)
  r.wipe()
  r.step(frames=300)
  assert not r.wipes


@pytest.mark.parametrize("seed", range(4))
def test_wipes_change_nothing_about_cruise(monkeypatch, seed):
  """The same drive with and without a wipe every two seconds: same cruise frames at the same times."""
  def drive(wiping):
    rnd = random.Random(seed)
    r = Rig(monkeypatch, wipers=wiping)
    r.double_pull()
    for k in range(60):
      if rnd.random() < .5:
        r.wipe()
      r.step(accel=rnd.choice((-3.0, -1.2, -.6, -.2, 0, .3, .6)), frames=rnd.randrange(20, 160))
      if k % 20 == 19:
        r.step(CANCEL, 20)
        assert not r.CS.cruiseState.enabled
        r.step(frames=100)
        r.double_pull()
      r.speed += .3 * (r.set_speed - r.speed) if r.cruise == ENABLED else 0
    return r
  a, b = drive(False), drive(True)
  assert len(b.wipes) >= 8 and not a.wipes
  # the few set speed steps the panda refuses in this drive are the same ones
  assert [(n, addr, dat[:2]) for n, addr, dat in a.refused] == [(n, addr, dat[:2]) for n, addr, dat in b.refused]
  assert [f[:2] for f in a.cruise_frames] == [f[:2] for f in b.cruise_frames] and len(a.cruise_frames) > 20
  # a cruise frame right after a wipe must not repeat its counter: the car would skip it
  for n, _, dat in b.cruise_frames:
    for m, wipe in b.wipes:
      assert not (0 <= n - m < 20 and dat[6] >> 4 == wipe[6] >> 4)


def test_cancel_goes_out_as_fast_as_without_a_wipe(monkeypatch):
  for offset in range(12):
    times = []
    for wiping in (False, True):
      r = Rig(monkeypatch, wipers=wiping)
      r.double_pull()
      r.step(frames=200 + offset)
      r.wipe()
      r.step(frames=6)
      r.cruise_frames.clear()
      start = r.n
      r.step(accel=-3.4, frames=120)
      times.append(next(n for n, x, _ in r.cruise_frames if x == CANCEL) - start)
    assert times[0] == times[1]


# --- beams ---

def test_dips_only_while_the_lever_is_at_high(monkeypatch):
  r = Rig(monkeypatch)
  r.beams = "dip"
  r.step(frames=300)
  assert not r.beam_frames                       # lever at low: nothing to do
  r.stalk["HiBmLvr_Stat"] = 1
  r.step(frames=300)
  assert 5 <= len(r.beam_frames) <= 8 and not r.refused
  for i, (_, dat) in enumerate(r.beam_frames):
    assert dat[0] == 0xF1 and dat[1] == 0x14 and dat[2:6] == b"\0" * 4 and dat[6] == (i % 16) << 4
    assert dat[7] == (0xE9 + 0x03 + sum(dat[:7])) & 0xFF
  r.stalk["HiBmLvr_Stat"] = 0
  r.step(frames=20)
  r.beam_frames.clear()
  r.step(frames=300)
  assert not r.beam_frames


def test_never_asks_for_high_beams(monkeypatch):
  r = Rig(monkeypatch)
  r.stalk["HiBmLvr_Stat"] = 1
  rnd = random.Random(1)
  for _ in range(100):
    r.beams = rnd.choice(("none", "dip", "clear"))
    r.step(frames=rnd.randrange(1, 90))
  assert not r.refused and len(r.beam_frames) > 30
  assert {(dat[1] >> 2) & 3 for _, dat in r.beam_frames} == {0, 1}


def test_dip_goes_out_at_once_and_nothing_is_sent_before_the_first(monkeypatch):
  r = Rig(monkeypatch)
  r.stalk["HiBmLvr_Stat"] = 1
  r.beams = "clear"
  r.step(frames=300)
  assert not r.beam_frames
  r.beams = "dip"
  start = r.n
  r.step(frames=30)
  assert r.beam_frames[0][0] - start <= 2
  r.beams = "clear"
  r.step(frames=300)
  assert (r.beam_frames[-1][1][1] >> 2) & 3 == 0


def test_warns_when_the_car_does_not_dip(monkeypatch):
  r = Rig(monkeypatch)
  r.stalk["HiBmLvr_Stat"], r.lamp_high, r.beams = 1, True, "dip"
  r.step(frames=190)
  assert not r.CS.preapBody.beamsNotDipping
  r.step(frames=50)
  assert r.CS.preapBody.beamsNotDipping and r.CS.preapBody.reported
  r.lamp_high = False
  r.step(frames=30)
  assert not r.CS.preapBody.beamsNotDipping
  can_valid = r.CS.canValid
  # a car that never reports its lamps: no claim either way, and no CAN error
  r = Rig(monkeypatch, report=False)
  r.stalk["HiBmLvr_Stat"], r.beams = 1, "dip"
  r.step(frames=400)
  assert not r.CS.preapBody.beamsNotDipping and not r.CS.preapBody.reported
  assert r.CS.canValid == can_valid


def test_off_sends_nothing_and_the_panda_refuses(monkeypatch):
  r = Rig(monkeypatch, wipers=False, beams=False)
  r.stalk["HiBmLvr_Stat"], r.beams = 1, "dip"
  r.step(frames=150)
  r.wipe()
  r.step(frames=300)
  assert not r.wipes and not r.beam_frames and not r.refused
  # switched on while driving: waits for the next start instead of being refused
  r.wipers = r.beams_on = True
  r.wipe()
  r.step(frames=300)
  assert not r.wipes and not r.beam_frames and not r.refused


def test_a_failure_leaves_steering_and_cruise_alone(monkeypatch):
  r = Rig(monkeypatch)
  r.double_pull()
  monkeypatch.setattr(r.CI.CC.body, "update", lambda *a: 1 / 0)
  r.step(accel=-.6, frames=300)
  assert r.CS.cruiseState.enabled and any(x == DOWN for _, x, _ in r.cruise_frames)
