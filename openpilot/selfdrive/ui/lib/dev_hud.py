"""Developer heads-up display (HUD) text, shared by both screens.

Pure functions only: the renderers gather numbers from the live messages
and this module turns them into plain words. Nothing here controls the
car. The HUD is off by default (NAPDeveloperHud) and hides under any
full-screen alert, so it never covers a warning.
"""

# Why speed control / steering is not doing what the driver expects, in
# plain words. Keyed by OnroadEvent name; selfdrived remains the
# authority, this only translates. Unknown events fall back to the alert
# text selfdrived already chose.
BLOCKER_PLAIN = {
  "pcmDisable": "Cruise is off - no speed control",
  "cruiseDisabled": "Cruise is off - no speed control",
  "preapCruiseRefused": "Car refused cruise",
  "preapNotAnswering": "Car ignores speed taps",
  "preapNoSpeed": "No speed signal from the car",
  "preapCruiseWaiting": "Cruise waits for the stop to clear",
  "preapRegenOnly": "Cruise off, slowing with regen only - you brake to stop",
  "preapSteeringStaysOn": "Steering stays on, speed control off",
  "seatbeltNotLatched": "Seatbelt not latched",
  "doorOpen": "Door open",
  "belowEngageSpeed": "Too slow to engage",
  "belowSteerSpeed": "Too slow to steer",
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
  "preapBrakeNow": "Brake now - following cannot slow enough",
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


def engagement_plain(enabled, lat_active, long_active):
  if not enabled:
    return "Off"
  if lat_active and long_active:
    return "Steering + speed"
  if lat_active:
    return "Steering only"
  if long_active:
    return "Speed only"
  return "On, waiting"


def desired_gap_m(v_ego_ms, set_gap_s):
  """Approximate desired following distance in metres.

  Mirrors the planner's safe-distance shape (comfortable braking term +
  time gap + standstill distance). Labelled approximate on screen: the
  planner floats the exact gap internally and does not publish it.
  """
  v = max(0.0, float(v_ego_ms))
  return v * v / (2.0 * 3.0) + max(0.0, float(set_gap_s)) * v + 6.0


def hud_lines(*, enabled, lat_active, long_active, v_ego_ms, lead_present,
              lead_d_rel_m=0.0, lead_v_ms=0.0, lead_radar=False,
              set_gap_s=0.0, event_names=(), alert_text="", is_metric=False,
              speed_limit_ms=0.0, speed_limit_offset_mph=0, driver_max_ms=0.0, speed_limit_held=False, speed_limit_from='map', slowing_to_ms=None):
  """Three short lines: state, lead/gap, blocker. Units follow the car."""
  lines = [engagement_plain(enabled, lat_active, long_active)]

  def speed(v_ms):
    return f"{v_ms * 3.6:.0f} km/h" if is_metric else f"{v_ms * 2.23694:.0f} mph"

  if lead_present:
    dist = f"{lead_d_rel_m:.0f} m" if is_metric else f"{lead_d_rel_m * 3.28084:.0f} ft"
    gap = lead_d_rel_m / v_ego_ms if v_ego_ms > 1.0 else 0.0
    src = "radar" if lead_radar else "camera"
    lines.append(f"Lead {dist} at {speed(lead_v_ms)} ({src})")
    if set_gap_s > 0:
      want = desired_gap_m(v_ego_ms, set_gap_s)
      want_txt = f"{want:.0f} m" if is_metric else f"{want * 3.28084:.0f} ft"
      lines.append(f"Gap {gap:.1f} s, set {set_gap_s:.1f} s, want ~{want_txt}")
    else:
      lines.append(f"Gap {gap:.1f} s")
  else:
    lines.append("No lead car")
    if set_gap_s > 0:
      lines.append(f"Set gap {set_gap_s:.1f} s")

  if speed_limit_ms and speed_limit_ms > 0:
    cap = (speed_limit_ms if slowing_to_ms is None else slowing_to_ms) + speed_limit_offset_mph * 0.44704
    if driver_max_ms and driver_max_ms > 0:
      cap = min(cap, driver_max_ms)
    lines.append(f"Speed limit {speed(speed_limit_ms)} {speed_limit_offset_mph:+d}, cap {speed(cap)} ({'held' if speed_limit_held else speed_limit_from}{'' if slowing_to_ms is None else ', slowing'})")

  blocker = blocker_plain(event_names, alert_text)
  if blocker:
    lines.append(blocker)
  return lines


def collect_hud_lines(sm, params, is_metric=False):
  """Gather live values from ui_state's SubMaster. Renderer-side helper."""
  from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, preap_follow_seconds
  from openpilot.selfdrive.ui.lib.speed_limit import is_corrected, is_held, road_limit, slowing_for

  ss = sm["selfdriveState"]
  cc = sm["carControl"]
  cs = sm["carState"]
  lead = sm["radarState"].leadOne
  try:
    set_gap_s = preap_follow_seconds(params.get(PARAM_FOLLOW_DISTANCE, return_default=True))
  except Exception:
    set_gap_s = 0.0
  event_names = []
  try:
    for e in sm["onroadEvents"]:
      name = e.name
      event_names.append(getattr(name, "name", None) or str(name))
  except Exception:
    pass
  speed_limit_ms, speed_limit_offset, driver_max_ms, slowing_to_ms = 0.0, 0, 0.0, None
  try:
    if params.get_bool("NAPSpeedLimitAssist"):
      speed_limit_ms, _ = road_limit(sm)
      slowing_to_ms = float(sm['speedLimitMap'].speedLimit) if slowing_for(sm) is not None else None
      speed_limit_offset = int(params.get("NAPSpeedLimitOffset", return_default=True) or 0)
      driver_max_ms = float(cs.vCruise) / 3.6 if cs.vCruise and cs.vCruise < 250 else 0.0
  except Exception:
    speed_limit_ms = 0.0
  return hud_lines(
    enabled=bool(ss.enabled), lat_active=bool(cc.latActive), long_active=bool(cc.longActive),
    v_ego_ms=float(cs.vEgo), lead_present=bool(lead.present),
    lead_d_rel_m=float(lead.dRel), lead_v_ms=float(lead.vLeadK or lead.vLead),
    lead_radar=bool(lead.radar), set_gap_s=set_gap_s,
    event_names=event_names, alert_text=ss.alertText1, is_metric=is_metric,
    speed_limit_ms=speed_limit_ms, speed_limit_offset_mph=speed_limit_offset,
    driver_max_ms=driver_max_ms, speed_limit_held=speed_limit_ms > 0 and is_held(sm),
    speed_limit_from='yours' if is_corrected(sm) else 'map', slowing_to_ms=slowing_to_ms)
