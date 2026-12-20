#!/usr/bin/env python3
"""Dependency-free tests for driving_prefs.

Run: python3 -m unittest openpilot.selfdrive.controls.tests.test_driving_prefs
or directly: python3 openpilot/selfdrive/controls/tests/test_driving_prefs.py
The module under test is loaded by file path so no cereal/params imports are
needed.
"""
import importlib.util
import math
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SPEC = importlib.util.spec_from_file_location(
  "driving_prefs", os.path.join(_HERE, "..", "lib", "driving_prefs.py"))
dp = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dp
_SPEC.loader.exec_module(dp)


class TestClamping(unittest.TestCase):
  def test_defaults(self):
    prefs = dp.DrivingPrefs()
    self.assertEqual((prefs.follow_distance, prefs.accel_profile,
                      prefs.decel_profile, prefs.lane_offset_cm), (5, 1, 1, 0))

  def test_clamp_ranges(self):
    self.assertEqual(dp.clamp_follow_distance(0), 1)
    self.assertEqual(dp.clamp_follow_distance(99), 7)
    self.assertEqual(dp.clamp_profile(-3), 0)
    self.assertEqual(dp.clamp_profile(7), 2)
    self.assertEqual(dp.clamp_lane_offset_cm(999), 60)
    self.assertEqual(dp.clamp_lane_offset_cm(-999), -60)
    self.assertEqual(dp.clamp_lane_offset_cm(24), 20)
    self.assertEqual(dp.clamp_lane_offset_cm(-26), -30)

  def test_garbage_falls_back_to_defaults(self):
    for bad in (None, "x", float("nan"), float("inf"), object()):
      self.assertEqual(dp.clamp_follow_distance(bad), 5, bad)
      self.assertEqual(dp.clamp_profile(bad), 1, bad)
      self.assertEqual(dp.clamp_lane_offset_cm(bad), 0, bad)

  def test_from_raw(self):
    prefs = dp.DrivingPrefs.from_raw(follow_distance=9, accel_profile=0,
                                     decel_profile=None, lane_offset_cm=35)
    self.assertEqual((prefs.follow_distance, prefs.accel_profile,
                      prefs.decel_profile, prefs.lane_offset_cm), (7, 0, 1, 40))


class TestFollowSeconds(unittest.TestCase):
  def test_mapping(self):
    self.assertEqual([dp.follow_seconds(i) for i in range(1, 8)],
                     [0.7, 0.9, 1.1, 1.25, 1.45, 1.7, 1.9])

  def test_default_is_current_standard(self):
    # long_mpc.get_T_FOLLOW: standard/relaxed 1.45, aggressive 1.25.
    self.assertEqual(dp.follow_seconds(5), 1.45)
    self.assertEqual(dp.follow_seconds(4), 1.25)

  def test_monotonic_and_clamped(self):
    vals = [dp.follow_seconds(i) for i in range(1, 8)]
    self.assertEqual(vals, sorted(vals))
    self.assertEqual(dp.follow_seconds(0), 0.7)
    self.assertEqual(dp.follow_seconds(100), 1.9)


class TestAccelAndJerk(unittest.TestCase):
  def test_accel_cap_factors(self):
    self.assertEqual([dp.accel_cap_factor(i) for i in range(3)], [0.65, 1.0, 1.25])

  def test_accel_cap_never_above_ceiling(self):
    for ceiling in (0.5, 1.2, 2.0):
      self.assertAlmostEqual(dp.accel_cap(0, ceiling), 0.65 * ceiling)
      self.assertEqual(dp.accel_cap(1, ceiling), ceiling)
      # Brisk's 1.25x is capped back to the existing ceiling.
      self.assertEqual(dp.accel_cap(2, ceiling), ceiling)

  def test_jerk_cost_factor(self):
    self.assertEqual(dp.jerk_cost_factor(1, 1), 1.0)   # defaults exact
    self.assertGreater(dp.jerk_cost_factor(0, 0), 1.0)  # gentler/smoother
    self.assertLess(dp.jerk_cost_factor(2, 2), 1.0)     # brisker/firmer
    self.assertAlmostEqual(dp.jerk_cost_factor(0, 1), math.sqrt(1.6))
    self.assertAlmostEqual(dp.jerk_cost_factor(1, 2), math.sqrt(0.7))


