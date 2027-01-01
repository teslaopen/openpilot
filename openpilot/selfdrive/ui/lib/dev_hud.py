"""Developer heads-up display (HUD) text, shared by both screens.

Pure functions only: the renderers gather numbers from the live messages
and this module turns them into plain words. Nothing here controls the
car. The HUD is off by default (NAPDeveloperHud) and hides under any
full-screen alert, so it never covers a warning.
"""
from openpilot.common.options import OptionKeys as K, clamp_int
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, follow_seconds
from openpilot.selfdrive.ui.lib.speed_limit import is_held, road_limit

# Why speed control / steering is not doing what the driver expects, in
# plain words. Keyed by OnroadEvent name; selfdrived remains the
# authority, this only translates. Unknown events fall back to the alert
# text selfdrived already chose.
BLOCKER_PLAIN = {
  "pcmDisable": "Cruise is off - no speed control",
  "cruiseDisabled": "Cruise is off - no speed control",
  "seatbeltNotLatched": "Seatbelt not latched",
  "doorOpen": "Door open",
  "belowEngageSpeed": "Too slow to engage",
  "belowSteerSpeed": "Too slow to steer",
  "laneOffsetUnavailable": "Lane position off, driving in the middle",
  "vehicleSensorsInvalid": "The truck is still finding its steering angle",
  "preapNotSteering": "The wheel doesn't go where it was sent",
  "calibrationIncomplete": "Camera calibration not finished",
  "steerSaturated": "Steering at its limit",
  "steerTimeLimit": "Steering time limit - take over",
  "overheat": "Device too hot",
  "lowMemory": "Device low on memory",
  "commIssue": "Lost contact with the car",
  "controlsMismatch": "Controls disagree - disengaged",
  "pedalPressed": "Pedal pressed",
  "steerDisengage": "You steered firmly - steering off",
  "gasPressedOverride": "You are on the accelerator",
  "steerOverride": "You are steering",
  "fcw": "Forward collision warning",
  "aeb": "Automatic emergency braking",
}


def blocker_plain(event_names, alert_text=""):
  """First known blocker in plain words, else the alert text, else ''."""
  for name in event_names or ():
    plain = BLOCKER_PLAIN.get(str(name))
    if plain:
      return plain
  return (alert_text or "").strip()


def engagement_plain(enabled, lat_active, speed_by):
  """speed_by: "openpilot", "Ford" or "" """
  if not enabled:
    return "Off" if not speed_by else "Off, Ford cruise on"
  if not lat_active:
    return f"Speed by {speed_by}, not steering" if speed_by else "On, waiting"
  return f"Steering, speed by {speed_by}" if speed_by else "Steering only"


def desired_gap_m(v_ego_ms, set_gap_s, v_lead_ms):
  """Approximate desired following distance in metres.

  As the planner does it (long_mpc.py): time gap + standstill distance, and
  room to brake where the car ahead is slower. Labelled approximate on
  screen: the planner doesn't publish it.
  """
  v, lead = max(0.0, float(v_ego_ms)), max(0.0, float(v_lead_ms))
  return max(0.0, v * v - lead * lead) / (2.0 * 2.5) + max(0.0, float(set_gap_s)) * v + 6.0


def hud_lines(*, enabled, lat_active, speed_by, v_ego_ms, lead_present,
              lead_d_rel_m=0.0, lead_v_ms=0.0, lead_radar=False,
              set_gap_s=0.0, event_names=(), alert_text="", is_metric=False,
              speed_limit_ms=0.0, speed_limit_offset_mph=0, driver_max_ms=0.0, speed_limit_held=False, sets_speed=False):
  """Three short lines: state, lead/gap, blocker. Units follow the car."""
  lines = [engagement_plain(enabled, lat_active, speed_by)]

  def speed(v_ms):
    return f"{v_ms * 3.6:.0f} km/h" if is_metric else f"{v_ms * 2.23694:.0f} mph"

  if lead_present:
    dist = f"{lead_d_rel_m:.0f} m" if is_metric else f"{lead_d_rel_m * 3.28084:.0f} ft"
    gap = lead_d_rel_m / v_ego_ms if v_ego_ms > 1.0 else 0.0
    src = "radar" if lead_radar else "camera"
    lines.append(f"Car ahead {dist} at {speed(lead_v_ms)} ({src})")
    if set_gap_s > 0:
      want = desired_gap_m(v_ego_ms, set_gap_s, lead_v_ms)
      want_txt = f"{want:.0f} m" if is_metric else f"{want * 3.28084:.0f} ft"
      lines.append(f"Gap {gap:.1f} s, set {set_gap_s:.2f} s, want ~{want_txt}")
    else:
      lines.append(f"Gap {gap:.1f} s")
  else:
    lines.append("No car ahead")
    if set_gap_s > 0:
      lines.append(f"Set gap {set_gap_s:.2f} s")

  if speed_limit_ms > 0:
    text = f"Speed limit {speed(speed_limit_ms)} ({'held' if speed_limit_held else 'map'})"
    if sets_speed:
      cap = speed_limit_ms + speed_limit_offset_mph * 0.44704
      text += f" {speed_limit_offset_mph:+d}, cap {speed(min(cap, driver_max_ms) if driver_max_ms > 0 else cap)}"
    lines.append(text)

  blocker = blocker_plain(event_names, alert_text)
  if blocker:
    lines.append(blocker)
  return lines


def collect_hud_lines(sm, params, openpilot_speed, is_metric=False):
  """Gather live values from ui_state's SubMaster. Renderer-side helper."""
  ss, cc, cs, lead = sm["selfdriveState"], sm["carControl"], sm["carState"], sm["radarState"].leadOne
  if openpilot_speed:
    speed_by = "openpilot" if cc.longActive else ""
  else:
    speed_by = "Ford" if cs.cruiseState.enabled else ""
  # the gap that was chosen counts only while openpilot controls the speed
  set_gap_s = follow_seconds(params.get(PARAM_FOLLOW_DISTANCE, return_default=True)) if openpilot_speed else 0.0
  limit = {}
  if params.get_bool(K.SPEED_LIMIT_ASSIST):
    speed_limit_ms, _ = road_limit(sm)
    limit = {
      "speed_limit_ms": speed_limit_ms, "speed_limit_held": speed_limit_ms > 0 and is_held(sm), "sets_speed": openpilot_speed,
      "speed_limit_offset_mph": clamp_int(params.get(K.SPEED_LIMIT_OFFSET, return_default=True), -10, 15, 0),
      "driver_max_ms": cs.vCruise / 3.6 if 0 < cs.vCruise < 250 else 0.0,
    }
  return hud_lines(
    enabled=ss.enabled, lat_active=cc.latActive, speed_by=speed_by, v_ego_ms=cs.vEgo,
    lead_present=lead.present, lead_d_rel_m=lead.dRel, lead_v_ms=lead.vLeadK or lead.vLead, lead_radar=lead.radar, set_gap_s=set_gap_s,
    event_names=[str(e.name) for e in sm["onroadEvents"]], alert_text=ss.alertText1, is_metric=is_metric, **limit)
