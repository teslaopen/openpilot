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
    # Only Smooth caps comfort braking. Standard (the default) and Firm
    # have no comfort cap at all.
    self.assertEqual([dp.comfort_decel_cap(i) for i in range(3)], [-1.0, None, None])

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

  def test_defaults_are_historical_clip(self):
    # Default preferences (Standard acceleration, Standard braking) must
    # be exactly clip(a, ACCEL_MIN, ACCEL_MAX), emergency or not: the
    # default braking profile has no comfort cap.
    prefs = dp.DrivingPrefs()
    for emergency in (False, True):
      for a in (-10.0, -3.5, -1.5, -1.0, 0.0, 1.0, 2.0, 10.0):
        self.assertEqual(
          dp.apply_longitudinal_caps(a, prefs.accel_profile, prefs.decel_profile,
                                     self.ACCEL_MAX, self.ACCEL_MIN, emergency=emergency),
          max(self.ACCEL_MIN, min(self.ACCEL_MAX, a)), (a, emergency))

  def test_standard_and_firm_have_no_comfort_cap(self):
    for decel_profile in (1, 2):  # Standard, Firm
      self.assertEqual(dp.apply_longitudinal_caps(-3.0, 1, decel_profile, 2.0, -3.5, emergency=False), -3.0)
      self.assertEqual(dp.apply_longitudinal_caps(-10.0, 1, decel_profile, 2.0, -3.5, emergency=False), -3.5)

  def test_comfort_cap_only_non_emergency(self):
    self.assertEqual(dp.apply_longitudinal_caps(-3.0, 1, 0, 2.0, -3.5, emergency=False), -1.0)  # Smooth only
    for profile in range(3):
      self.assertEqual(dp.apply_longitudinal_caps(-3.0, profile, profile, 2.0, -3.5, emergency=True), -3.0)

  def test_accel_side(self):
    self.assertAlmostEqual(dp.apply_longitudinal_caps(5.0, 0, 1, 2.0, -3.5, emergency=False), 1.3)  # Gentle
    self.assertEqual(dp.apply_longitudinal_caps(5.0, 2, 1, 2.0, -3.5, emergency=False), 2.0)        # Brisk capped
    self.assertEqual(dp.apply_longitudinal_caps(0.5, 0, 1, 2.0, -3.5, emergency=False), 0.5)        # untouched


class TestFullBrakingAuthority(unittest.TestCase):
  def test_model_stop_e2e_and_curve_never_capped(self):
    # Smooth, no emergency, gentle model target, no curve: cap may apply.
    self.assertFalse(dp.needs_full_braking_authority(False, False, -0.5, 0.0, 0))
    # Model-requested stop, hard end-to-end braking, and curve slowing
    # each keep full authority even in Smooth.
    self.assertTrue(dp.needs_full_braking_authority(False, True, -0.5, 0.0, 0))
    self.assertTrue(dp.needs_full_braking_authority(False, False, -2.0, 0.0, 0))
    self.assertTrue(dp.needs_full_braking_authority(False, False, -0.5, -0.25, 0))
    self.assertTrue(dp.needs_full_braking_authority(True, False, 0.0, 0.0, 0))
    # Non-finite model/curve inputs fail toward full authority.
    self.assertTrue(dp.needs_full_braking_authority(False, False, float("nan"), 0.0, 0))
    self.assertTrue(dp.needs_full_braking_authority(False, False, 0.0, float("inf"), 0))

  def test_latch_holds_about_two_seconds(self):
    latch = dp.FullAuthorityLatch()
    self.assertFalse(latch.update(False, 0.05))
    self.assertTrue(latch.update(True, 0.05))
    # Still full authority for about 2 s after the need clears...
    held = 0.0
    while latch.update(False, 0.05):
      held += 0.05
      self.assertLess(held, 3.0)
    self.assertGreaterEqual(held, 1.9)
    self.assertLessEqual(held, 2.05)
    # ...and a fresh need re-arms it; reset clears it immediately.
    self.assertTrue(latch.update(True, 0.05))
    latch.reset()
    self.assertFalse(latch.update(False, 0.05))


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


class TestFailureLogLimiterAndOneTimeAlert(unittest.TestCase):
  def test_log_first_then_once_per_ten_seconds(self):
    limiter = dp.FailureLogLimiter()
    self.assertTrue(limiter.should_log(100.0))    # first failure logs at once
    self.assertFalse(limiter.should_log(100.01))  # next control cycle: quiet
    self.assertFalse(limiter.should_log(109.9))
    self.assertTrue(limiter.should_log(110.0))    # 10 seconds later: log again
    self.assertFalse(limiter.should_log(115.0))
    limiter.reset()                               # success ends the episode
    self.assertTrue(limiter.should_log(116.0))    # new failure logs at once

  def test_one_time_alert_rearms_after_clearing(self):
    alert = dp.OneTimeAlert()
    self.assertFalse(alert.update(False))
    self.assertTrue(alert.update(True))    # fires once
    self.assertFalse(alert.update(True))   # stays quiet while active
    self.assertFalse(alert.update(True))
    self.assertFalse(alert.update(False))  # clearing re-arms it
    self.assertTrue(alert.update(True))    # next episode fires again


if __name__ == "__main__":
  unittest.main()
