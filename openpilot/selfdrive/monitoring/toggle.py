"""Driver monitoring switch and face-icon tap-to-toggle.

Default on. Turning it off the first time takes the safety warning, in
Settings or on the driving screen; that acknowledgement is stored. Where
warnings are set to parked only (ui/lib/warning_gate.py), the icon sends
the driver to Settings instead. After that,
tapping the driver face icon on the driving screen turns monitoring
off or on in one tap, with no menu to read while driving. Turning it
back on is always one tap, even during an alert and even if the
acknowledgement was reset. Settings and the icon write the same
stored setting, and the monitoring process re-reads it live, so no
reboot is needed and the two can never disagree for long: both screens
refresh from the stored value.

This module is the shared state machine for both screens (comma 3X
large screen and comma 4 small screen) and is car-agnostic, so it
ports to the Autopilot branch as-is; only the icon renderers differ.
"""

PARAM_DRIVER_MONITORING_ENABLED = "DriverMonitoringEnabled"
PARAM_DRIVER_MONITORING_OFF_ACKNOWLEDGED = "DriverMonitoringOffAcknowledged"

# Icon tap outcomes.
ICON_TURNED_ON = "turned_on"
ICON_TURNED_OFF = "turned_off"
ICON_NEEDS_ACKNOWLEDGEMENT = "needs_acknowledgement"
ICON_BLOCKED_CRITICAL_ALERT = "blocked_critical_alert"

TOAST_OFF = "Driver monitoring OFF - tap the face icon to turn it on"
TOAST_ON = "Driver monitoring ON"
TOAST_CRITICAL = "Alert first - driver monitoring stays on"
FIRST_TIME_TITLE = "Driver monitoring stays on"
FIRST_TIME_TEXT = (
  "First time turning it off takes the safety warning in Settings. "
  "Do that while parked: Settings, then Driver Monitoring.\n\n"
  "After you accept it once, tapping this face icon turns driver "
  "monitoring off and on in one tap. Turning it on is always one tap."
)
FIRST_TIME_LINES = (
  "driver monitoring\nstays on",
  "first time off needs\nthe safety warning",
  "settings, while parked:\ndriver monitoring",
  "after that, tap the\nface icon to toggle",
  "turning on is\nalways one tap",
)
RESET_ACK_TITLE = "Ask again before turning driver monitoring off"
RESET_ACK_DESCRIPTION = (
  "Forget the safety-warning acknowledgement. The next time you turn "
  "driver monitoring off, in Settings or by tapping the face icon, "
  "the warning must be accepted first. Turning it on "
  "stays one tap either way."
)

WARNING_TITLE = "Turn driver monitoring off?"

# The same warning while the car is on: two short lines, big.
WARNING_MOVING = "Monitoring off: no warning if you look away."
WARNING_MOVING_WHY = "Testing only. You must watch the road."

WARNING_TEXT = (
  "Driver monitoring watches your face and warns you, then turns "
  "openpilot off, if you look away or stop responding.\n\n"
  "If you turn it off, openpilot will not warn you when you look away, "
  "will not turn itself off for that, and will not lock you out for it. "
  "Steering and speed help stay the same.\n\n"
  "Testing only. You are responsible for watching the road at all times.\n\n"
  "Accepting this once also lets you tap the driver face icon on the "
  "driving screen to turn monitoring off and on in one tap, with no "
  "menu to read while driving. Settings can make it ask again."
)

# Small screen: one short line per card, read one at a time.
WARNING_LINES = (
  "Driver monitoring watches\nyour face.",
  "It warns you, then turns\nopenpilot off, if you\nlook away.",
  "Off means no warning\nwhen you look away.",
  "No turn-off or lockout\nfor looking away either.",
  "Steering and speed help\nstay the same.",
  "Testing only. You must\nwatch the road at all\ntimes.",
  "Accept once, then tap\nthe face icon on the\ndriving screen to toggle.",
  "Go back, tap the switch\nagain, then slide to\nconfirm.",
)

SETTING_DESCRIPTION = (
  "On is normal: the cabin camera watches your face and openpilot warns you, "
  "then turns off, if you look away or stop responding. "
  "Off is for testing only. The first time, turning it off asks for the "
  "safety warning; after that, tap the driver face icon "
  "on the driving screen to turn it off and on in one tap. Turning it on "
  "is always one tap. Steering and speed help stay the same either way."
)

SETTING_DESCRIPTION_OFF = (
  "OFF for testing: openpilot will not warn you when you look away, "
  "will not turn itself off for that, and will not lock you out for it. "
  "Turn this back on for normal driving, here or by tapping the driver "
  "face icon on the driving screen."
)


def driver_monitoring_enabled(params) -> bool:
  """Read the switch, defaulting to on.

  The plain boolean reader returns False for an unset setting, which
  would silently mean monitoring off. The manager writes declared
  defaults at startup, but never rely on that ordering for this switch.
  """
  value = params.get(PARAM_DRIVER_MONITORING_ENABLED, return_default=True)
  return True if value is None else bool(value)


def _log_toggle(enabled, source, detail=""):
  try:
    from openpilot.common.swaglog import cloudlog
    cloudlog.info(f"driver monitoring {'ON' if enabled else 'OFF'} via {source}{detail}")
  except Exception:
    pass


def driver_monitoring_off_acknowledged(params) -> bool:
  """Has the safety warning been accepted once? Stored, survives reboot."""
  value = params.get(PARAM_DRIVER_MONITORING_OFF_ACKNOWLEDGED, return_default=True)
  return bool(value)


def set_driver_monitoring(params, enabled, source):
  """Write the one shared setting and log who changed it.

  source is "icon" or "settings". Both screens and the monitoring
  process read this same value live, so they agree with no reboot.
  """
  params.put_bool(PARAM_DRIVER_MONITORING_ENABLED, bool(enabled), block=True)
  _log_toggle(bool(enabled), source)


