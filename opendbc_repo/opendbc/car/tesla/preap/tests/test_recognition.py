#!/usr/bin/env python3
"""Recognition gate: CAN sanity + fingerprint forcing, fail closed."""
import unittest

from opendbc.car.tesla.preap.recognition import (
  PREAP_FINGERPRINT, REQUIRED_BUS0_MESSAGES, decide_forced_preap, preap_can_sanity)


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


if __name__ == "__main__":
  unittest.main()
