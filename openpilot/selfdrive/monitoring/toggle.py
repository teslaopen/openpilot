"""Driver monitoring off switch (testing branches).

One stored setting, default on. Both settings screens (comma 3X large
screen and comma 4 small screen) use this same warning wording, and the
monitoring process re-reads the setting live, so no reboot is needed.
"""

PARAM_DRIVER_MONITORING_ENABLED = "DriverMonitoringEnabled"

WARNING_TITLE = "Turn driver monitoring off?"

WARNING_TEXT = (
  "Driver monitoring watches your face and warns you, then turns "
  "openpilot off, if you look away or stop responding.\n\n"
  "If you turn it off, openpilot will not warn you when you look away, "
  "will not turn itself off for that, and will not lock you out for it. "
  "Steering and speed help stay the same.\n\n"
  "Testing only. You are responsible for watching the road at all times."
)

# Small screen: one short line per card, read one at a time.
WARNING_LINES = (
  "Driver monitoring watches\nyour face.",
  "It warns you, then turns\nopenpilot off, if you\nlook away.",
  "Off means no warning\nwhen you look away.",
  "No turn-off or lockout\nfor looking away either.",
  "Steering and speed help\nstay the same.",
  "Testing only. You must\nwatch the road at all\ntimes.",
  "Go back, tap the switch\nagain, then slide to\nconfirm.",
)

SETTING_DESCRIPTION = (
  "On is normal: the cabin camera watches your face and openpilot warns you, "
  "then turns off, if you look away or stop responding. "
  "Off is for testing only and asks for confirmation first. "
  "Steering and speed help stay the same either way."
)

SETTING_DESCRIPTION_OFF = (
  "OFF for testing: openpilot will not warn you when you look away, "
  "will not turn itself off for that, and will not lock you out for it. "
  "Turn this back on for normal driving."
)


def driver_monitoring_enabled(params) -> bool:
  """Read the switch, defaulting to on.

  The plain boolean reader returns False for an unset setting, which
  would silently mean monitoring off. The manager writes declared
  defaults at startup, but never rely on that ordering for this switch.
  """
  value = params.get(PARAM_DRIVER_MONITORING_ENABLED, return_default=True)
  return True if value is None else bool(value)
