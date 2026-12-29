#!/usr/bin/env python3
"""Safety tests for pre-AP Model S (SAFETY_TESLA + TESLA_FLAG_PREAP=32).

Covers the S1 hardening list: 0x214 controls_allowed gate, 0x2B9 removed,
stalk cancel echo counter+timing, EPAS 0x370 RX checksum/counter, gear
init unknown + fresh Drive, pedal TX bus restriction, and GTW radar
emulation rx_all gating (radar flag + ignition, fixed table only).
"""
import random
import unittest

from opendbc.can import CANPacker
from opendbc.car.structs import CarParams
import opendbc.safety.tests.common as common
from opendbc.safety.tests.libsafety import libsafety_py

FLAG_PREAP = 32
FLAG_PEDAL = 1
FLAG_RADAR = 2
FLAG_STALK_ACC = 8
FLAG_WIPE = 64
FLAG_BEAM = 128
FLAG_DIAGNOSTIC = 4096  # bit 12: parked diagnostic commands
FLAG_PUSH = 256  # times the NAPStalkPush choice
PUSH_CHOICES = (
  1,
  # slow and go
  2,
  # by speed
  3,
  # match traffic
  4,
  # calm traffic
  5,
  # gap
  6,
  # ramp
  7,
  # pass
  8,
)

PARK, REVERSE, NEUTRAL, DRIVE = 1, 2, 3, 4

SIDE_DOORS = ("DOOR_STATE_FL", "DOOR_STATE_FR", "DOOR_STATE_RL", "DOOR_STATE_RR")
HOOD_AND_TRUNK = ("DOOR_STATE_FrontTrunk", "BOOT_STATE")


def msg(addr, bus, dat):
  return libsafety_py.make_CANPacket(addr, bus, bytes(dat))


def epas_msg(counter=0, hands=0, eac_status=1, eac_error=0, angle_raw=8192, bad_checksum=False):
  dat = bytearray(8)
  dat[2] = (eac_error & 0xF) << 4
  dat[4] = ((hands & 0x3) << 6) | ((angle_raw >> 8) & 0x3F)
  dat[5] = angle_raw & 0xFF
  dat[6] = ((eac_status & 0x7) << 5) | (counter & 0xF)
  dat[7] = (0x70 + 0x03 + sum(dat[:7])) & 0xFF
  if bad_checksum:
    dat[7] ^= 0xFF
  return msg(0x370, 0, dat)


def gear_msg(gear=4):
  dat = bytearray(6)
  dat[1] = (gear & 0x7) << 4
  return msg(0x118, 0, dat)


def body_msg(**signals):
  """GTW_carState built from the DBC, so the panda's bits are checked against it."""
  addr, dat, bus = CANPacker("tesla_preap").make_can_msg("GTW_carState", 0, signals)
  return msg(addr, bus, dat)


def stalk_msg(lever, counter, wiper=0):
  dat = bytearray(8)
  dat[0] = lever & 0x3F
  dat[6] = ((counter & 0xF) << 4) | (wiper & 0x7)  # MC_STW_ACTN_RQ 52|4, WprSw6Posn 48|3
  return msg(0x45, 0, dat)


def brake_msg(pressed):
  return msg(0x20A, 0, bytes([0x08 if pressed else 0x04, 0, 0, 0, 0, 0, 0, 0]))  # driverBrakeStatus


def steer_msg(enabled, deg=0):
  angle_can = 16384 + round(deg * 10)
  return msg(0x488, 0, [(angle_can >> 8) & 0x7F, angle_can & 0xFF, (1 if enabled else 0) << 6, 0])


def ignition_msg(on=True, counter=0, bus=0):
  dat = bytearray(8)
  dat[0] = 1 if on else 0  # GTW_driveRailReq
  dat[6] = counter & 0xF
  return msg(0x348, bus, dat)


