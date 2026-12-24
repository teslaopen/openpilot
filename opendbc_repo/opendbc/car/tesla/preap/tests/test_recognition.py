#!/usr/bin/env python3
"""Recognition gate: CAN sanity + fingerprint forcing, fail closed."""
import unittest

from opendbc.car.can_definitions import CanData
from opendbc.car.tesla.preap.recognition import (
  LATE_WAIT_S, PREAP_FINGERPRINT, REQUIRED_BUS0_MESSAGES, decide_forced_preap, preap_can_sanity,
  wait_for_late_messages)


def good_bus():
  return {0: dict(REQUIRED_BUS0_MESSAGES)}


class TestRecognition(unittest.TestCase):
  def test_sanity_passes_on_required_set(self):
    ok, problems = preap_can_sanity(dict(REQUIRED_BUS0_MESSAGES))
    self.assertTrue(ok, problems)

  def test_sanity_fails_missing_and_wrong_length(self):
    bus = dict(REQUIRED_BUS0_MESSAGES)
    del bus[0x368]
    bus[0x118] = 8  # DI_torque2 must be 6
    ok, problems = preap_can_sanity(bus)
    self.assertFalse(ok)
    self.assertEqual(len(problems), 2)

  def test_force_only_unmatched_with_opt_in_and_sanity(self):
    self.assertEqual(decide_forced_preap(None, True, good_bus()), PREAP_FINGERPRINT)
    self.assertIsNone(decide_forced_preap(None, False, good_bus()))
    self.assertIsNone(decide_forced_preap(None, True, {0: {}}))
    self.assertIsNone(decide_forced_preap(None, True, {}))

  def test_never_override_identified_car(self):
    self.assertIsNone(decide_forced_preap("TESLA_MODEL_S", True, good_bus()))
    self.assertIsNone(decide_forced_preap(PREAP_FINGERPRINT, True, good_bus()))


class LateBus:
  """A 100 Hz bus on which some messages start late. t doubles as the clock."""

  def __init__(self, late=(), start_s=0., lengths=None):
    self.t, self.late, self.start_s = 0., late, start_s
    self.lengths = {**REQUIRED_BUS0_MESSAGES, **(lengths or {})}

  def recv(self, wait_for_one=False):
    self.t += .01
    return [[CanData(a, bytes(n), 0) for a, n in self.lengths.items() if a not in self.late or self.t >= self.start_s]]

  def finger(self):
    return {0: {a: n for a, n in self.lengths.items() if a not in self.late}}


class TestLateMessages(unittest.TestCase):
  def wait(self, bus):
    finger = bus.finger()
    waited = wait_for_late_messages(bus.recv, finger, clock=lambda: bus.t)
    return decide_forced_preap(None, True, finger), waited

  def test_each_message_may_come_late(self):
    for addr in REQUIRED_BUS0_MESSAGES:
      forced, waited = self.wait(LateBus(late=(addr,), start_s=30.))
      self.assertEqual(forced, PREAP_FINGERPRINT, hex(addr))
      self.assertLess(waited, 30.1)

  def test_gives_up_when_it_never_comes(self):
    forced, waited = self.wait(LateBus(late=(0x318,), start_s=1e9))
    self.assertIsNone(forced)
    self.assertAlmostEqual(waited, LATE_WAIT_S, delta=.1)

  def test_wrong_length_is_another_car(self):
    forced, waited = self.wait(LateBus(late=(0x368,), start_s=5., lengths={0x118: 8}))
    self.assertIsNone(forced)
    self.assertEqual(waited, 0)

  def test_late_message_with_wrong_length(self):
    forced, waited = self.wait(LateBus(late=(0x368,), start_s=5., lengths={0x368: 4}))
    self.assertIsNone(forced)
    self.assertLess(waited, 5.1)

  def test_silent_bus_does_not_hang(self):
    t = [0.]

    def silent(wait_for_one=False):
      t[0] += .1
      return []

    self.assertAlmostEqual(wait_for_late_messages(silent, {}, clock=lambda: t[0]), LATE_WAIT_S, delta=.2)


if __name__ == "__main__":
  unittest.main()
