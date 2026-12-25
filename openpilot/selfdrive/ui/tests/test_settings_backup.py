"""Settings backup/restore (experimental): allowlist, safety exclusions,
validation before any write, and all-off equivalence (no backup saved and
nothing restored changes nothing)."""
import datetime
import pathlib
import re
import unittest

from openpilot.common.options import behind_a_warning
from openpilot.selfdrive.ui.lib.settings_backup import (
  BACKUP_PARAM, NEVER_BACKUP, allowed_keys, apply_backup, option_keys,
  backup_summary, backup_to_text, make_backup, parse_backup,
)

# Keys the real parameter store declares. FakeParams refuses anything else,
# like the real store does (UnknownKeyName), so a bogus key in the backup
# list fails here instead of crashing a screen on the device.
_PARAMS_KEYS_H = pathlib.Path(__file__).resolve().parents[3] / "common" / "params_keys.h"
DECLARED_KEYS = frozenset(re.findall(r'\{"([A-Za-z0-9_]+)",', _PARAMS_KEYS_H.read_text()))

KEYS = ["NAPNewMenus", "NAPFollowDistance", "DrivingAccelProfile", "DrivingLaneOffsetCm",
        "AlphaLongitudinalEnabled", "TeslaStockAebEnabled", "AP1SomethingWarned",
        BACKUP_PARAM]
WHEN = datetime.datetime(2026, 12, 24, 16, 30, tzinfo=datetime.UTC)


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
                     ["NAPNewMenus", "NAPFollowDistance", "DrivingAccelProfile", "DrivingLaneOffsetCm"])
    for key in NEVER_BACKUP:
      self.assertNotIn(key, allowed_keys(KEYS + [key]))

  def test_round_trip_restores_only_allowlisted(self):
    source = FakeParams({"NAPNewMenus": True, "NAPFollowDistance": 2,
                         "AlphaLongitudinalEnabled": False, "AP1SomethingWarned": True})
    backup = make_backup(source, KEYS, now=WHEN, version="test")
    self.assertEqual(backup["settings"], {"NAPNewMenus": True, "NAPFollowDistance": 2})
    parsed, errors = parse_backup(backup_to_text(backup))
    self.assertEqual(errors, [])
    target = FakeParams({"NAPNewMenus": False, "AlphaLongitudinalEnabled": True})
    result = apply_backup(target, parsed, KEYS)
    self.assertEqual(result["applied"], ["NAPFollowDistance", "NAPNewMenus"])
    self.assertEqual(result["ignored"], [])
    self.assertTrue(target.values["NAPNewMenus"])
    self.assertTrue(target.values["AlphaLongitudinalEnabled"])  # untouched

  def test_unstored_settings_stay_out_so_defaults_are_not_frozen(self):
    backup = make_backup(FakeParams({"DrivingAccelProfile": 1}), KEYS, now=WHEN)
    self.assertEqual(backup["settings"], {"DrivingAccelProfile": 1})

  def test_hand_edited_backup_cannot_smuggle_safety_state(self):
    backup = {"format": "teslaopen-settings-backup", "version": 1, "saved_at": "x",
              "settings": {"AlphaLongitudinalEnabled": False,
                           "TeslaStockAebEnabled": True,
                           "NAPNewMenus": True, "SomethingElse": 1}}
    target = FakeParams({"AlphaLongitudinalEnabled": True})
    result = apply_backup(target, backup, KEYS)
    self.assertEqual(result["applied"], ["NAPNewMenus"])
    self.assertEqual(sorted(result["ignored"]), ["AlphaLongitudinalEnabled", "SomethingElse", "TeslaStockAebEnabled"])
    self.assertTrue(target.values["AlphaLongitudinalEnabled"])

  def test_damaged_backup_changes_nothing(self):
    for text in ("", "not json", "[]", '{"format": "other", "version": 1, "settings": {}}',
                 '{"format": "teslaopen-settings-backup", "version": 99, "settings": {}}',
                 '{"format": "teslaopen-settings-backup", "version": 1, "settings": {"DrivingAccelProfile": {"x": 1}}}'):
      backup, errors = parse_backup(text)
      self.assertIsNone(backup, text)
      self.assertTrue(errors, text)

  def test_non_scalar_values_skipped_on_save(self):
    backup = make_backup(FakeParams({"DrivingAccelProfile": {"nested": 1}, "NAPNewMenus": False}), KEYS, now=WHEN)
    self.assertEqual(backup["settings"], {"NAPNewMenus": False})
    self.assertEqual(backup["skipped"], ["DrivingAccelProfile"])

  def test_summary_plain_words(self):
    self.assertEqual(backup_summary(None), "No copy saved yet.")
    backup = make_backup(FakeParams({"DrivingAccelProfile": 1}), KEYS, now=WHEN)
    self.assertEqual(backup_summary(backup), "Copy saved 2026-12-24 16:30 UTC, 1 setting.")

  def test_warned_features_never_restored(self):
    # Off until their warning is accepted in person; a restore is not that.
    self.assertEqual(allowed_keys(["AP1SignalLaneChange", "AP1Whatever"]), [])
    self.assertFalse([k for k in option_keys() if behind_a_warning(k)])

  def test_every_option_is_one_the_real_store_has(self):
    self.assertLessEqual(set(option_keys()), DECLARED_KEYS)
    self.assertIn("DrivingLaneOffsetCm", option_keys())


if __name__ == "__main__":
  unittest.main()