class TestTeslaPreapSafety(common.SafetyTestBase):
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP

  _stalk_counter = 0

  def _engage(self, t=1_000_000):
    self.safety.set_timer(t)
    self._rx(gear_msg(4))
    # real stalk counter increments every frame; idle then pull
    self._stalk_counter = (self._stalk_counter + 1) % 16
    self._rx(stalk_msg(0, self._stalk_counter))
    self._stalk_counter = (self._stalk_counter + 1) % 16
    self._rx(stalk_msg(2, self._stalk_counter))  # RWD pull
    self.assertTrue(self.safety.get_controls_allowed())

  # --- engagement gating ---

  def test_engage_requires_gear_seen(self):
    # gear unknown at init: stalk pull does not engage
    self.safety.set_timer(1_000_000)
    self._rx(stalk_msg(2, 1))
    self.assertFalse(self.safety.get_controls_allowed())
    self._rx(gear_msg(4))
    self._rx(stalk_msg(0, 2))
    self._rx(stalk_msg(2, 3))
    self.assertTrue(self.safety.get_controls_allowed())

  def test_stalk_counter_is_high_nibble(self):
    # On the car the low bits of byte 6 are the wiper switch and stay
    # constant. The pull and the cancel must both be seen anyway.
    for wiper in range(8):
      self._reset_safety_hooks()
      self.safety.init_tests()
      self.safety.set_timer(1_000_000)
      self._rx(gear_msg(4))
      for counter in range(10):
        self._rx(stalk_msg(0, counter, wiper))
      self._rx(stalk_msg(2, 10, wiper))
      self.assertTrue(self.safety.get_controls_allowed(), wiper)
      self._rx(stalk_msg(0, 11, wiper))
      self._rx(stalk_msg(1, 12, wiper))
      self.assertFalse(self.safety.get_controls_allowed(), wiper)

  def test_engage_stale_gear_no_engage(self):
    self.safety.set_timer(1_000_000)
    self._rx(gear_msg(4))
    self.safety.set_timer(1_000_000 + 600_000)  # gear 600ms old
    self._rx(stalk_msg(2, 1))
    self.assertFalse(self.safety.get_controls_allowed())

  def _open_then_pull(self, part):
    self._reset_safety_hooks()
    self.safety.init_tests()
    self.safety.set_timer(1_000_000)
    self._rx(gear_msg(4))
    self._rx(body_msg(**{part: 1}))
    self._rx(stalk_msg(0, 1))
    self._rx(stalk_msg(2, 2))
    return self.safety.get_controls_allowed()

  def _pull_then_open(self, part):
    self._reset_safety_hooks()
    self.safety.init_tests()
    self._engage()
    self._rx(body_msg(**{part: 1}))
    return self.safety.get_controls_allowed()

  def test_doors_hood_and_trunk_never_block(self):
    for part in (*SIDE_DOORS, *HOOD_AND_TRUNK):
      with self.subTest(part=part):
        self.assertTrue(self._open_then_pull(part))
        self.assertTrue(self._pull_then_open(part))

  def test_open_door_does_not_hide_a_cancel(self):
    self.assertTrue(self._pull_then_open("DOOR_STATE_FL"))
    self._rx(stalk_msg(1, 9))
    self.assertFalse(self.safety.get_controls_allowed())

  # --- gears ---

  def test_engage_in_every_known_gear(self):
    for gear in range(8):
      self._reset_safety_hooks()
      self.safety.init_tests()
      self.safety.set_timer(1_000_000)
      self._rx(gear_msg(gear))
      self._rx(stalk_msg(0, 1))
      self._rx(stalk_msg(2, 2))
      self.assertEqual(self.safety.get_controls_allowed(), gear in (PARK, REVERSE, NEUTRAL, DRIVE), gear)

  def test_gear_change_never_exits_and_driver_exits_work_in_every_gear(self):
    for exit_msg in (stalk_msg(1, 9), epas_msg(counter=1, hands=3)):
      for gear in range(8):
        self._reset_safety_hooks()
        self.safety.init_tests()
        self._engage()
        self._rx(gear_msg(gear))
        self.assertTrue(self.safety.get_controls_allowed(), gear)
        self._rx(exit_msg)
        self.assertFalse(self.safety.get_controls_allowed(), gear)

  def test_no_steering_in_reverse_or_unknown_gear(self):
    self._engage()
    for gear in (*range(8), DRIVE):
      self._rx(gear_msg(gear))
      ok = gear in (PARK, NEUTRAL, DRIVE)
      self.assertEqual(ok, self._tx(steer_msg(True)), gear)
      self.assertEqual(ok, self._tx(msg(0x214, 0, [1, 0, 0])), gear)
      # letting go is always allowed
      self.assertTrue(self._tx(steer_msg(False)), gear)
      self.assertTrue(self._tx(msg(0x214, 0, [0, 0, 0])), gear)

  def test_angle_limits_hold_in_every_steering_gear(self):
    for gear in (PARK, NEUTRAL, DRIVE):
      self._reset_safety_hooks()
      self.safety.init_tests()
      self._engage()
      self._rx(gear_msg(gear))
      for i in range(6):
        self._rx(epas_msg(counter=1 + i))
      self.assertTrue(self._tx(steer_msg(True)), gear)
      self.assertFalse(self._tx(steer_msg(True, deg=400)), gear)  # past the 360 degree limit
      for _ in range(6):
        self._rx(msg(0x155, 0, [0] * 5 + [36, 0, 0]))  # 92 km/h
      self.assertTrue(self._tx(steer_msg(True, deg=0.3)), gear)
      self.assertFalse(self._tx(steer_msg(True, deg=20)), gear)   # too fast a turn at speed

  def test_no_cruise_engage_outside_drive(self):
    self._engage()
    for gear in range(8):
      self._rx(gear_msg(gear))
      self.assertEqual(gear == DRIVE, self._tx(msg(0x45, 0, [16] + [0] * 7)), gear)
      self.assertTrue(self._tx(msg(0x45, 0, [1] + [0] * 7)), gear)  # cancel always

  def test_cancel_echo_counter_and_timing(self):
    self._engage(t=1_000_000)
    # same counter as engage frame: echo, ignored even after window
    self.safety.set_timer(2_000_000)
    self._rx(stalk_msg(1, self._stalk_counter))
    self.assertTrue(self.safety.get_controls_allowed())
    # fresh-counter driver cancel 300ms after engage: honored immediately
    # (audit blocker: was ignored inside a 600ms window, steering stayed on)
    self._engage(t=3_000_000)
    self.safety.set_timer(3_300_000)
    self._rx(stalk_msg(1, 7))
    self.assertFalse(self.safety.get_controls_allowed())

  def test_own_spoofed_cancel_echo_ignored_held_driver_cancel_wins(self):
    self._engage(t=1_000_000)
    # host spoofs CANCEL (first-pull stock-CC kill); its echo must not
    # exit panda controls
    self.assertTrue(self._tx(msg(0x45, 0, [1] + [0] * 7)))
    self.safety.set_timer(1_100_000)
    self._rx(stalk_msg(1, 9))
    self.assertTrue(self.safety.get_controls_allowed())
    # driver holding cancel past the 300ms spoof-echo window cancels
    self.safety.set_timer(1_400_000)
    self._rx(stalk_msg(1, 10))
    self.assertFalse(self.safety.get_controls_allowed())

  def test_repeated_hard_slowdown_cancel_keeps_steering(self):
    # stalk_acc.py repeats an ignored cancel no faster than every 1.1 s, so
    # each echo still counts as our own and steering is not dropped
    self._engage(t=1_000_000)
    for i in range(5):
      t = 1_300_000 + i * 1_100_000
      self.safety.set_timer(t)
      self._rx(gear_msg(4))
      self.assertTrue(self._tx(msg(0x45, 0, [1] + [0] * 7)))
      self.safety.set_timer(t + 100_000)
      self._rx(stalk_msg(1, 9 - i))
      self._rx(stalk_msg(0, 14 - i))
      self.assertTrue(self.safety.get_controls_allowed())
    # the driver's own cancel in between still works
    self.safety.set_timer(t + 500_000)
    self._rx(stalk_msg(1, 3))
    self.assertFalse(self.safety.get_controls_allowed())

  def test_held_stalk_does_not_extend_echo_window(self):
    self.safety.set_timer(1_000_000)
    self._rx(gear_msg(4))
    self._rx(stalk_msg(2, 1))
    self.assertTrue(self.safety.get_controls_allowed())
    # holding RWD with fresh counters must not refresh engage timestamp
    for i, t in enumerate((1_300_000, 1_500_000)):
      self.safety.set_timer(t)
      self._rx(stalk_msg(2, 2 + i))
    self.safety.set_timer(1_650_000)
    self._rx(stalk_msg(1, 5))
    self.assertFalse(self.safety.get_controls_allowed())

  def test_steering_disengage(self):
    for hands, eac_status, eac_error, should in (
        (3, 1, 0, True), (2, 1, 0, False), (0, 0, 6, True), (0, 0, 9, True),
        (0, 0, 5, False), (0, 1, 9, False)):
      self._reset_safety_hooks()
      self.safety.init_tests()
      self._engage()
      self._rx(epas_msg(counter=1, hands=hands, eac_status=eac_status, eac_error=eac_error))
      self.assertEqual(not should, self.safety.get_controls_allowed(), (hands, eac_status, eac_error))

  # --- RX checksum / counter (0x370) ---

  def test_epas_checksum_enforced(self):
    self._engage()
    self.assertFalse(self._rx(epas_msg(counter=1, bad_checksum=True)))
    self.assertFalse(self.safety.get_controls_allowed())

  def test_epas_counter_enforced(self):
    self._engage()
    # repeated wrong counters accumulate to MAX_WRONG_COUNTERS and exit
    for _ in range(6):
      self._rx(epas_msg(counter=5))
    self.assertFalse(self.safety.get_controls_allowed())

  # --- TX gates ---

  def test_epas_control_gate(self):
    self._rx(gear_msg(DRIVE))
    for mode, controls, should in ((0, False, True), (0, True, True),
                                   (1, False, False), (1, True, True),
                                   (2, True, False), (7, True, False)):
      self.safety.set_controls_allowed(controls)
      self.assertEqual(should, self._tx(msg(0x214, 0, [mode, 0, 0])), (mode, controls))
    self.safety.set_controls_allowed(True)
    self.assertFalse(self._tx(msg(0x214, 2, [1, 0, 0])))  # wrong bus

  def test_das_control_never_allowed(self):
    self.safety.set_controls_allowed(True)
    self.assertFalse(self._tx(msg(0x2B9, 0, bytes(8))))
    self.assertFalse(self._tx(msg(0x2B9, 2, bytes(8))))

  def test_steering_control_gate(self):
    self._rx(gear_msg(DRIVE))
    self.safety.set_controls_allowed(False)
    self.assertTrue(self._tx(steer_msg(False)))
    self.assertFalse(self._tx(steer_msg(True)))
    self.safety.set_controls_allowed(True)
    self._rx(epas_msg(counter=1))
    self.assertTrue(self._tx(steer_msg(True)))
    # invalid control types
    dat = bytearray(4)
    dat[0] = 0x40
    dat[2] = 2 << 6
    self.assertFalse(self._tx(msg(0x488, 0, dat)))

  def test_fwd_blocked(self):
    for bus in (0, 2):
      for addr in (0x488, 0x214, 0x45, 0x108):
        self.assertEqual(-1, self.safety.safety_fwd_hook(bus, addr))

  def test_stalk_spoof_gates(self):
    def spoof(lever):
      return msg(0x45, 0, [lever] + [0] * 7)
    self.safety.set_controls_allowed(False)
    self.assertTrue(self._tx(spoof(1)))    # cancel always
    self.assertFalse(self._tx(spoof(16)))  # engage spoof needs controls
    self.assertFalse(self._tx(spoof(2)))   # MAIN never
    self._rx(gear_msg(DRIVE))
    self.safety.set_controls_allowed(True)
    self.assertTrue(self._tx(spoof(16)))
    self.assertFalse(self._tx(spoof(32)))  # speed step needs stalk-ACC flag + cruise ENABLED
    self.assertFalse(self._tx(spoof(4)))
    self.assertFalse(self._tx(spoof(8)))
    # cruise may be set, not stepped, with the driver's foot on the accelerator (handover.py)
    self._rx(msg(0x108, 0, [0, 0, 0, 0, 0, 0, 100, 0]))
    self.safety.set_controls_allowed(True)
    self.assertTrue(self._tx(spoof(16)))
    self.assertTrue(self._tx(spoof(1)))
    self.assertFalse(self._tx(spoof(32)))


