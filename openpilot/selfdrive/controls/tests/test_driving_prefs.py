#!/usr/bin/env python3
"""Tests for driving_prefs. Dependency-free: loads the module by file
path so it runs off-car with plain python3 -m unittest (also
pytest-compatible when the repo environment is available)."""
import importlib.util
import os
import sys
import unittest

_spec = importlib.util.spec_from_file_location(
  "driving_prefs",
  os.path.join(os.path.dirname(__file__), "..", "lib", "driving_prefs.py"))
dp = importlib.util.module_from_spec(_spec)
sys.modules["driving_prefs"] = dp
_spec.loader.exec_module(dp)


class TestClamping(unittest.TestCase):
  def test_follow_distance(self):
    self.assertEqual(dp.clamp_follow_distance(5), 5)
    self.assertEqual(dp.clamp_follow_distance(1), 1)
    self.assertEqual(dp.clamp_follow_distance(7), 7)
    self.assertEqual(dp.clamp_follow_distance(0), 1)
    self.assertEqual(dp.clamp_follow_distance(99), 7)
    self.assertEqual(dp.clamp_follow_distance(None), 5)      # default
    self.assertEqual(dp.clamp_follow_distance("junk"), 5)
    self.assertEqual(dp.clamp_follow_distance(float("nan")), 5)

  def test_profiles(self):
    for clamp in (dp.clamp_accel_profile, dp.clamp_decel_profile):
      self.assertEqual(clamp(0), 0)
      self.assertEqual(clamp(1), 1)
      self.assertEqual(clamp(2), 2)
      self.assertEqual(clamp(-3), 0)
      self.assertEqual(clamp(9), 2)
      self.assertEqual(clamp(None), 1)                      # Standard
      self.assertEqual(clamp(float("inf")), 1)

  def test_lane_offset(self):
    self.assertEqual(dp.clamp_lane_offset_cm(0), 0)
    self.assertEqual(dp.clamp_lane_offset_cm(60), 60)
    self.assertEqual(dp.clamp_lane_offset_cm(-60), -60)
    self.assertEqual(dp.clamp_lane_offset_cm(999), 60)
    self.assertEqual(dp.clamp_lane_offset_cm(-999), -60)
    self.assertEqual(dp.clamp_lane_offset_cm(24), 20)       # 10 cm steps
    self.assertEqual(dp.clamp_lane_offset_cm(26), 30)
    self.assertEqual(dp.clamp_lane_offset_cm(None), 0)


class TestFollowSeconds(unittest.TestCase):
  def test_two_seconds_at_least_three_by_default(self):
    seconds = [dp.preap_follow_seconds(step) for step in range(dp.FOLLOW_DISTANCE_MIN, dp.FOLLOW_DISTANCE_MAX + 1)]
    self.assertEqual(seconds, [2.0, 2.2, 2.5, 2.8, 3.0, 3.5, 4.0])
    self.assertEqual(dp.preap_follow_seconds(None), 3.0)
    self.assertEqual([dp.preap_follow_seconds(step) for step in range(dp.FOLLOW_DISTANCE_SHORTEST, dp.FOLLOW_DISTANCE_MIN)],
                     [0.7, 1.0, 1.2, 1.5, 1.8])
    self.assertEqual(dp.preap_follow_seconds(-99), 0.7)

  def test_under_two_seconds_only_with_the_warning_accepted(self):
    for saved, seconds in ((-9, 0.7), (-4, 0.7), (-3, 1.0), (0, 1.8), (1, 2.0), (5, 3.0), (7, 4.0), (None, 3.0)):
      self.assertEqual(dp.preap_follow_seconds(dp.follow_step(saved, True)), seconds)
      self.assertEqual(dp.preap_follow_seconds(dp.follow_step(saved, False)), max(2.0, seconds))

  def test_the_car_code_counts_the_same_steps(self):
    from opendbc.car.tesla.preap import nap_params
    self.assertEqual((nap_params.FOLLOW_GAP_SHORTEST, nap_params.FOLLOW_GAP_MIN, nap_params.FOLLOW_GAP_MAX, nap_params.FOLLOW_GAP_DEFAULT),
                     (dp.FOLLOW_DISTANCE_SHORTEST, dp.FOLLOW_DISTANCE_MIN, dp.FOLLOW_DISTANCE_MAX, dp.DEFAULT_FOLLOW_DISTANCE))
    for saved in (-9, -4, 0, 1, 7, 9, None, "x"):
      for accepted in (False, True):
        self.assertEqual(nap_params.clamp_follow_gap(saved, accepted), dp.follow_step(saved, accepted))

  def test_setting_saved_by_an_older_version_is_not_read(self):
    self.assertNotEqual(dp.PARAM_FOLLOW_DISTANCE, "NAPFollowDistance")  # 1-13 = 0.7-4.0 s there


