"""What the driving screen may honestly say. Pure logic, no drawing.

Missing-data rules (research/continue-missing-data.md): speed, engagement
and the car ahead are never hidden and never frozen as live. A message
that never arrived, went stale, or is invalid turns into an explicit
unknown ("—", "UNKNOWN", "car ahead: unknown"), never into zero, absence,
or last drive's value. "No car ahead" is only implied by a fresh radar
message with no lead present; it is never faked from missing data.
"""
import math
from dataclasses import dataclass

# Freshness budgets, seconds. carState/carControl/selfdriveState run at
# 100 Hz, modelV2/radarState at 20 Hz; these allow many missed messages
# before declaring unknown, and are far inside the stock 5 s alert timeout.
CAR_STATE_MAX_AGE_S = 1.0
ENGAGEMENT_MAX_AGE_S = 1.0
RADAR_MAX_AGE_S = 0.5
MODEL_MAX_AGE_S = 0.5

# Facts of this car, shown correctly wherever the new look states them.
# Steering stays on when you brake: ON by default on purpose
# (NAPSteeringStaysOn, params_keys.h). Following gap steps are
# 2.0-4.0 s with 3.0 s the default (driving_prefs.PREAP_FOLLOW_SECONDS).
STEERING_STAYS_ON_DEFAULT = True
FOLLOW_GAP_MIN_S, FOLLOW_GAP_MAX_S, FOLLOW_GAP_DEFAULT_S = 2.0, 4.0, 3.0

SET_SPEED_NA = 255
KM_TO_MILE = 0.621371


def _fresh(age_s: float | None, valid: bool, budget: float) -> bool:
  return valid and age_s is not None and math.isfinite(age_s) and 0 <= age_s <= budget


@dataclass(frozen=True)
class SpeedDisplay:
  text: str        # "57" or "—"
  unit_line: str   # "mph" / "km/h" or "no speed signal"
  unknown: bool


def speed_display(*, age_s: float | None, valid: bool, v_ego: float, v_ego_cluster: float,
                  is_metric: bool) -> SpeedDisplay:
  unit = "km/h" if is_metric else "mph"
  v = v_ego_cluster if v_ego_cluster != 0.0 else v_ego
  # Age only: one bad car message must not blank the speed, and the speed
  # estimate is often a hair below zero standing still (present HUD clamps).
  if not _fresh(age_s, True, CAR_STATE_MAX_AGE_S) or not math.isfinite(v):
    return SpeedDisplay("—", "no speed signal", True)
  v = max(0.0, v)
  converted = v * (3.6 if is_metric else 2.236936)
  return SpeedDisplay(str(round(converted)), unit, False)


@dataclass(frozen=True)
class MaxDisplay:
  text: str        # "65", "–" (cruise not set) or "—" (unknown)
  sub_line: str    # "your limit" always on its own line, or "no car data"
  unknown: bool


def max_display(*, age_s: float | None, valid: bool, v_cruise_cluster: float, is_metric: bool) -> MaxDisplay:
  if not _fresh(age_s, True, CAR_STATE_MAX_AGE_S) or not math.isfinite(v_cruise_cluster):  # age only
    return MaxDisplay("—", "no car data", True)
  if not (0 < v_cruise_cluster < SET_SPEED_NA):
    return MaxDisplay("–", "your limit", False)  # cruise not set / unavailable
  value = v_cruise_cluster if is_metric else v_cruise_cluster * KM_TO_MILE
  return MaxDisplay(str(round(value)), "your limit", False)


@dataclass(frozen=True)
class PillDisplay:
  label: str       # "STEERING" / "FOLLOWING"
  state: str       # "ON" / "OFF" / "UNKNOWN" — words, never colour alone
  unknown: bool


def pill_display(label: str, *, age_s: float | None, valid: bool, active: bool | None) -> PillDisplay:
  if active is None or not _fresh(age_s, valid, ENGAGEMENT_MAX_AGE_S):
    return PillDisplay(label, "UNKNOWN", True)
  return PillDisplay(label, "ON" if active else "OFF", False)


@dataclass(frozen=True)
class LimitDisplay:
  title: str       # "LIMIT" or "HELD"
  body: str        # number, or why not known ("not known" / "no map" / "no GPS")
  state_line: str  # "follow limit: ON +3" / "follow limit: OFF"
  kind: str        # known / held / not-known / no-map / no-gps


def limit_display(*, limit_ms: float, why: tuple[str, str], held: bool, assist_on: bool,
                  number_text: str, offset_text: str) -> LimitDisplay:
  state_line = f"follow limit: {'ON' if assist_on else 'OFF'}" + (f" {offset_text}" if assist_on and offset_text else "")
  if limit_ms > 0 and math.isfinite(limit_ms):
    return LimitDisplay("HELD" if held else "LIMIT", number_text, state_line, "held" if held else "known")
  why_text = " ".join(why).strip() or "not known"
  kind = {"no map": "no-map", "no GPS": "no-gps"}.get(why_text, "not-known")
  return LimitDisplay("LIMIT", why_text, state_line, kind)


@dataclass(frozen=True)
class LeadDisplay:
  show_chip: bool
  text: str        # "Car ahead 3.0 s · 57 mph" / "Car ahead: unknown"
  unknown: bool


def lead_display(*, age_s: float | None, valid: bool, present: bool, d_rel_m: float,
                 v_lead_ms: float, v_ego_ms: float, is_metric: bool, banner_showing: bool) -> LeadDisplay:
  if banner_showing:
    return LeadDisplay(False, "", False)  # nothing competes with the banner
  if not _fresh(age_s, True, RADAR_MAX_AGE_S):  # age only, like the path
    return LeadDisplay(True, "Car ahead: unknown", True)
  if not present:
    return LeadDisplay(False, "", False)  # fresh radar, no lead: no chip, nothing faked
  if not (math.isfinite(d_rel_m) and math.isfinite(v_lead_ms) and d_rel_m >= 0):
    return LeadDisplay(True, "Car ahead: unknown", True)
  lead_speed = round(v_lead_ms * (3.6 if is_metric else 2.236936))
  unit = "km/h" if is_metric else "mph"
  if v_ego_ms > 1.0 and math.isfinite(v_ego_ms):
    gap = d_rel_m / v_ego_ms
    return LeadDisplay(True, f"Car ahead {gap:.1f} s · {lead_speed} {unit}", False)
  return LeadDisplay(True, f"Car ahead {round(d_rel_m)} m · {lead_speed} {unit}", False)


def path_known(*, model_age_s: float | None, model_valid: bool, radar_age_s: float | None, radar_valid: bool) -> bool:
  """Draw the path while modelV2 is fresh, by age only: modelV2 is marked
  invalid for every dropped camera frame, so validity would flicker the
  path, and a dead radar must never hide a live path (Claude, 2026-12-24).
  The lead chip separately goes unknown when radarState ages out."""
  return _fresh(model_age_s, True, MODEL_MAX_AGE_S)