class TestTeslaPreapPedal(common.SafetyTestBase):
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP | FLAG_PEDAL

  def _pedal_cmd(self, bus, enable, raw=450):
    dat = bytearray(6)
    dat[0] = (raw >> 8) & 0xFF
    dat[1] = raw & 0xFF
    dat[4] = 0x80 if enable else 0
    return msg(0x551, bus, dat)

  def test_pedal_bus_restricted_to_seen_bus(self):
    self.safety.set_controls_allowed(True)
    # interceptor not seen yet: fail closed on both buses
    self.assertFalse(self._tx(self._pedal_cmd(0, True)))
    self.assertFalse(self._tx(self._pedal_cmd(2, True)))
    self._rx(gear_msg(DRIVE))
    # seen on bus 2
    self._rx(msg(0x552, 2, [0x01, 0xC2, 0, 0, 0, 0]))  # raw 450, not pressed
    self.assertFalse(self._tx(self._pedal_cmd(0, True)))
    self.assertTrue(self._tx(self._pedal_cmd(2, True)))
    # ENABLE=0 passthrough: near-zero only
    self.assertTrue(self._tx(self._pedal_cmd(2, False, raw=450)))
    for gear in range(8):
      self._rx(gear_msg(gear))
      self.assertEqual(gear == DRIVE, self._tx(self._pedal_cmd(2, True)), gear)
    self._rx(gear_msg(DRIVE))
    self.assertFalse(self._tx(self._pedal_cmd(2, False, raw=900)))

  def test_pedal_enable_requires_longitudinal_allowed(self):
    self._rx(gear_msg(DRIVE))
    self._rx(msg(0x552, 2, [0x01, 0xC2, 0, 0, 0, 0]))
    self.safety.set_controls_allowed(False)
    self.assertFalse(self._tx(self._pedal_cmd(2, True)))
    self.safety.set_controls_allowed(True)
    self.safety.set_gas_pressed_prev(True)
    self.assertFalse(self._tx(self._pedal_cmd(2, True)))


class TestTeslaPreapPedalFlagOff(common.SafetyTestBase):
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP

  def test_pedal_blocked_without_flag(self):
    self.safety.set_controls_allowed(True)
    self.assertFalse(self._tx(msg(0x551, 0, [0x01, 0xC2, 0, 0, 0x80, 0])))
    self.assertFalse(self._tx(msg(0x551, 2, [0x01, 0xC2, 0, 0, 0x80, 0])))


class TestTeslaPreapStalkAcc(common.SafetyTestBase):
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP | FLAG_STALK_ACC

  def test_speed_steps_rate_limited_and_cruise_gated(self):
    def spoof(lever):
      return msg(0x45, 0, [lever] + [0] * 7)
    self._rx(gear_msg(DRIVE))
    self.safety.set_controls_allowed(True)
    self.safety.set_timer(1_000_000)
    # cruise not ENABLED yet
    self.assertFalse(self._tx(spoof(32)))
    dat = bytearray(8)
    dat[1] = 2 << 4  # DI_cruiseState ENABLED
    dat[6] = 65      # DI_cruiseSet
    self._rx(msg(0x368, 0, dat))
    self.assertTrue(self._tx(spoof(32)))
    # rate limit 200ms
    self.safety.set_timer(1_100_000)
    self.assertFalse(self._tx(spoof(32)))
    # +1 step while ENABLED: only below the latched driver maximum.
    # No stalk pull latched a maximum in this test, so fail closed.
    self.safety.set_timer(1_250_000)
    self.assertFalse(self._tx(spoof(16)))
    # 5 units up never
    self.safety.set_timer(1_500_000)
    self.assertFalse(self._tx(spoof(4)))



