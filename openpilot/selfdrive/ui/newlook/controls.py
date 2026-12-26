"""Quick-control logic for direction B. Pure, host-testable, no drawing.

Every control writes the present setting through its present rules; nothing
here invents a setting, a name or a default:

- Driver monitoring: monitoring.toggle.toggle_from_icon, exactly as
  ui/onroad/driver_state.py calls it (first-time warning, blocked during a
  critical alert, default on). The renderer owns that call; this module
  only decides how the state is shown (OFF stands out in words and colour).
- Lane position: DrivingLaneOffsetCm, 10 cm steps, +-60 cm
  (controls/lib/driving_prefs.py, same as ui/onroad/lane_position.py).
- Following distance: NAPFollowGap 1-7, shown in seconds via
  driving_prefs.preap_follow_seconds (2.0-4.0 s, 3.0 default).
- Acceleration Gentle/Standard/Quick sets the three speeding-up values of
  TUNE at once through ui/lib/live_tune.py; slowing values stay as they
  are. Anything else reads "Own" (Claude, agent-log 2026-12-24 4:51 PM).
- Limit offset: NAPSpeedLimitOffset, mph, -10..15 (params_keys.h).
- Warned options (lane change on signal, steering stays on) may be
  accepted while driving for testing, through the shared
  ui/widgets/warning_dialog.py WarningDialog only, which uses
  ui/lib/warning_gate.py may_accept()/WarningGate: speed visible, closes
  as declined on a driving alert or after 15 s untouched (owner via
  Claude, 2026-12-24 4:57 PM; landed preapone 58482e42f).
"""
import math

# --- acceleration presets over TUNE speeding-up values ---
ACCEL_PRESETS = {
  "Gentle": {"up_strength": 0.8, "jerk_up": 0.20, "up_soon": 0.7},
  "Standard": {"up_strength": 1.0, "jerk_up": 0.30, "up_soon": 1.0},
  "Quick": {"up_strength": 1.2, "jerk_up": 0.42, "up_soon": 1.4},
}
ACCEL_NAMES = tuple(ACCEL_PRESETS)
SLOWING_KEYS = ("gain_down", "jerk_down")


def accel_preset_name(up_strength: float, jerk_up: float, up_soon: float) -> str:
  """Which preset the present speeding-up values are, or "Own"."""
  for name, values in ACCEL_PRESETS.items():
    if (math.isclose(up_strength, values["up_strength"], abs_tol=1e-6) and
        math.isclose(jerk_up, values["jerk_up"], abs_tol=1e-6) and
        math.isclose(up_soon, values["up_soon"], abs_tol=1e-6)):
      return name
  return "Own"


def accel_preset_saved(saved: dict, name: str) -> dict:
  """The saved TUNE dict after choosing a preset: speeding-up values set,
  slowing values (and anything else saved) untouched."""
  return {**saved, **ACCEL_PRESETS[name]}


def apply_accel_preset(live_tune, name: str) -> None:
  """Write a preset through ui/lib/live_tune.py's LiveTune, so the
  before-this-drive snapshot and the limits/clamping stay its rules."""
  live_tune._write(accel_preset_saved(live_tune.saved, name))


# --- steppers: one tap, one step, present limits ---
def step_gap(step: int, direction: int) -> int:
  """NAPFollowGap 1-7."""
  return max(1, min(7, int(step) + (1 if direction > 0 else -1)))


def step_lane_cm(offset_cm: int, direction: int) -> int:
  """DrivingLaneOffsetCm: 10 cm steps inside +-60 cm."""
  return max(-60, min(60, int(offset_cm) + (10 if direction > 0 else -10)))


def step_limit_offset(offset_mph: int, direction: int) -> int:
  """NAPSpeedLimitOffset: 1 mph steps inside -10..15."""
  return max(-10, min(15, int(offset_mph) + (1 if direction > 0 else -1)))


# Screen dimming (Robot's NAPScreenDimCap, not on preapone c5c5839 yet):
# 0 Stock, 1 Dimmer, 2 Dimmest. Guarded at the call site; when the key
# lands this works with no change, until then the control says "not yet".
DIM_NAMES = ("Stock", "Dimmer", "Dimmest")
DIM_PARAM = "NAPScreenDimCap"
SAVE_LAST_MINUTE_PARAM = None  # no setting/mechanism on preapone yet


# --- driver monitoring display: OFF stands out in words and colour ---
def dm_display(enabled: bool) -> dict:
  if enabled:
    return {"word": "ON", "prominent_off": False, "ink": "green", "edge": "green"}
  return {"word": "OFF", "prominent_off": True, "ink": "red", "edge": "red"}


# Warned options reachable from the quick controls. Words are the present
# settings words (ui/layouts/settings/nap_content.py), shortened only by
# using the warning + why pair the settings page already shows.
WARNINGS = {
  "lane_change_on_signal": {
    "param": "NAPSignalLaneChange",
    "title": "You will crash if you do not ensure a clear lane.",
    "why": "Nothing checks your blind spot.",
    "accept": "I accept", "decline": "Keep it off",
  },
  "steering_stays_on": {
    "param": "NAPSteeringStaysOn",
    "title": "The brake will not turn steering off.",
    "why": "Speed control drops, steering stays. Push the stalk away or steer firmly to turn it off.",
    "accept": "I accept", "decline": "Keep it off",
  },
}
