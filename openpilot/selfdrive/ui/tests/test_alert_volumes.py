"""Routine-alert volume: safety floor can never quiet a warning."""
import unittest

from openpilot.selfdrive.ui.lib.alert_volumes import (
  clamp_routine_volume_index, routine_volume_percent, volume_factor,
)

WARNINGS = [
  ("preapBrakeSoon/warning", "preAlert"),
  ("preapBrakeNow/warning", "warningSoft"),
  ("preapBrakeNow/permanent", "warningSoft"),
  ("driverDistracted/warning", "promptDistracted"),
  ("driverUnresponsive/warning", "warningImmediateUser"),
  ("steerRequired/warning", "prompt"),
  ("fcw/warning", "warningSoft"),
  ("controlsMismatch/warning", "warningImmediateSystem"),
  ("", "warningSoft"),
  ("somethingNew/warning", "promptRepeat"),
  ("", ""),
]


class TestAlertVolumes(unittest.TestCase):
  def test_default_is_exactly_stock_for_everything(self):
    for alert_type, audible in WARNINGS + [("preapLeadDeparted/warning", "preAlert"),
                                           ("", "engage"), ("", "disengage"), ("", "refuse")]:
      self.assertEqual(volume_factor(alert_type, audible, 3), 1.0, (alert_type, audible))

  def test_warnings_floored_at_stock_at_every_setting(self):
    for index in range(4):
      for alert_type, audible in WARNINGS:
        self.assertEqual(volume_factor(alert_type, audible, index), 1.0, (index, alert_type, audible))

  def test_routine_sounds_scale(self):
    self.assertEqual(volume_factor("", "engage", 0), 0.25)
    self.assertEqual(volume_factor("", "disengage", 1), 0.5)
    self.assertEqual(volume_factor("", "refuse", 2), 0.75)
    # chimes share preAlert with the brake warning: matched by type only
    self.assertEqual(volume_factor("preapLeadDeparted/warning", "preAlert", 0), 0.25)
    self.assertEqual(volume_factor("preapCheckTheLight/warning", "preAlert", 1), 0.5)
    self.assertEqual(volume_factor("preapBrakeSoon/warning", "preAlert", 0), 1.0)

  def test_index_clamped(self):
    self.assertEqual(clamp_routine_volume_index(-5), 0)
    self.assertEqual(clamp_routine_volume_index(99), 3)
    self.assertEqual(clamp_routine_volume_index(None), 3)
    self.assertEqual(clamp_routine_volume_index("junk"), 3)
    self.assertEqual(routine_volume_percent(0), 25)


if __name__ == "__main__":
  unittest.main()