class TestTeslaPreapUpwardBound(common.SafetyTestBase):
  """Audit blocker: panda had no upward set-speed bound for stalk steps."""
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP | FLAG_STALK_ACC

  def _di_state(self, cruise_set, state=2):
    dat = bytearray(8)
    dat[1] = state << 4
    dat[6] = cruise_set
    self._rx(msg(0x368, 0, dat))

  def _engage_at(self, cruise_set, t=1_000_000):
    self.safety.set_timer(t)
    self._rx(gear_msg(4))
    self._di_state(cruise_set)
    self._rx(stalk_msg(0, 1))
    self._rx(stalk_msg(2, 2))  # pull: latches driver maximum = cruise_set
    self.assertTrue(self.safety.get_controls_allowed())

  def _spoof(self, lever):
    return self._tx(msg(0x45, 0, [lever] + [0] * 7))

  def test_five_down_needs_the_same_as_one_down(self):
    self._engage_at(65)
    self.safety.set_timer(2_000_000)
    self.safety.set_controls_allowed(False)
    self.assertFalse(self._spoof(8))
    self.safety.set_controls_allowed(True)
    self._di_state(65, state=1)          # cruise not on
    self.assertFalse(self._spoof(8))
    self._di_state(65)
    self._rx(gear_msg(NEUTRAL))
    self.assertFalse(self._spoof(8))
    self._rx(gear_msg(DRIVE))
    self.assertTrue(self._spoof(8))
    self.safety.set_safety_hooks(self.SAFETY_MODEL, FLAG_PREAP)  # no stalk-ACC flag
    self.safety.init_tests()
    self._engage_at(65)
    self.safety.set_timer(2_000_000)
    self.assertFalse(self._spoof(8))

  def test_five_down_spacing(self):
    # (first lever, second lever, shortest wait in ms)
    for first, second, wait in ((32, 32, 200), (32, 8, 500), (8, 32, 500), (8, 8, 500), (8, 16, 500)):
      for ms, allowed in ((wait - 1, False), (wait, True)):
        self._reset_safety_hooks()
        self.safety.init_tests()
        self._engage_at(65)
        self.safety.set_timer(3_000_000)
        self.assertTrue(self._spoof(first))
        self._di_state(60)
        self.safety.set_timer(3_000_000 + ms * 1000)
        self.assertEqual(self._spoof(second), allowed, (first, second, ms))

  def test_five_down_never_goes_under_the_cruise_minimum(self):
    for kph, lowest in ((False, 23), (True, 34)):
      for cruise_set, allowed in ((lowest, True), (lowest - 1, False), (0, False)):
        self._reset_safety_hooks()
        self.safety.init_tests()
        self._engage_at(65)
        dat = bytearray(8)
        dat[1], dat[3], dat[6] = 2 << 4, 0x80 if kph else 0, cruise_set
        self._rx(msg(0x368, 0, dat))
        self.safety.set_timer(3_000_000)
        self.assertEqual(self._spoof(8), allowed, (kph, cruise_set))
        self.assertTrue(self._spoof(32) or allowed)  # one unit stays possible

  def test_five_up_is_never_allowed(self):
    self._engage_at(65)
    self._di_state(50)
    for t in (2_000_000, 4_000_000, 9_000_000):
      self.safety.set_timer(t)
      self.assertFalse(self._spoof(4))

  def test_echo_of_our_five_down_does_not_lower_the_maximum(self):
    self._engage_at(65)
    self.safety.set_timer(2_000_000)
    self.assertTrue(self._spoof(8))
    self.safety.set_timer(2_050_000)
    self._rx(stalk_msg(8, 3))
    self._rx(stalk_msg(0, 4))
    self._di_state(60)
    self.assertTrue(self._up_allowed_at(64, 6_000_000))

  def test_up_step_blocked_at_driver_max_allowed_below(self):
    self._engage_at(65)
    self.safety.set_timer(1_300_000)
    self.assertFalse(self._spoof(16))   # 65 -> 66 would pass driver max
    self.assertTrue(self._spoof(32))    # down-step always allowed
    self._di_state(64)
    self.safety.set_timer(1_600_000)
    self.assertTrue(self._spoof(16))    # back up to 65 is allowed

  def test_no_speed_steps_outside_drive_and_new_pull_needed_after(self):
    for gear in (*range(DRIVE), 5, 6, 7):
      self._reset_safety_hooks()
      self.safety.init_tests()
      self._engage_at(65)
      self._di_state(60)
      self._rx(gear_msg(gear))
      self.safety.set_timer(1_300_000)
      self.assertFalse(self._spoof(16), gear)
      self.assertFalse(self._spoof(32), gear)
      # back in Drive: speed goes up again only after a new pull, unless the
      # gear was just unreadable for a moment
      self._rx(gear_msg(DRIVE))
      self.assertEqual(self._spoof(16), gear not in (PARK, REVERSE, NEUTRAL), gear)
      self.assertTrue(self.safety.get_controls_allowed())

  def test_readback_runaway_does_not_raise_latch(self):
    self._engage_at(65)
    self._di_state(70)  # set speed somehow above max: latch must not follow
    self.safety.set_timer(1_300_000)
    self.assertFalse(self._spoof(16))

  def test_driver_stalk_up_raises_max_spoof_echo_does_not(self):
    self._engage_at(65)
    self._di_state(64)
    self.safety.set_timer(1_300_000)
    self.assertTrue(self._spoof(16))    # our step back to 65
    # echo of our spoof (lever 16, fresh counter, <300ms after TX)
    self.safety.set_timer(1_350_000)
    self._rx(stalk_msg(16, 3))
    self._rx(stalk_msg(0, 4))
    self._di_state(65)
    self.safety.set_timer(1_700_000)
    self.assertFalse(self._spoof(16))   # max still 65
    # real driver stalk up (no recent spoof) raises max to 66
    self._rx(stalk_msg(16, 5))
    self._rx(stalk_msg(0, 6))
    self.safety.set_timer(2_000_000)
    self.assertTrue(self._spoof(16))    # 65 -> 66 now within max

  def test_host_cancel_repeats_cannot_mask_driver_cancel(self):
    # A host that sends CANCEL every 100 ms opens the echo window at most
    # once per second, so a driver holding cancel exits within ~1 s.
    self._engage_at(65)
    t = 1_300_000
    for i in range(30):
      self.safety.set_timer(t)
      self.assertTrue(self._tx(msg(0x45, 0, [1] + [0] * 7)))  # CANCEL TX still allowed
      self.safety.set_timer(t + 50_000)
      self._rx(stalk_msg(1, (3 + i) % 16))
      if not self.safety.get_controls_allowed():
        break
      t += 100_000
    self.assertFalse(self.safety.get_controls_allowed())
    self.assertLess(t, 2_400_000)

  def test_lagging_readback_blocks_second_up_step(self):
    self._engage_at(65)
    self._di_state(64)
    self.safety.set_timer(1_300_000)
    self.assertTrue(self._spoof(16))    # 64 -> 65
    self.safety.set_timer(1_510_000)    # readback still 64 (lag)
    self.assertFalse(self._spoof(16))   # would overshoot to 66
    self._di_state(65)
    self.safety.set_timer(1_800_000)
    self.assertFalse(self._spoof(16))   # at max

  def test_driver_held_down_lowers_max_to_readback(self):
    self._engage_at(65)
    t = 1_300_000
    for i in range(20):  # driver holds DN_1ST; DI walks set speed down
      self.safety.set_timer(t)
      self._rx(stalk_msg(32, (3 + i) % 16))
      t += 100_000
    self._rx(stalk_msg(0, 7))
    self._di_state(55)
    t += 250_000
    self.safety.set_timer(t)
    self.assertFalse(self._spoof(16))   # max followed readback down to 55
    self.assertTrue(self._spoof(32))    # down still allowed

  def test_tap_down_lowers_max_by_the_tap_only(self):
    for lever, readback, driver_max in ((32, 30, 54), (8, 30, 50), (8, 52, 52)):
      self._reset_safety_hooks()
      self.safety.init_tests()
      self._engage_at(55)
      self.safety.set_timer(1_300_000)
      self._rx(stalk_msg(lever, 3))
      self._rx(stalk_msg(0, 4))
      self.safety.set_timer(1_800_000)
      self._di_state(readback)  # more than was pressed: something else moved it
      self.assertTrue(self._up_allowed_at(driver_max - 1, 4_600_000), lever)
      self.assertFalse(self._up_allowed_at(driver_max, 6_000_000), lever)

  def _speed(self, mph):
    raw = round(mph * 1.609344 * 100)
    dat = bytearray(8)
    dat[5], dat[6] = raw >> 8, raw & 0xFF
    for _ in range(6):
      self._rx(msg(0x155, 0, dat))

  def _up_allowed_at(self, cruise_set, t):
    """Would a host step from cruise_set to cruise_set + 1 pass?"""
    self.safety.set_timer(t)
    self._di_state(cruise_set)
    return self._spoof(16)

  def test_readback_never_raises_latch_after_driver_down(self):
    self._engage_at(65)
    self.safety.set_timer(1_300_000)
    self._rx(stalk_msg(32, 3))
    self._rx(stalk_msg(0, 4))
    self._di_state(70)  # implausible jump up: must not raise the latch
    self.assertFalse(self._up_allowed_at(64, 4_600_000))
    self.assertTrue(self._up_allowed_at(63, 6_000_000))

  def test_one_tap_down_behind_a_slow_car_lowers_max_by_one(self):
    self._engage_at(75)
    self._di_state(68)
    self.safety.set_timer(1_300_000)
    self._rx(stalk_msg(32, 3))
    self._rx(stalk_msg(0, 4))
    self._di_state(67)
    self.assertTrue(self._up_allowed_at(73, 4_600_000))
    self.assertFalse(self._up_allowed_at(74, 6_000_000))

  def test_driver_up_counts_what_the_car_did_but_never_more_than_pressed(self):
    for readback, driver_max in ((43, 43), (60, 44)):  # 1 + 5 pressed at 38
      self._reset_safety_hooks()
      self.safety.init_tests()
      self._engage_at(38)
      self.safety.set_timer(1_300_000)
      self._rx(stalk_msg(16, 3))
      self._rx(stalk_msg(4, 4))
      self._di_state(readback)
      self._rx(stalk_msg(0, 5))
      self.assertTrue(self._up_allowed_at(driver_max - 1, 4_600_000))
      self.assertFalse(self._up_allowed_at(driver_max, 6_000_000))

  def test_driver_press_right_after_a_host_step_counts_once_held(self):
    self._engage_at(65)
    self._di_state(64)
    self.safety.set_timer(1_300_000)
    self.assertTrue(self._spoof(16))    # 64 -> 65
    self._di_state(65)
    counter = 3
    for t in range(1_350_000, 1_800_000, 50_000):
      self.safety.set_timer(t)
      self._rx(stalk_msg(16, counter % 16))
      counter += 1
    self._rx(stalk_msg(0, counter % 16))
    self.assertTrue(self._up_allowed_at(65, 5_000_000))
    self.assertFalse(self._up_allowed_at(66, 6_500_000))

  def test_pull_that_resumes_an_old_speed_latches_the_present_speed(self):
    # the car answers the driver's pull by resuming 31 while driving 47
    self._speed(47)
    self._engage_at(31)
    self.assertTrue(self._up_allowed_at(46, 1_500_000))
    self.assertFalse(self._up_allowed_at(47, 3_000_000))

  def test_next_pull_keeps_max_after_own_cancel_or_firm_steering_only(self):
    for how, driver_max in (("own cancel", 70), ("steering", 70), ("driver cancel", 55), ("nothing", 55), ("gear", 55), ("too late", 55)):
      self._reset_safety_hooks()
      self.safety.init_tests()
      self._speed(70)
      self._engage_at(70)
      t = 5_000_000
      self.safety.set_timer(t)
      if how in ("own cancel", "too late"):
        self.assertTrue(self._spoof(1))
      elif how == "steering":
        self._rx(epas_msg(0, hands=3))
        self._rx(epas_msg(1))
      elif how == "driver cancel":
        self.assertTrue(self._spoof(1))
        self.safety.set_timer(t + 500_000)
        self._rx(stalk_msg(1, 3))
      elif how == "gear":
        self.assertTrue(self._spoof(1))
        self._rx(gear_msg(NEUTRAL))
      t += 95_000_000 if how == "too late" else 1_000_000
      self.safety.set_timer(t)
      self._rx(gear_msg(DRIVE))
      self._speed(55)
      self._di_state(55, state=1)
      self._rx(stalk_msg(0, 8))
      self._rx(stalk_msg(2, 9))
      self.assertTrue(self.safety.get_controls_allowed(), how)
      self._rx(stalk_msg(0, 10))
      self.assertTrue(self._up_allowed_at(driver_max - 1, t + 2_000_000), how)
      self.assertFalse(self._up_allowed_at(driver_max, t + 4_000_000), how)

  def test_next_pull_keeps_max_after_the_brake(self):
    cases = (("light", 0, 200, 70),         # a long red light doesn't count
             ("short drive", 40, 60, 70),
             ("long drive", 40, 95, 40),    # fast enough for cruise all that time
             ("not engaged", 0, 5, 40), ("driver cancel", 0, 5, 40))
    for how, mph, seconds, driver_max in cases:
      self._reset_safety_hooks()
      self.safety.init_tests()
      self._speed(70)
      self._engage_at(70)
      t = 5_000_000
      self.safety.set_timer(t)
      if how == "not engaged":
        self.safety.set_controls_allowed(False)
      self._rx(brake_msg(True))
      self._di_state(70, state=1)
      self._rx(brake_msg(False))
      if how == "driver cancel":
        self._rx(stalk_msg(1, 3))
      for _ in range(seconds):
        t += 1_000_000
        self.safety.set_timer(t)
        self._speed(mph)
        self._rx(brake_msg(False))
        self._rx(gear_msg(DRIVE))
      self._speed(40)
      self._rx(stalk_msg(0, 8))
      self._rx(stalk_msg(2, 9))
      self.assertTrue(self.safety.get_controls_allowed(), how)
      self._rx(stalk_msg(0, 10))
      self.assertTrue(self._up_allowed_at(driver_max - 1, t + 2_000_000), how)
      self.assertFalse(self._up_allowed_at(driver_max, t + 4_000_000), how)

  def test_set_speed_after_cruise_went_off_is_not_the_maximum(self):
    self._speed(55)
    self._engage_at(55)
    self.safety.set_timer(5_000_000)
    self._rx(stalk_msg(32, 3))
    self._rx(stalk_msg(0, 4))
    self._di_state(54, state=1)
    self._di_state(20, state=2)
    self.assertTrue(self._up_allowed_at(53, 7_000_000))
    self.assertFalse(self._up_allowed_at(54, 9_000_000))

  def test_cancel_that_follows_the_first_pull_keeps_nothing(self):
    self._speed(70)
    self._engage_at(70)
    self.safety.set_timer(1_200_000)
    self.assertTrue(self._spoof(1))
    self._speed(55)
    self._di_state(55, state=1)
    self._rx(stalk_msg(0, 8))
    self.safety.set_timer(1_300_000)
    self._rx(gear_msg(DRIVE))
    self._rx(stalk_msg(2, 9))
    self.assertFalse(self._up_allowed_at(55, 3_000_000))