def acknowledge_and_turn_off(params, source="settings"):
  """Safety warning accepted: store that first, then turn off.

  Storing the acknowledgement first means a power loss in between
  leaves monitoring on with the acknowledgement saved, never off
  without it.
  """
  params.put_bool(PARAM_DRIVER_MONITORING_OFF_ACKNOWLEDGED, True, block=True)
  set_driver_monitoring(params, False, source)


def reset_acknowledgement(params, source="settings"):
  """Re-arm the safety warning. Does not change on/off itself."""
  params.put_bool(PARAM_DRIVER_MONITORING_OFF_ACKNOWLEDGED, False, block=True)
  _log_toggle(driver_monitoring_enabled(params), source, " (acknowledgement reset; warning will ask again)")


def toggle_from_icon(params, critical_alert=False):
  """One tap on the driver face icon. Returns an ICON_* outcome.

  On is always instant, including during a critical alert: it is the
  safe direction and needs no dialog ever. Off is instant only after
  the stored acknowledgement; before that the icon must not turn it
  off silently, so the caller shows the safety warning, or the short
  first-time notice pointing at Settings where warnings are parked only. During a critical alert an
  off-tap is refused (the alert owns the driver's attention and its
  touches); the icon target itself sits in a corner away from alert
  text on both screens.
  """
  if not driver_monitoring_enabled(params):
    set_driver_monitoring(params, True, "icon")
    return ICON_TURNED_ON
  if critical_alert:
    _log_toggle(True, "icon", " (off-tap refused during critical alert)")
    return ICON_BLOCKED_CRITICAL_ALERT
  if not driver_monitoring_off_acknowledged(params):
    _log_toggle(True, "icon", " (off-tap refused: safety warning not acknowledged yet)")
    return ICON_NEEDS_ACKNOWLEDGEMENT
  set_driver_monitoring(params, False, "icon")
  return ICON_TURNED_OFF


# --- Icon geometry at real device dimensions (touch-target checks) ---
# Rects are (x, y, width, height). Large screen 2160x1080, small
# screen 536x240. Single tap both ways, as directed: accidental-tap
# protection is the corner placement, the large target, the slash +
# toast feedback, and instant one-tap undo on the same icon. A
# press-and-hold for off was rejected because it defeats "just click"
# and keeps eyes/hands on the screen longer.
LARGE_SCREEN = (2160, 1080)
SMALL_SCREEN = (536, 240)
LARGE_ICON_SIZE = 192
LARGE_ICON_BORDER = 30
SMALL_ICON_SIZE = 60
SMALL_PANEL_WIDTH = 72
SMALL_NAV_COLUMN_WIDTH = 92


LARGE_LABEL_HEIGHT = 64
LARGE_LABEL_WIDTH = 340
LARGE_LABEL_GAP = 16
SMALL_LABEL_HEIGHT = 42
SMALL_ICON_SHIFT_WHEN_OFF = 38


def large_icon_touch_rect(is_rhd=False, monitor_off=False, screen=LARGE_SCREEN):
  """Bottom-corner target around the face icon, border included.

  When monitoring is off the "Monitor off" label pill sits ABOVE the
  icon (it used to be drawn below and clipped off the bottom edge),
  and the target grows upward to include the label, so tapping the
  label toggles too. The driving view insets content by the 30 px
  border, so the icon centre is 156 px from the screen corner edges,
  icon top 252 px from the bottom; label pill bottom is 16 px above
  that, pill top 332 px from the bottom on a 1080-tall screen, and
  the target top 348 px from the bottom: fully on screen, nothing
  below the icon to clip.
  """
  w, h = screen
  width = LARGE_ICON_SIZE + 2 * LARGE_ICON_BORDER
  if monitor_off:
    width = LARGE_LABEL_WIDTH + 12
  height = (LARGE_ICON_SIZE + 2 * LARGE_ICON_BORDER +
            (LARGE_LABEL_GAP + LARGE_LABEL_HEIGHT + LARGE_LABEL_GAP if monitor_off else 0))
  x = w - width if is_rhd else 0
  return (x, h - height, width, height)


def large_label_rect(is_rhd=False, screen=LARGE_SCREEN):
  """Label pill above the large-screen icon; (x, y, w, h), w centred later."""
  _, y, _, _ = large_icon_touch_rect(is_rhd, monitor_off=True, screen=screen)
  x = screen[0] - LARGE_LABEL_WIDTH - 12 if is_rhd else 12
  return (x, y + LARGE_LABEL_GAP, LARGE_LABEL_WIDTH, LARGE_LABEL_HEIGHT)


def small_icon_touch_rect(show_navigation=False, monitor_off=False, screen=SMALL_SCREEN):
  """Top of the left panel (or navigation left column), full width.

  When monitoring is off, the two-line "monitor / off" label pill
  sits above the icon inside the panel and the icon shifts down by
  SMALL_ICON_SHIFT_WHEN_OFF, so label + icon stay fully on the
  536x240 screen and both are inside this target.
  """
  width = SMALL_NAV_COLUMN_WIDTH if show_navigation else SMALL_PANEL_WIDTH
  height = SMALL_ICON_SIZE + 12 + (SMALL_ICON_SHIFT_WHEN_OFF if monitor_off else 0)
  return (0, 0, width, height)


def small_label_rect(show_navigation=False, screen=SMALL_SCREEN):
  width = SMALL_NAV_COLUMN_WIDTH if show_navigation else SMALL_PANEL_WIDTH
  return (1, 2, width - 2, SMALL_LABEL_HEIGHT)


def rects_overlap(a, b):
  return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
