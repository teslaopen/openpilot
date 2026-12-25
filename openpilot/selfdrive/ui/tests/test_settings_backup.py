"""Settings backup/restore (experimental): allowlist, safety exclusions,
validation before any write, and all-off equivalence (no backup saved and
nothing restored changes nothing)."""
import datetime
import pathlib
import re
import unittest

from openpilot.selfdrive.ui.lib.settings_backup import (
  BACKUP_PARAM, NEVER_BACKUP, WARNED_KEYS, allowed_keys, apply_backup, backup_keys,
  backup_summary, backup_to_text, make_backup, parse_backup,
)

# Keys the real parameter store declares. FakeParams refuses anything else,
# like the real store does (UnknownKeyName), so a bogus key in the backup
# list fails here instead of crashing a screen on the device.
_PARAMS_KEYS_H = pathlib.Path(__file__).resolve().parents[3] / "common" / "params_keys.h"
DECLARED_KEYS = frozenset(re.findall(r'\{"([A-Za-z0-9_]+)",', _PARAMS_KEYS_H.read_text()))

KEYS = ["NAPCurveSpeed", "NAPCurveSpeedStrength", "NAPTheme", "DrivingLaneOffsetCm",
        "DriverMonitoringEnabled", "DriverMonitoringOffAcknowledged", "NAPForcePreAP",
        "NAPPedalCalibMin", "NAPCruiseTune", BACKUP_PARAM]
WHEN = datetime.datetime(2026, 12, 24, 16, 30, tzinfo=datetime.timezone.utc)


class FakeParams:
  def __init__(self, values=None):
    self.values = dict(values or {})
    self.writes = []

  def _check(self, key):
    if key not in DECLARED_KEYS:
      raise KeyError(f"UnknownKeyName: {key!r} is not declared in params_keys.h")

  def get(self, key):
    self._check(key)
    return self.values.get(key)

  def put(self, key, value):
    self._check(key)
    self.writes.append((key, value))
    self.values[key] = value

  def put_bool(self, key, value):
    self._check(key)
    self.writes.append((key, value))
    self.values[key] = value


class TestSettingsBackup(unittest.TestCase):
  def test_allowlist_drops_safety_and_calibration(self):
    self.assertEqual(allowed_keys(KEYS),
                     ["NAPCurveSpeed", "NAPCurveSpeedStrength", "NAPTheme", "DrivingLaneOffsetCm"])
    for key in NEVER_BACKUP:
      self.assertNotIn(key, allowed_keys(KEYS + [key]))

  def test_round_trip_restores_only_allowlisted(self):
    source = FakeParams({"NAPCurveSpeed": True, "NAPCurveSpeedStrength": 2,
                         "DriverMonitoringEnabled": False, "NAPForcePreAP": True})
    backup = make_backup(source, KEYS, now=WHEN, version="test")
    self.assertEqual(backup["settings"], {"NAPCurveSpeed": True, "NAPCurveSpeedStrength": 2})
    parsed, errors = parse_backup(backup_to_text(backup))
    self.assertEqual(errors, [])
    target = FakeParams({"NAPCurveSpeed": False, "DriverMonitoringEnabled": True})
    result = apply_backup(target, parsed, KEYS)
    self.assertEqual(result["applied"], ["NAPCurveSpeed", "NAPCurveSpeedStrength"])
    self.assertEqual(result["ignored"], [])
    self.assertTrue(target.values["NAPCurveSpeed"])
    self.assertTrue(target.values["DriverMonitoringEnabled"])  # untouched

  def test_unstored_settings_stay_out_so_defaults_are_not_frozen(self):
    backup = make_backup(FakeParams({"NAPTheme": 1}), KEYS, now=WHEN)
    self.assertEqual(backup["settings"], {"NAPTheme": 1})

  def test_hand_edited_backup_cannot_smuggle_safety_state(self):
    backup = {"format": "teslaopen-settings-backup", "version": 1, "saved_at": "x",
              "settings": {"DriverMonitoringEnabled": False,
                           "DriverMonitoringOffAcknowledged": True,
                           "NAPCurveSpeed": True, "SomethingElse": 1}}
    target = FakeParams({"DriverMonitoringEnabled": True})
    result = apply_backup(target, backup, KEYS)
    self.assertEqual(result["applied"], ["NAPCurveSpeed"])
    self.assertEqual(sorted(result["ignored"]),
                     ["DriverMonitoringEnabled", "DriverMonitoringOffAcknowledged", "SomethingElse"])
    self.assertTrue(target.values["DriverMonitoringEnabled"])

  def test_damaged_backup_changes_nothing(self):
    for text in ("", "not json", "[]", '{"format": "other", "version": 1, "settings": {}}',
                 '{"format": "teslaopen-settings-backup", "version": 99, "settings": {}}',
                 '{"format": "teslaopen-settings-backup", "version": 1, "settings": {"NAPTheme": {"x": 1}}}'):
      backup, errors = parse_backup(text)
      self.assertIsNone(backup, text)
      self.assertTrue(errors, text)

  def test_non_scalar_values_skipped_on_save(self):
    backup = make_backup(FakeParams({"NAPTheme": {"nested": 1}, "NAPCurveSpeed": False}), KEYS, now=WHEN)
    self.assertEqual(backup["settings"], {"NAPCurveSpeed": False})
    self.assertEqual(backup["skipped"], ["NAPTheme"])

  def test_summary_plain_words(self):
    self.assertEqual(backup_summary(None), "No copy saved yet.")
    backup = make_backup(FakeParams({"NAPTheme": 1}), KEYS, now=WHEN)
    self.assertEqual(backup_summary(backup), "Copy saved 2026-12-24 16:30 UTC, 1 setting.")


  def test_warned_features_never_restored(self):
    # Off until their warning is accepted in person; a restore is not that.
    self.assertTrue(WARNED_KEYS <= NEVER_BACKUP)
    for key in ("NAPSignalLaneChange", "NAPTurnSteering", "NAPClosedCourseJoystick", "NAPRegenAlarm", "NAPRegenAlarmAccepted"):
      self.assertIn(key, WARNED_KEYS)
      self.assertNotIn(key, allowed_keys(KEYS + [key]))

  def test_backup_keys_skips_class_dunders_and_warned(self):
    class FakeKeys:
      CURVE = "NAPCurveSpeed"
      LANE_CHANGE = "NAPSignalLaneChange"
      BACKUP = BACKUP_PARAM
      NUMBER = 3
    keys = backup_keys(FakeKeys, ["DrivingLaneOffsetCm"])
    self.assertEqual(keys, ["NAPCurveSpeed", "DrivingLaneOffsetCm"])
    # every returned key is one the real store accepts
    params = FakeParams({"NAPCurveSpeed": True})
    backup = make_backup(params, keys, now=WHEN)
    self.assertEqual(backup["settings"], {"NAPCurveSpeed": True})


if __name__ == "__main__":
  unittest.main()