class TestTeslaPreapStalkPush(common.SafetyTestBase):
  """NAPStalkPush: a full push no longer moves the latched maximum by 5, a held click moves it by more than 1."""
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP | FLAG_STALK_ACC | FLAG_PUSH
  UP, DOWN, UP5, DOWN5 = 16, 32, 4, 8

  def _choose(self, choice):
    self._reset_safety_hooks()
    self.safety.init_tests()
    self.safety.set_safety_hooks(self.SAFETY_MODEL, FLAG_PREAP | FLAG_STALK_ACC | FLAG_PUSH * choice)

  def _start(self, maximum=50, speed=50.0, choice=1, metric=False):
    self._choose(choice)
    self.t, self.counter, self.metric = 1_000_000, 0, metric
    self.safety.set_timer(self.t)
    self._rx(gear_msg(4))
    self._speed(maximum)
    self._di(maximum)
    self._stalk(0)
    self._stalk(2)
    self._stalk(0)
    self.assertTrue(self.safety.get_controls_allowed())
    self.assertEqual(self._max(), maximum)
    self._speed(speed)

  def _max(self):
    return self.safety.get_tesla_preap_driver_max_set()

  def _speed(self, units):
    kph = units * (1.0 if self.metric else 1.609344)
    raw = round(kph * 100)
    for _ in range(6):
      self._rx(msg(0x155, 0, [0, 0, 0, 0, 0, raw >> 8, raw & 0xFF, 0]))

  def _di(self, cruise_set, state=2):
    self._rx(msg(0x368, 0, [0, state << 4, 0, 0x80 if self.metric else 0, 0, 0, cruise_set, 0]))

  def _stalk(self, lever, seconds=0.1, lose=None):
    """The stalk module sends ten frames a second."""
    for _ in range(max(1, round(seconds * 10))):
      self.t += 100_000
      self.counter = (self.counter + 1) % 16
      self.safety.set_timer(self.t)
      self._rx(gear_msg(4))
      if lose is None or not lose():
        self._rx(stalk_msg(lever, self.counter))

  def _spoof(self, lever):
    return self._tx(msg(0x45, 0, [lever] + [0] * 7))

  def test_a_full_push_counts_as_one(self):
    for first in ((), (self.UP,)):
      for seconds in (0.1, 0.3, 4):
        self._start(speed=30.0)
        for lever in first:
          self._stalk(lever)
        self._stalk(self.UP5, seconds)
        self._stalk(self.UP, seconds)           # easing it back is no new click
        self._stalk(0)
        self.assertEqual(self._max(), 51)
    self._start(speed=30.0)
    self._stalk(self.DOWN)
    self._stalk(self.DOWN5, 3)
    self._stalk(0)
    self.assertEqual(self._max(), 49)

  def test_what_a_push_down_allows_now(self):
    """The car jumped from 50 to 45. Cruise may come back up to 49, one step at a time, and no further."""
    self._start()
    self._stalk(self.DOWN)
    self._stalk(self.DOWN5, 0.2)
    self._stalk(0)
    for now in range(45, 49):
      self.t += 1_100_000
      self.safety.set_timer(self.t)
      self._rx(gear_msg(4))
      self._di(now)
      self.assertTrue(self._spoof(self.UP), now)
      self.assertFalse(self._spoof(self.UP))
    self.t += 1_100_000
    self.safety.set_timer(self.t)
    self._di(49)
    self.assertFalse(self._spoof(self.UP))
    self.assertFalse(self._spoof(self.UP5))

  def test_after_a_push_up_no_step_goes_past_one_more(self):
    self._start()
    self._stalk(self.UP)
    self._stalk(self.UP5, 0.3)
    self._stalk(0)
    self._di(55)
    self.assertFalse(self._spoof(self.UP))
    self.assertTrue(self._spoof(self.DOWN5))
    self.t += 1_000_000
    self.safety.set_timer(self.t)
    self._di(50)
    self.assertTrue(self._spoof(self.UP))
    self.t += 1_100_000
    self.safety.set_timer(self.t)
    self._di(51)
    self.assertFalse(self._spoof(self.UP))

  def test_held_click_counts_by_time_and_only_while_frames_say_so(self):
    for lever, sign in ((self.UP, 1), (self.DOWN, -1)):
      self._start()
      for tenths, clicks in ((1, 1), (4, 1), (1, 2), (2, 2), (1, 3), (3, 4), (3, 5)):
        self._stalk(lever, tenths / 10)
        self.assertEqual(self._max(), 50 + sign * clicks)
      self.t += 3_000_000                       # no frames at all: nothing happens, and that hold is over
      self.safety.set_timer(self.t)
      self.assertEqual(self._max(), 50 + sign * 5)
      self._stalk(lever, 2)
      self.assertEqual(self._max(), 50 + sign * 5)
      self._stalk(0)
      self._stalk(lever)
      self.assertEqual(self._max(), 50 + sign * 6)

  def test_a_held_click_down_ends_where_cruise_does(self):
    for metric, lowest in ((False, 18), (True, 29)):
      self._start(maximum=lowest + 3, metric=metric)
      self._stalk(self.DOWN, 4)
      self.assertEqual(self._max(), lowest)
      self._stalk(0)
      self._stalk(self.DOWN, 4)
      self.assertEqual(self._max(), lowest - 1)  # a new click still counts

  def test_a_stuck_lever_ends(self):
    self._start()
    self._stalk(self.UP, 30)
    self.assertEqual(self._max(), 70)

  def test_without_a_maximum_nothing_counts(self):
    for choice in PUSH_CHOICES:
      self._choose(choice)
      self.t, self.counter, self.metric = 1_000_000, 0, False
      self._stalk(0)
      for lever in (self.UP, self.UP5, self.DOWN, self.DOWN5):
        self._stalk(lever, 1.5)
        self._stalk(0)
        self.assertEqual(self._max(), -1)

  def test_our_own_frame_coming_back_does_not_count(self):
    self._start()
    self._di(45)
    self._stalk(0, 1)
    self.assertTrue(self._spoof(self.UP))
    self._stalk(self.UP, 0.2)
    self._stalk(0)
    self.assertEqual(self._max(), 50)

  def test_only_with_stalk_following(self):
    self.safety.set_safety_hooks(self.SAFETY_MODEL, FLAG_PREAP | FLAG_PUSH)
    self.t, self.counter, self.metric = 1_000_000, 0, False
    self._speed(50)
    self._stalk(0)
    self._stalk(2)
    self._stalk(0)
    self._stalk(self.UP5, 0.2)
    self.assertEqual(self._max(), 55)           # as without the choice; no step is allowed there anyway

  def _push(self, lever, seconds):
    self._stalk({self.UP5: self.UP, self.DOWN5: self.DOWN}[lever])
    self._stalk(lever, seconds)

  # slow and go
  def test_held_push_down_follows_the_speed_and_up_goes_back(self):
    self._start(choice=2)
    self._push(self.DOWN5, 0.5)
    self.assertEqual(self._max(), 49)            # still a click
    self._speed(47.4)
    self._stalk(self.DOWN5, 0.3)
    self.assertEqual(self._max(), 48)
    for speed in (45.4, 41.2, 46.7, 39.9):
      self._speed(speed)
      self._stalk(self.DOWN5)
      self.assertEqual(self._max(), {45.4: 46, 41.2: 42, 46.7: 42, 39.9: 40}[speed])  # never up again
    self._stalk(self.DOWN)
    self._speed(30.0)
    self._stalk(0, 0.5)
    self.assertEqual(self._max(), 40)
    self._push(self.UP5, 0.4)
    self.assertEqual(self._max(), 41)
    self._stalk(self.UP5, 0.4)
    self.assertEqual(self._max(), 50)            # the driver's own, and no further
    self._stalk(self.UP5, 3)
    self._stalk(0)
    self._push(self.UP5, 3)
    self.assertEqual(self._max(), 50)

  def test_the_foot_takes_a_held_speed_up_and_cruise_does_not(self):
    self._start(choice=2)
    self._speed(40.2)
    self._push(self.DOWN5, 1)
    self._stalk(0)
    self.assertEqual(self._max(), 41)
    for state, pedal, speed, expected in ((2, 50, 48.0, 41), (4, 0, 48.0, 41), (4, 50, 44.0, 44), (4, 50, 60.0, 50)):
      self._di(41, state)
      self._speed(speed)
      self._rx(msg(0x108, 0, [0, 0, 0, 0, 0, 0, pedal, 0]))
      self.assertEqual(self._max(), expected)
    self._rx(msg(0x108, 0, [0] * 8))

  def test_a_lost_frame_ends_the_slowing(self):
    self._start(choice=2)
    self._speed(45.2)
    self._push(self.DOWN5, 1)
    self.t += 200_000
    self._speed(40.2)
    self._stalk(self.DOWN5, 1)
    self.assertEqual(self._max(), 46)

  # by speed
  def test_by_speed(self):
    for metric, slow, fast in ((False, 32.0, 40.2), (True, 53.0, 62.2)):
      self._start(maximum=70, speed=slow, choice=3, metric=metric)
      self._push(self.DOWN5, 1)
      self.assertEqual(self._max(), 69)
      self._start(maximum=70, speed=fast, choice=3, metric=metric)
      self._push(self.DOWN5, 0.1)
      self.assertEqual(self._max(), int(fast) + 1)
      self._stalk(0)
      self._push(self.UP5, 0.1)
      self.assertEqual(self._max(), 70)

  # match traffic
  def test_match_traffic(self):
    self._start(choice=4, speed=33.4)
    self._push(self.DOWN5, 0.1)
    self.assertEqual(self._max(), 34)
    self._speed(25.0)
    self._stalk(self.DOWN5, 1)                   # only the speed at the push counts
    self.assertEqual(self._max(), 34)
    self._stalk(0)
    self._speed(60.0)
    self._push(self.DOWN5, 0.1)                  # faster than the maximum: down never raises it
    self.assertEqual(self._max(), 34)
    self._stalk(0)
    self._push(self.UP5, 0.1)
    self.assertEqual(self._max(), 50)

  # calm traffic
  def test_calm_traffic(self):
    self._start(choice=5, speed=33.4)
    self._push(self.DOWN5, 1)
    self._stalk(0)
    self.assertEqual(self._max(), 50)            # the lower ceiling is the host's
    for _ in range(3):
      self._stalk(self.DOWN)
      self._stalk(0)
    self.assertEqual(self._max(), 47)
    self._push(self.UP5, 1)
    self.assertEqual(self._max(), 50)

  # gap
  def test_gap_moves_no_maximum(self):
    self._start(choice=6)
    for lever in (self.UP5, self.DOWN5):
      self._push(lever, 2)
      self.assertEqual(self._max(), 50)
      self._stalk(0)

  # ramp
  def test_ramp_gets_faster_and_ends(self):
    for lever, sign in ((self.UP5, 1), (self.DOWN5, -1)):
      self._start(maximum=60, choice=7)
      self._stalk(lever)
      seen = [self._max()]
      for _ in range(30):
        self._stalk(lever)
        seen.append(self._max())
      self.assertEqual([abs(b - a) for a, b in zip(seen, seen[1:], strict=False)][:19], [0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1])
      self.assertEqual(self._max(), 60 + sign * 11)
      self._stalk(0)
      self.assertEqual(self._max(), 60 + sign * 11)
    self._start(maximum=50, choice=7)
    self._stalk(self.UP5, 30)
    self.assertEqual(self._max(), 90)            # a stuck lever ends

  # pass
  def test_pass_moves_no_maximum_up(self):
    self._start(choice=8)
    self._push(self.UP5, 3)
    self.assertEqual(self._max(), 50)
    self._stalk(0)
    self._speed(40.2)
    self._push(self.DOWN5, 1)
    self._stalk(0)
    self.assertEqual(self._max(), 41)

  def test_never_more_than_the_driver_asked_for(self):
    """Random levers, real and lost frames, speeds and foot. The bound comes from what the lever really did."""
    rng = random.Random(1)
    for run in range(80 * len(PUSH_CHOICES)):
      loss, choice = rng.choice((0, 0, 0.1, 0.3, 0.6)), PUSH_CHOICES[run % len(PUSH_CHOICES)]
      self._start(maximum=rng.randint(25, 70), choice=choice)
      speed, highest = 50.0, self._max()        # highest: the most the driver ever asked for since the pull
      for _ in range(40):
        lever = rng.choice((0, self.UP, self.DOWN, self.UP5, self.DOWN5))
        seconds = rng.choice((0.1, 0.2, 0.4, 1.0, 2.5))
        before = self._max()
        passing = {self.UP5: self.UP, self.DOWN5: self.DOWN}.get(lever)
        if passing and rng.random() < 0.7:
          self._stalk(passing, 0.1, lambda: rng.random() < loss)
        held = max(0.0, seconds + 0.2 - 0.42)
        clicks = 1
        if lever == self.UP:
          clicks += int(held / 0.3) + 1
        if lever == self.UP5 and choice == 7:
          clicks += int(held / 0.2) + 1
        for _ in range(round(seconds * 10)):
          speed = max(5.0, min(80.0, speed + rng.uniform(-1, 1)))
          self._speed(speed)
          self._di(45, rng.choice((1, 2, 2, 4)))
          foot = rng.random() < 0.05
          was = self._max()
          self._rx(msg(0x108, 0, [0, 0, 0, 0, 0, 0, 50 if foot else 0, 0]))
          if self._max() > was:                 # only the foot, up to a speed that the car really has
            self.assertTrue(foot and self._max() <= min(highest, speed + 1))
            before = max(before, self._max())
          self._stalk(lever, 0.1, lambda: rng.random() < loss)
          if lever not in (self.UP, self.UP5):  # a push with a job of its own takes back the click it began with
            self.assertLessEqual(self._max(), before)
        if lever in (self.UP, self.UP5):
          self.assertLessEqual(self._max(), max(before + clicks, highest))
        else:
          self.assertLessEqual(self._max(), before)
        highest = max(highest, self._max())
        self._stalk(0, rng.choice((0.3, 0.6)))