class TestDefaultsExact(unittest.TestCase):
  """Standard/Standard/0 must reproduce current numbers exactly."""

  def test_accel_bound_unchanged(self):
    for bound in (0.0, 0.6, 0.8, 1.2, 1.6):
      self.assertEqual(dp.accel_clip_bound(bound, dp.ACCEL_STANDARD, ceiling=1.6), bound)
    self.assertEqual(dp.accel_cap_factor(dp.ACCEL_STANDARD), 1.0)

  def test_jerk_factor_one(self):
    self.assertEqual(dp.jerk_cost_factor(dp.ACCEL_STANDARD, dp.DECEL_STANDARD), 1.0)

  def test_decel_cap_standard_is_pid_floor(self):
    self.assertEqual(dp.comfort_decel_cap(dp.DECEL_STANDARD, emergency=False), -1.5)
    self.assertEqual(dp.comfort_decel_cap(dp.DECEL_STANDARD, emergency=True), -1.5)


class TestAccelProfiles(unittest.TestCase):
  def test_gentle_lowers_bound(self):
    self.assertAlmostEqual(dp.accel_clip_bound(1.2, dp.ACCEL_GENTLE, ceiling=1.2), 0.78)

  def test_brisk_raises_lowered_bound_but_never_above_ceiling(self):
    self.assertAlmostEqual(dp.accel_clip_bound(0.8, dp.ACCEL_BRISK, ceiling=1.2), 1.0)
    self.assertEqual(dp.accel_clip_bound(1.2, dp.ACCEL_BRISK, ceiling=1.2), 1.2)
    self.assertEqual(dp.accel_clip_bound(1.1, dp.ACCEL_BRISK, ceiling=1.2), 1.2)

  def test_nonpositive_bound_untouched(self):
    for profile in (dp.ACCEL_GENTLE, dp.ACCEL_BRISK):
      self.assertEqual(dp.accel_clip_bound(-0.5, profile, ceiling=1.2), -0.5)
      self.assertEqual(dp.accel_clip_bound(0.0, profile, ceiling=1.2), 0.0)


class TestDecelProfiles(unittest.TestCase):
  def test_smooth_caps_comfort_decel(self):
    self.assertEqual(dp.comfort_decel_cap(dp.DECEL_SMOOTH, emergency=False), -1.0)

  def test_emergency_never_reduced(self):
    for profile in (dp.DECEL_SMOOTH, dp.DECEL_STANDARD, dp.DECEL_FIRM):
      self.assertEqual(dp.comfort_decel_cap(profile, emergency=True), -1.5)

  def test_firm_never_exceeds_pid_floor(self):
    self.assertEqual(dp.comfort_decel_cap(dp.DECEL_FIRM, emergency=False), -1.5)


class TestJerkFactors(unittest.TestCase):
  def test_direction(self):
    self.assertGreater(dp.jerk_cost_factor(dp.ACCEL_GENTLE, dp.DECEL_STANDARD), 1.0)
    self.assertGreater(dp.jerk_cost_factor(dp.ACCEL_STANDARD, dp.DECEL_SMOOTH), 1.0)
    self.assertLess(dp.jerk_cost_factor(dp.ACCEL_BRISK, dp.DECEL_STANDARD), 1.0)
    self.assertLess(dp.jerk_cost_factor(dp.ACCEL_STANDARD, dp.DECEL_FIRM), 1.0)

  def test_extremes(self):
    self.assertAlmostEqual(dp.jerk_cost_factor(dp.ACCEL_GENTLE, dp.DECEL_SMOOTH), 2.56)
    self.assertAlmostEqual(dp.jerk_cost_factor(dp.ACCEL_BRISK, dp.DECEL_FIRM), 0.36)


class TestLabels(unittest.TestCase):
  def test_lane_offset_label(self):
    self.assertEqual(dp.lane_offset_label(0), "Center")
    self.assertEqual(dp.lane_offset_label(30), "30 cm right")
    self.assertEqual(dp.lane_offset_label(-20), "20 cm left")
    self.assertEqual(dp.lane_offset_label(999), "60 cm right")


class TestAutospeedGating(unittest.TestCase):
  def test_preap_no_brake_paths_exclude_e2e(self):
    # Stalk following / stock cruise: alpha (gas+brake) off by default.
    self.assertFalse(dp.e2e_autospeed_allowed(is_preap=True, alpha_longitudinal_enabled=False))

  def test_preap_alpha_allows_e2e(self):
    self.assertTrue(dp.e2e_autospeed_allowed(is_preap=True, alpha_longitudinal_enabled=True, brake_authority=True))

  def test_non_preap_keeps_upstream(self):
    self.assertTrue(dp.e2e_autospeed_allowed(is_preap=False, alpha_longitudinal_enabled=False))
    self.assertTrue(dp.e2e_autospeed_allowed(is_preap=False, alpha_longitudinal_enabled=True))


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


def test_autospeed_requires_brake_authority():
  # Stalk-tap car: alpha on but no pedal/iBooster -> still no autospeed.
  assert dp.e2e_autospeed_allowed(True, True, brake_authority=False) is False
  assert dp.e2e_autospeed_allowed(True, True, brake_authority=True) is True
  assert dp.e2e_autospeed_allowed(True, False, brake_authority=True) is False
