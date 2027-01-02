"""Settings that come back after going to an older version and returning.

At every start the software deletes all saved settings it doesn't know (Params::clearAll). An older version doesn't know the
newer ones, so one start with it and they were gone, the saved copy of the settings too. This keeps them in a file beside them
that no version deletes. It changes nothing unless a setting that was there is missing at the start.

What needs its safety warning accepted first is never put back: it stays off, or as installed, and the home screen says which.
The warning is about today's car and road, and going back a version often means that something was wrong with it.
"""
import json
import os

from opendbc.car.tesla.preap.nap_params import DEFAULTS, NAPParamKeys as K
from openpilot.common.swaglog import cloudlog
from openpilot.common.utils import atomic_write

SAVE_EVERY_S = 20.0
MAX_BYTES = 256 * 1024

# What the driver chooses in the settings and may simply have back
PUT_BACK = (
  K.FOLLOW_LEAD_ENABLED, K.FOLLOW_DISTANCE, K.FOLLOW_MAX_SPEED, "DrivingAccelProfile", "DrivingDecelProfile", "DrivingLaneOffsetCm",
  K.PULL_ANSWER, K.WHY_SLOWER, K.CURVE_SPEED, K.CURVE_SPEED_STRENGTH, K.CURVE_SPEED_OFFSET,
  K.SPEED_LIMIT_ASSIST, K.SPEED_LIMIT_OFFSET, K.SPEED_LIMIT_UNKNOWN, K.MAP_STOP_SIGNS,
  K.CONDITIONAL_EXPERIMENTAL, K.COND_EXP_CURVE, K.COND_EXP_LEAD, K.COND_EXP_STOP,
  K.STEER_CHECK, K.STEERING_STAYS_ON, K.STEERING_BRAKE_BEHAVIOR, K.STEERING_PAUSE_SPEED, K.SIGNAL_LANE_CHANGE_DELAY, K.SIGNAL_PAUSE_SPEED,
  K.AUTO_WIPERS, K.AUTO_BEAMS, K.DEVELOPER_HUD, K.CAN_SIGNALS, K.CAN_SIGNAL_LIST, K.STATUS_LINE, K.OWN_SPEED, K.STANDSTILL_TIMER, K.MARK_KEY,
  K.QUICK_CONTROLS, K.NEW_LOOK, K.SCREEN_COLORS, K.SCREEN_NIGHT_DIM, K.THEME, K.NEW_MENUS,
  K.RAINBOW_PATH, K.ROUTINE_ALERT_VOLUME, K.GREEN_LIGHT_ALERT, K.LEAD_DEPARTED_ALERT, K.DRIVING_MODEL, K.SETTINGS_BACKUP,
)
# Not put back, with the name the settings give it. The first ones have a warning; the car's tuning is set while driving.
ASK_AGAIN = {
  K.SIGNAL_LANE_CHANGE: "Lane changes on the signal alone",
  K.TURN_STEERING: "Steer turns",
  K.SIGNAL_PAUSE: "Pause steering while signalling",
  K.CORNER_STEERING: "Corner steering",
  K.STOP_AND_GO: "Stop and go",
  K.REGEN_ALARM: "When regen isn't enough",
  K.STALK_PUSH: "Full stalk push",
  K.CRUISE_TUNE: "TUNE",
}
# Neither: hardware, setup, tests, driver monitoring, and what goes with another setting
LEFT_ALONE = frozenset({
  K.STALK_PUSH_ACCEPTED, K.SHORT_GAP_ACCEPTED, K.REGEN_ALARM_ACCEPTED, K.TRAFFIC_BEFORE, K.CRUISE_TUNE_BEFORE, K.CLOSED_COURSE_JOYSTICK, K.FORCE_PRE_AP,
  K.ADAPTIVE_ACCEL, K.PEDAL_ENABLED, K.PEDAL_PROFILE, K.PEDAL_CAN_BUS, K.PEDAL_CALIB_DONE, K.PEDAL_CALIB_MIN, K.PEDAL_CALIB_MAX,
  K.PEDAL_CALIB_FACTOR, K.PEDAL_CALIB_ZERO, K.RADAR_ENABLED, K.RADAR_BEHIND_NOSECONE, K.RADAR_OFFSET, K.IBOOSTER_ENABLED, K.BRAKE_FACTOR,
  K.SPEED_TEST_REQUEST, K.SPEED_TEST_RESULT,
})
ALERT = "Offroad_SettingsPutBack"


def _path(params) -> str:
  folder = params.get_param_path().rstrip("/")
  return os.path.join(os.path.dirname(folder), f"kept_settings_{os.path.basename(folder)}.json")


def _load(params) -> dict:
  try:
    with open(_path(params), "rb") as f:
      kept = json.loads(f.read(MAX_BYTES))
    return kept if isinstance(kept, dict) else {}
  except (OSError, ValueError):
    return {}


def save(params, previous: dict | None = None) -> dict:
  """Write what is set now, if it changed. What only another version knows stays in the file. Returns what the file holds."""
  before = _load(params) if previous is None else previous
  now = dict(before)
  for key in (*PUT_BACK, *ASK_AGAIN):
    value = params.get(key)
    if value is None:
      now.pop(key, None)
    else:
      now[key] = value
  if now != before:
    with atomic_write(_path(params), "w", overwrite=True) as f:
      f.write(json.dumps(now, sort_keys=True))
  return now


def _is_changed(params, key: str, value) -> bool:
  return value != (DEFAULTS[key] if key in DEFAULTS else params.get_default_value(key))


def put_back(params) -> tuple[list[str], list[str]]:
  """At the start, before missing settings get their defaults. Returns what came back and what has to be chosen again,
  both without what was as installed anyway."""
  kept = _load(params)
  back, again = [], []
  for key in (*PUT_BACK, *ASK_AGAIN):
    if key not in kept or params.get(key) is not None:
      continue
    changed = _is_changed(params, key, kept[key])
    if key in ASK_AGAIN:
      if changed:
        again.append(key)
      continue
    try:
      params.put(key, kept[key], block=True)
    except TypeError:  # this version keeps it in another form
      again.append(key)
      continue
    if changed:
      back.append(key)
  return back, again


def alert_text(back: list[str], again: list[str]) -> str:
  parts = []
  if back:
    parts.append(f"{len(back)} of your settings came back." if len(back) > 1 else "One of your settings came back.")
  if again:
    parts.append("As installed again, choose anew: " + ", ".join(ASK_AGAIN.get(key, key) for key in again) + ".")
  return " ".join(parts)


class SettingsKeeper:
  """For the manager. Nothing here may stop it."""

  def __init__(self, params):
    self._params = params
    self._kept: dict | None = None
    self._next = 0.0

  def start(self) -> None:
    try:
      back, again = put_back(self._params)
      if back or again:
        cloudlog.warning(f"settings put back: {back}, to choose again: {again}")
        from openpilot.selfdrive.selfdrived.alertmanager import set_offroad_alert
        set_offroad_alert(ALERT, True, extra_text=alert_text(back, again))
    except Exception:
      cloudlog.exception("could not put settings back")

  def update(self, now: float) -> None:
    if now < self._next:
      return
    self._next = now + SAVE_EVERY_S
    self.save()

  def save(self) -> None:
    try:
      self._kept = save(self._params, self._kept)
    except Exception:
      cloudlog.exception("could not keep settings")