class TestTeslaPreapBody(common.SafetyTestBase):
  """Single wipes (0x45, lever idle) and dipped beams (0x3E9)."""
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP | FLAG_STALK_ACC | FLAG_WIPE | FLAG_BEAM

  REAL = [0x40, 0xFF, 0x04, 0, 0, 0, 0x52, 0]  # logged: beam lever 1, wiper switch 2, counter 5

  def _live(self, t=1_000_000, gear=DRIVE, **change):
    self.safety.set_timer(t)
    self._rx(gear_msg(gear))
    dat = list(self.REAL)
    for i, v in change.items():
      dat[int(i[1:])] = v
    self._rx(msg(0x45, 0, dat))
    return dat

  @staticmethod
  def _wipe(dat, **change):
    dat = list(dat)
    dat[2] |= 0x10
    dat[6] = (dat[6] + 0x10) & 0xFF
    for i, v in change.items():
      dat[int(i[1:])] = v
    return msg(0x45, 0, dat)

  @staticmethod
  def _beam(decision=1, reason=1, **change):
    dat = [0xF1, decision << 2 | reason << 4, 0, 0, 0, 0, 0x30, 0]
    for i, v in change.items():
      dat[int(i[1:])] = v
    if "b7" not in change:
      dat[7] = (0xE9 + 0x03 + sum(dat[:7])) & 0xFF
    return msg(0x3E9, 0, dat)

  def test_wipe_is_exactly_the_live_frame_plus_the_button(self):
    dat = self._live()
    self.assertTrue(self._tx(self._wipe(dat)))
    for byte in range(7):
      for bit in range(8):
        if (byte, bit) == (0, 0):
          continue  # that is a cancel, always allowed
        self._reset_safety_hooks()
        self.safety.init_tests()
        dat = self._live()
        good = [*dat[:2], dat[2] | 0x10, *dat[3:6], dat[6] + 0x10]
        self.assertFalse(self._tx(self._wipe(dat, **{f"b{byte}": good[byte] ^ (1 << bit)})), (byte, bit))

  def test_wipe_needs_drive_a_fresh_frame_and_an_idle_lever(self):
    for gear in (0, PARK, REVERSE, NEUTRAL):
      self.assertFalse(self._tx(self._wipe(self._live(gear=gear))))
    for lever in (1, 2, 4, 8, 16, 32):
      dat = self._live(b0=0x40 | lever)
      self.assertFalse(self._tx(self._wipe(dat, b0=0x40)))
    self.assertFalse(self._tx(self._wipe(self._live(b2=0x14))))  # the driver's own press
    dat = self._live()
    self.safety.set_timer(1_350_000)
    self.assertFalse(self._tx(self._wipe(dat)))

  def test_wipe_spacing(self):
    self.assertTrue(self._tx(self._wipe(self._live(2_000_000))))
    self.assertFalse(self._tx(self._wipe(self._live(2_900_000))))
    self.assertTrue(self._tx(self._wipe(self._live(3_000_000))))

  def test_wipe_does_not_touch_the_cancel_echo(self):
    # our cancel, a wipe, then the cancel's echo: still not the driver's
    self.safety.set_timer(1_000_000)
    self._rx(gear_msg(4))
    self._rx(stalk_msg(0, 1))
    self._rx(stalk_msg(2, 2))
    self.assertTrue(self.safety.get_controls_allowed())
    dat = self._live(1_100_000)
    self.assertTrue(self._tx(msg(0x45, 0, [1] + [0] * 7)))
    self.assertTrue(self._tx(self._wipe(dat)))
    self._rx(stalk_msg(1, 9))
    self.assertTrue(self.safety.get_controls_allowed())

  def test_beams_can_only_be_dipped(self):
    allowed = []
    for decision in range(4):
      self._live(1_000_000 + decision * 200_000)
      if self._tx(self._beam(decision)):
        allowed.append(decision)
    self.assertEqual(allowed, [0, 1])

  def test_beam_frame_carries_nothing_else(self):
    t = 1_000_000
    for change in ({"b0": 0xF0}, {"b0": 0x01}, {"b0": 0xF5}, {"b0": 0x51}, {"b1": 0x15}, {"b1": 0x16}, {"b1": 0x94}, {"b2": 1}, {"b3": 1},
                   {"b4": 1}, {"b5": 1}, {"b6": 0x31}, {"b7": 0}):
      t += 200_000
      self._live(t)
      self.assertFalse(self._tx(self._beam(**change)), change)
    self._live(t + 200_000)
    self.assertTrue(self._tx(self._beam()))
    self._live(t + 250_000)
    self.assertFalse(self._tx(self._beam()))  # too soon

  def test_beams_need_the_drivers_lever_at_high(self):
    for i, lever in enumerate((0x00, 0x08, 0x0C)):
      self._live(1_000_000 + i * 200_000, b2=lever)
      self.assertFalse(self._tx(self._beam()))
    self._live(2_000_000, gear=PARK)
    self.assertFalse(self._tx(self._beam()))

  def test_blocked_without_the_flags(self):
    for param in (FLAG_PREAP | FLAG_STALK_ACC, FLAG_PREAP | FLAG_WIPE, FLAG_PREAP | FLAG_BEAM):
      self.safety.set_safety_hooks(self.SAFETY_MODEL, param)
      self.safety.init_tests()
      dat = self._live()
      self.assertEqual(self._tx(self._wipe(dat)), bool(param & FLAG_WIPE))
      self.assertEqual(self._tx(self._beam()), bool(param & FLAG_BEAM))


