"""Per-alert volumes with a safety floor (experimental).

Only routine sounds can be turned down: engage, disengage, refuse, and the
experimental lead-departed / check-the-light chimes. Every warning sound
(brake, driver monitoring, takeover, prompt, critical, and anything not
named here) always plays at stock volume, whatever the setting says.
Unknown alert types default to stock volume, never to quiet.

The setting is an index: 0=25%, 1=50%, 2=75%, 3=100% (stock, default).
At the default the factor is exactly 1.0 for every sound, so behavior is
identical to before this feature existed.
"""

ROUTINE_VOLUME_PERCENTS = (25, 50, 75, 100)
ROUTINE_VOLUME_DEFAULT_INDEX = 3

# AudibleAlert names that are routine, not warnings.
ROUTINE_AUDIBLE_ALERTS = frozenset(("engage", "disengage", "refuse"))

# Alert types (event/type) that are routine chimes. Their AudibleAlert is
# shared with real warnings, so they are matched by type, never by sound:
# turning chimes down must not turn the brake warning down with them.
ROUTINE_ALERT_TYPES = frozenset((
  "preapLeadDeparted/warning",
  "preapCheckTheLight/warning",
))


def clamp_routine_volume_index(value):
  try:
    index = int(value)
  except (TypeError, ValueError):
    return ROUTINE_VOLUME_DEFAULT_INDEX
  return max(0, min(len(ROUTINE_VOLUME_PERCENTS) - 1, index))


def routine_volume_percent(index):
  return ROUTINE_VOLUME_PERCENTS[clamp_routine_volume_index(index)]


def volume_factor(alert_type, audible_alert_name, index):
  """Multiplier for one sound. 1.0 means stock volume."""
  if alert_type in ROUTINE_ALERT_TYPES or audible_alert_name in ROUTINE_AUDIBLE_ALERTS:
    return routine_volume_percent(index) / 100.0
  return 1.0