class TestComfortDecelAndEmergency(unittest.TestCase):
  def test_comfort_caps(self):
    self.assertEqual([dp.comfort_decel_cap(i) for i in range(3)], [-1.0, -1.5, -1.5])

  def test_safe_follow_gap_equal_speeds(self):
    # t_follow * v + STOP_DISTANCE when lead speed == ego speed.
    self.assertAlmostEqual(dp.safe_follow_gap(20.0, 20.0, 1.45), 1.45 * 20.0 + 6.0)
    self.assertAlmostEqual(dp.safe_follow_gap(0.0, 0.0, 1.45), 6.0)

  def test_emergency_inside_safe_gap(self):
    gap = dp.safe_follow_gap(25.0, 25.0, 1.45)
    self.assertTrue(dp.is_emergency_braking(25.0, True, gap - 1.0, 25.0, 1.45))
    self.assertTrue(dp.is_emergency_braking(25.0, True, gap, 25.0, 1.45))
    self.assertFalse(dp.is_emergency_braking(25.0, True, gap + 5.0, 25.0, 1.45))

  def test_emergency_stopped_lead(self):
    # Stopped lead: safe gap includes full ego stopping distance.
    gap = dp.safe_follow_gap(20.0, 0.0, 1.45)
    self.assertTrue(dp.is_emergency_braking(20.0, True, gap - 1.0, 0.0, 1.45))
    self.assertFalse(dp.is_emergency_braking(20.0, True, gap + 10.0, 0.0, 1.45))

  def test_emergency_fcw_force_decel_and_no_lead(self):
    self.assertTrue(dp.is_emergency_braking(20.0, False, 0.0, 0.0, 1.45, fcw=True))
    self.assertTrue(dp.is_emergency_braking(20.0, False, 0.0, 0.0, 1.45, force_decel=True))
    self.assertFalse(dp.is_emergency_braking(20.0, False, 0.0, 0.0, 1.45))

  def test_emergency_nan_fails_toward_full_authority(self):
    self.assertTrue(dp.is_emergency_braking(20.0, True, float("nan"), 10.0, 1.45))


class TestApplyCaps(unittest.TestCase):
  ACCEL_MAX, ACCEL_MIN = 2.0, -3.5  # representative existing limits

  def test_standard_emergency_is_historical_clip(self):
    for a in (-10.0, -3.5, -1.0, 0.0, 1.0, 2.0, 10.0):
      self.assertEqual(
        dp.apply_longitudinal_caps(a, 1, 1, self.ACCEL_MAX, self.ACCEL_MIN, emergency=True),
        max(self.ACCEL_MIN, min(self.ACCEL_MAX, a)))

  def test_comfort_cap_only_non_emergency(self):
    self.assertEqual(dp.apply_longitudinal_caps(-3.0, 1, 0, 2.0, -3.5, emergency=False), -1.0)  # Smooth
    self.assertEqual(dp.apply_longitudinal_caps(-3.0, 1, 1, 2.0, -3.5, emergency=False), -1.5)  # Standard
    self.assertEqual(dp.apply_longitudinal_caps(-3.0, 1, 2, 2.0, -3.5, emergency=False), -1.5)  # Firm
    for profile in range(3):
      self.assertEqual(dp.apply_longitudinal_caps(-3.0, profile, profile, 2.0, -3.5, emergency=True), -3.0)

  def test_accel_side(self):
    self.assertAlmostEqual(dp.apply_longitudinal_caps(5.0, 0, 1, 2.0, -3.5, emergency=False), 1.3)  # Gentle
    self.assertEqual(dp.apply_longitudinal_caps(5.0, 2, 1, 2.0, -3.5, emergency=False), 2.0)        # Brisk capped
    self.assertEqual(dp.apply_longitudinal_caps(0.5, 0, 1, 2.0, -3.5, emergency=False), 0.5)        # untouched


class _FakeParams:
  def __init__(self, values):
    self.values = values

  def get(self, key, return_default=False):
    return self.values.get(key)


class TestReadPrefs(unittest.TestCase):
  def test_read_and_clamp(self):
    prefs = dp.read_driving_prefs(_FakeParams({
      "NAPFollowDistance": 6, "DrivingAccelProfile": 2,
      "DrivingDecelProfile": 0, "DrivingLaneOffsetCm": -40}))
    self.assertEqual((prefs.follow_distance, prefs.accel_profile,
                      prefs.decel_profile, prefs.lane_offset_cm), (6, 2, 0, -40))
    self.assertEqual(prefs.t_follow, 1.7)

  def test_missing_and_broken_params_default(self):
    self.assertEqual(dp.read_driving_prefs(_FakeParams({})), dp.DrivingPrefs())

    class Boom:
      def get(self, key, return_default=False):
        raise RuntimeError("no params")
    self.assertEqual(dp.read_driving_prefs(Boom()), dp.DrivingPrefs())


if __name__ == "__main__":
  unittest.main()