class TestTeslaPreapGtw(common.SafetyTestBase):
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP | FLAG_RADAR

  def _ignition_on(self):
    self._rx(ignition_msg(True, 0))
    self._rx(ignition_msg(True, 1))
    self.assertTrue(self.safety.get_tesla_preap_ignition())

  def test_gtw_requires_ignition(self):
    self._rx(msg(0x108, 0, bytes(8)))
    self.assertEqual(0, self.safety.get_tesla_preap_gtw_tx_count())
    self._ignition_on()
    self._rx(msg(0x108, 0, bytes(8)))
    self.assertEqual(1, self.safety.get_tesla_preap_gtw_tx_count())
    self.assertEqual(0x109, self.safety.get_tesla_preap_gtw_last_addr())

  def test_gtw_ignition_off_stops(self):
    self._ignition_on()
    self._rx(ignition_msg(False, 2))
    self.assertFalse(self.safety.get_tesla_preap_ignition())
    self._rx(msg(0x108, 0, bytes(8)))
    self.assertEqual(0, self.safety.get_tesla_preap_gtw_tx_count())

  def test_gtw_fixed_table_only(self):
    self._ignition_on()
    # wrong length, wrong bus, unknown address: no forwarding
    self._rx(msg(0x108, 0, bytes(6)))
    self._rx(msg(0x108, 2, bytes(8)))
    self._rx(msg(0x123, 0, bytes(8)))
    self._rx(msg(0x488, 0, bytes(4)))
    self.assertEqual(0, self.safety.get_tesla_preap_gtw_tx_count())
    # synthetic pair: ESP_115h (6 bytes) -> 0x129 + 0x1A9
    self._rx(msg(0x115, 0, bytes(6)))
    self.assertEqual(2, self.safety.get_tesla_preap_gtw_tx_count())
    self.assertEqual(0x1A9, self.safety.get_tesla_preap_gtw_last_addr())

  def test_gtw_relay_malfunction_blocks(self):
    self._ignition_on()
    self.safety.set_relay_malfunction(True)
    self._rx(msg(0x108, 0, bytes(8)))
    self.assertEqual(0, self.safety.get_tesla_preap_gtw_tx_count())


