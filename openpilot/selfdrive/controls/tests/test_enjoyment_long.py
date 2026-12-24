"""Curve speed / speed-limit assist / conditional experimental helpers."""
import unittest

from openpilot.selfdrive.controls.lib.enjoyment_long import (
  bound_experimental_accel, clamp_curve_strength, clamp_speed_limit_offset_mph,
  conditional_experimental_active, curve_accel_cap, speed_limit_accel, speed_limit_cap_ms,
)

MPH = 0.44704


class TestEnjoymentLong(unittest.TestCase):
  def test_clamps(self):
    assert clamp_curve_strength(-1) == 0 and clamp_curve_strength(9) == 2
    assert clamp_curve_strength(None) == 1
    assert clamp_speed_limit_offset_mph(-99) == -10
    assert clamp_speed_limit_offset_mph(99) == 15
    assert clamp_speed_limit_offset_mph(None) == 0

  def test_curve_cap_off_by_default_and_never_positive(self):
    assert curve_accel_cap(-0.5) is None
    assert curve_accel_cap(0.0, enabled=True) is None
    assert curve_accel_cap(0.3, enabled=True) is None
    assert curve_accel_cap(-0.5, strength=0, enabled=True) == -0.25
    assert curve_accel_cap(-0.5, strength=1, enabled=True) == -0.5
    assert curve_accel_cap(-0.5, strength=2, enabled=True) == -0.75
    assert curve_accel_cap(-5.0, strength=2, enabled=True) == -1.0

  def test_speed_limit_cap_never_above_driver_max(self):
    cap = speed_limit_cap_ms(55 * MPH, offset_mph=15, driver_max_ms=60 * MPH, enabled=True)
    assert abs(cap - 60 * MPH) < 1e-9
    cap = speed_limit_cap_ms(55 * MPH, offset_mph=5, driver_max_ms=70 * MPH, enabled=True)
    assert abs(cap - 60 * MPH) < 1e-9
    cap = speed_limit_cap_ms(55 * MPH, offset_mph=-10, driver_max_ms=70 * MPH, enabled=True)
    assert abs(cap - 45 * MPH) < 1e-9

  def test_speed_limit_bad_data_no_effect(self):
    base = dict(offset_mph=0, driver_max_ms=60 * MPH, enabled=True)
    assert speed_limit_cap_ms(55 * MPH, enabled=False, driver_max_ms=60 * MPH) is None
    assert speed_limit_cap_ms(None, **base) is None
    assert speed_limit_cap_ms(0, **base) is None
    assert speed_limit_cap_ms(200 * MPH, **base) is None
    assert speed_limit_cap_ms(55 * MPH, valid=False, **base) is None
    assert speed_limit_cap_ms(55 * MPH, age_s=11, **base) is None
    assert speed_limit_cap_ms(55 * MPH, age_s=-1, **base) is None
    assert speed_limit_cap_ms(55 * MPH, driver_max_ms=None, enabled=True) is None
    assert speed_limit_cap_ms(55 * MPH, driver_max_ms=0, enabled=True) is None

  def test_speed_limit_accel_only_slows(self):
    assert speed_limit_accel(20, 25) is None
    assert speed_limit_accel(25, 25) is None
    assert speed_limit_accel(30, None) is None
    assert speed_limit_accel(26, 25) == -0.3
    assert speed_limit_accel(40, 25) == -0.8

  def test_conditional_experimental_triggers(self):
    assert not conditional_experimental_active(trigger_curve=True, curve_offset=-0.5)
    assert conditional_experimental_active(enabled=True, trigger_curve=True, curve_offset=-0.5)
    assert not conditional_experimental_active(enabled=True, trigger_curve=True, curve_offset=0.0)
    assert conditional_experimental_active(enabled=True, trigger_lead=True, lead_present=True)
    assert not conditional_experimental_active(enabled=True, trigger_lead=True, lead_present=False)
    # Stop trigger: no brake authority, no promise.
    assert not conditional_experimental_active(enabled=True, trigger_stop=True, stop_ahead=True,
                                               brake_authority=False)
    assert conditional_experimental_active(enabled=True, trigger_stop=True, stop_ahead=True,
                                           brake_authority=True)

  def test_bound_experimental_accel(self):
    assert bound_experimental_accel(1.5, 20, 30) == 1.5
    assert bound_experimental_accel(1.5, 29.6, 30) == 0.0
    assert bound_experimental_accel(-1.0, 35, 30) == -1.0
    assert bound_experimental_accel(1.5, 35, None) == 1.5


if __name__ == "__main__":
  unittest.main()
