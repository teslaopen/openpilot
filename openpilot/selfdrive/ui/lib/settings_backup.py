"""Settings backup/restore.

One manual copy of the driver's option settings, stored in a single
parameter as JSON (JavaScript Object Notation, a plain text format), so a
reset to defaults, a branch switch or a bad experiment can be undone with one
tap while parked.

Safety rules, enforced here and not left to the screens:
- Only an explicit allowlist of option keys is saved or restored. The
  caller passes the list; anything else in a backup file is ignored.
- What counts only after a safety warning, who controls the speed and
  Tesla's emergency braking are never saved or restored, even if a caller or
  a damaged backup asks. The driver re-accepts warnings in person.
- Restore validates the whole backup before writing anything. A backup
  that fails validation changes nothing.
- Values must be plain scalars (true/false, number, short text). Anything
  else is skipped and reported, never guessed at.

With no backup saved and nothing restored, this module changes nothing:
no process reads it while driving.
"""
import datetime
import json
import os

from openpilot.common.hardware.hw import Paths
from openpilot.common.options import DEFAULTS, DRIVING_FEEL, OptionKeys, behind_a_warning
from openpilot.common.swaglog import cloudlog
from openpilot.common.utils import atomic_write

BACKUP_PARAM = OptionKeys.SETTINGS_BACKUP
BACKUP_FORMAT = "teslaopen-settings-backup"
BACKUP_VERSION = 1
MAX_BACKUP_BYTES = 65536
MAX_TEXT_VALUE = 256

# Never saved, never restored, whoever asks. An option behind a warning too: putting a copy back is not accepting a warning
NEVER_BACKUP = frozenset({BACKUP_PARAM, "AlphaLongitudinalEnabled", "TeslaStockAebEnabled", "AlwaysOnDM"})


def option_keys() -> list:
  """What both screens save and put back."""
  return allowed_keys([*DEFAULTS, *DRIVING_FEEL])


def allowed_keys(keys) -> list:
  """The caller's option keys minus everything that must never move."""
  return [k for k in dict.fromkeys(keys) if k not in NEVER_BACKUP and not behind_a_warning(k)]


def _is_scalar(value) -> bool:
  if isinstance(value, bool):
    return True
  if isinstance(value, (int, float)):
    return value == value and abs(value) != float("inf")  # no NaN/infinity
  if isinstance(value, str):
    return len(value) <= MAX_TEXT_VALUE
  return False


def make_backup(params, keys, now=None, version="") -> dict:
  """Read allowlisted settings from params into a backup dict.

  params needs get(key) returning a Python value or None. Settings that
  were never stored are left out, so restoring them keeps the default of
  whatever branch restores them instead of freezing today's default.
  """
  settings = {}
  skipped = []
  for key in allowed_keys(keys):
    value = params.get(key)
    if value is None:
      continue
    if _is_scalar(value):
      settings[key] = value
    else:
      skipped.append(key)
  when = now or datetime.datetime.now(datetime.UTC)
  return {
    "format": BACKUP_FORMAT,
    "version": BACKUP_VERSION,
    "saved_at": when.isoformat(timespec="seconds"),
    "software": str(version)[:64],
    "settings": settings,
    "skipped": skipped,
  }


def backup_to_text(backup: dict) -> str:
  return json.dumps(backup, sort_keys=True, separators=(",", ":"))


def parse_backup(text):
  """Return (backup, errors). backup is None if anything is wrong."""
  errors = []
  if not text:
    return None, ["no backup saved yet"]
  if isinstance(text, bytes):
    try:
      text = text.decode("utf-8")
    except UnicodeDecodeError:
      return None, ["backup is not readable text"]
  if len(text.encode("utf-8")) > MAX_BACKUP_BYTES:
    return None, ["backup is too large"]
  try:
    data = json.loads(text)
  except (ValueError, TypeError):
    return None, ["backup is damaged (not valid JSON)"]
  if not isinstance(data, dict):
    return None, ["backup is damaged (not a settings copy)"]
  if data.get("format") != BACKUP_FORMAT:
    errors.append("backup is not a settings copy from this software")
  if data.get("version") != BACKUP_VERSION:
    errors.append(f"backup version {data.get('version')!r} is not understood by this software")
  settings = data.get("settings")
  if not isinstance(settings, dict):
    errors.append("backup has no settings in it")
    settings = {}
  for key, value in settings.items():
    if not isinstance(key, str) or not _is_scalar(value):
      errors.append(f"setting {key!r} has a value that cannot be restored safely")
  if errors:
    return None, errors
  return data, []


def apply_backup(params, backup: dict, keys) -> dict:
  """Write allowlisted settings from a validated backup.

  Returns {"applied": [...], "ignored": [...]}. Keys in the backup that
  are not on the allowlist (including every NEVER_BACKUP key) are ignored,
  so an old or hand-edited backup cannot smuggle safety state back in.
  """
  allowed = set(allowed_keys(keys))
  applied, ignored = [], []
  for key in sorted(backup.get("settings", {})):
    value = backup["settings"][key]
    if key not in allowed or not _is_scalar(value):
      ignored.append(key)
      continue
    if isinstance(value, bool):
      params.put_bool(key, value)
    else:
      params.put(key, value)
    applied.append(key)
  return {"applied": applied, "ignored": ignored}


def backup_summary(backup) -> str:
  """One plain line for the screen: when, how many settings."""
  if not backup:
    return "No copy saved yet."
  count = len(backup.get("settings", {}))
  when = str(backup.get("saved_at", ""))[:16].replace("T", " ")
  return f"Copy saved {when} UTC, {count} setting{'s' if count != 1 else ''}."


# ---- To take along: a file and a code for a phone ----

COPY_FILE = "my_settings_ap1.json"


def copy_path() -> str:
  """/data/media/0/my_settings_ap1.json, next to the drives. A factory reset deletes it too: copy it to a computer to keep it."""
  return os.path.join(os.path.dirname(Paths.log_root().rstrip("/")), COPY_FILE)


def store_copy(params, backup: dict) -> bool:
  """In the settings and as a file. True if the file was written too."""
  text = backup_to_text(backup)
  params.put(BACKUP_PARAM, text, block=True)
  try:
    os.makedirs(os.path.dirname(copy_path()), exist_ok=True)
    with atomic_write(copy_path(), "w", overwrite=True) as f:
      f.write(text)
    return True
  except OSError:
    cloudlog.exception("could not write the settings file")
    return False


def saved_copy(params) -> tuple[dict | None, list, bool]:
  """(copy, what is wrong with it, does it come from the file). Saving writes both, so a file that differs was put there by
  somebody, from another comma or from before a reset: that one is meant."""
  own = params.get(BACKUP_PARAM)
  try:
    with open(copy_path(), "rb") as f:
      text = f.read(MAX_BACKUP_BYTES + 1).decode("utf-8").strip()
  except (OSError, UnicodeDecodeError):
    text = ""
  if text and text != own:
    backup, errors = parse_backup(text)
    if backup is not None or not own:
      return backup, errors, True
  return *parse_backup(own), False


def share_text(params, keys, defaults) -> str:
  """What differs from a new installation, as short as it goes: for a code on the screen. defaults: key -> value as installed.
  It has the form of the file, so the text can be put back as that file."""
  backup = make_backup(params, keys)
  changed = {k: v for k, v in backup["settings"].items() if v != defaults(k)}
  return json.dumps({"format": BACKUP_FORMAT, "version": BACKUP_VERSION, "saved_at": backup["saved_at"][:16], "settings": changed},
                    separators=(",", ":"))