class TestTeslaPreapGtwFlagOff(common.SafetyTestBase):
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP

  def test_gtw_requires_radar_flag(self):
    self._rx(ignition_msg(True, 0))
    self._rx(ignition_msg(True, 1))
    self._rx(msg(0x108, 0, bytes(8)))
    self.assertEqual(0, self.safety.get_tesla_preap_gtw_tx_count())


class TestTeslaPreapDiagnosticTx(common.SafetyTestBase):
  """Parked diagnostic TX (owner-directed 2026-12-29): 0x602/0x730 only,
  flag + Park fresh + stopped + controls off + bus 0 + len 8 + rate limit."""
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP | FLAG_DIAGNOSTIC

  def _park(self, t=1_000_000):
    self.safety.set_timer(t)
    self._rx(gear_msg(PARK))
    self._rx(msg(0x155, 0, [0] * 8))  # speed zero

  def _diag(self, addr=0x602, bus=0, dat=(0x02, 0x10, 0x03, 0, 0, 0, 0, 0)):
    return msg(addr, bus, list(dat))

  def test_flag_on_park_stopped_allows(self):
    self._park()
    self.assertTrue(self._tx(self._diag(0x602)))
    self.safety.set_timer(1_000_000 + 60_000)
    self._rx(gear_msg(PARK))
    self.assertTrue(self._tx(self._diag(0x730)))

  def test_rate_limit_blocks_burst(self):
    self._park()
    self.assertTrue(self._tx(self._diag()))
    self.safety.set_timer(1_000_000 + 10_000)  # 10 ms later: too soon
    self._rx(gear_msg(PARK))
    self.assertFalse(self._tx(self._diag()))
    self.safety.set_timer(1_000_000 + 60_000)
    self._rx(gear_msg(PARK))
    self.assertTrue(self._tx(self._diag()))

  def test_wrong_gear_blocks(self):
    for gear in (REVERSE, NEUTRAL, DRIVE, 0, 7):
      self.safety.set_timer(1_000_000)
      self._rx(gear_msg(gear))
      self._rx(msg(0x155, 0, [0] * 8))
      self.assertFalse(self._tx(self._diag()), gear)

  def test_stale_gear_blocks(self):
    self._park()
    self.safety.set_timer(1_000_000 + 600_000)  # gear 600 ms old
    self.assertFalse(self._tx(self._diag()))

  def test_moving_blocks(self):
    self._park()
    self._rx(msg(0x155, 0, [0] * 5 + [36, 0, 0]))  # about 92 km/h
    self.assertFalse(self._tx(self._diag()))

  def test_controls_allowed_blocks(self):
    self.safety.set_timer(1_000_000)
    self._rx(gear_msg(PARK))
    self._rx(stalk_msg(0, 1))
    self._rx(stalk_msg(2, 2))  # pull: engage (works in Park)
    self.assertTrue(self.safety.get_controls_allowed())
    self._rx(msg(0x155, 0, [0] * 8))
    self.assertFalse(self._tx(self._diag()))

  def test_wrong_bus_length_and_pci_block(self):
    self._park()
    self.assertFalse(self._tx(self._diag(bus=1)))
    self.assertFalse(self._tx(self._diag(bus=2)))
    self.assertFalse(self._tx(msg(0x602, 0, [0x02, 0x10, 0x03])))  # len 3
    self.assertFalse(self._tx(self._diag(dat=(0x40, 0, 0, 0, 0, 0, 0, 0))))  # bad ISO-TP type
    self.assertFalse(self._tx(self._diag(dat=(0x00, 0, 0, 0, 0, 0, 0, 0))))  # empty single frame

  def test_other_diagnostic_addresses_still_blocked(self):
    self._park()
    for addr in (0x612, 0x7DF, 0x6F1, 0x244):
      self.assertFalse(self._tx(self._diag(addr)), hex(addr))


class TestTeslaPreapDiagnosticTxFlagOff(common.SafetyTestBase):
  """All-off equivalence: without the flag, diagnostic TX is blocked
  exactly as before this change, even parked and stopped."""
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = FLAG_PREAP

  def test_flag_off_blocks(self):
    self.safety.set_timer(1_000_000)
    self._rx(gear_msg(PARK))
    self._rx(msg(0x155, 0, [0] * 8))
    for addr in (0x602, 0x730):
      self.assertFalse(self._tx(msg(addr, 0, [0x02, 0x10, 0x03, 0, 0, 0, 0, 0])), hex(addr))


class TestTeslaModernNoGtw(common.SafetyTestBase):
  SAFETY_MODEL = CarParams.SafetyModel.tesla
  SAFETY_PARAM = 0

  def test_modern_tesla_no_gtw_no_preap_tx(self):
    self._rx(ignition_msg(True, 0))
    self._rx(ignition_msg(True, 1))
    self._rx(msg(0x108, 0, bytes(8)))
    self.assertEqual(0, self.safety.get_tesla_preap_gtw_tx_count())
    self.assertFalse(self.safety.get_tesla_preap_ignition())


class TestTeslaLegacyIgnition(common.CanIgnitionSafetyTest):
  DBC = "tesla_preap"
  IGNITION_VALUES = range(2)
  IGNITION_ON_VALUES = {1}  # GTW_driveRailReq
  IGNITION_COUNTER_MOD = 16
  IGNITION_BUSES = (0, 1)

  def _ignition_msg(self, value, counter=None, bus=0):
    return ignition_msg(bool(value), counter or 0, bus)


if __name__ == "__main__":
  unittest.main()
