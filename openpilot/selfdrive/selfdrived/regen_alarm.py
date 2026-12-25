"""What is heard when regen won't be enough (pre-AP Tesla, setting NAPRegenAlarm).

This only picks a sound. When the warnings start and end, what they look like and
what cruise and regen do is decided elsewhere and is the same for every choice.
"""
from openpilot.cereal import log
from opendbc.car.tesla.preap.nap_params import REGEN_ALARM_LOUD, REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_NO_SOUND
from openpilot.selfdrive.selfdrived.events import Alert, ET

AudibleAlert = log.SelfdriveState.AudibleAlert

BRAKE_SOON = f"preapBrakeSoon/{ET.WARNING}"
BRAKE_NOW = f"preapBrakeNow/{ET.WARNING}"
BRAKE_NOW_LOUD = f"preapBrakeNow/{ET.PERMANENT}"
REGEN_ALARM_TYPES = (BRAKE_SOON, BRAKE_NOW, BRAKE_NOW_LOUD)

# sounds that repeat until the driver acts
REPEATING = (AudibleAlert.promptRepeat, AudibleAlert.promptDistracted, AudibleAlert.warningSoft,
             AudibleAlert.warningImmediateUser, AudibleAlert.warningImmediateSystem)


def alert_sound(shown: Alert, others: Alert, choice: int):
  """The sound for the alert on the screen. `others` is what would be shown without the regen warnings:
  one of them can hide it (driver distracted, for example), and its sound must not go missing with ours."""
  if shown.alert_type not in REGEN_ALARM_TYPES or choice == REGEN_ALARM_LOW_THEN_LOUD:
    return shown.audible_alert

  if choice == REGEN_ALARM_LOUD:
    # "Get Ready To Brake" is only a soft beep (owner, 2026-12-25). Soundd starts this at full volume for Brake Now
    return shown.audible_alert if shown.alert_type == BRAKE_SOON else AudibleAlert.warningSoft

  hidden = others.audible_alert
  if hidden == AudibleAlert.warningSoft:
    hidden = AudibleAlert.warningImmediateSystem  # same sound, but rising as usual: soundd skips that only for ours

  if choice == REGEN_ALARM_NO_SOUND:
    return hidden
  # low sound only: each low sound once, and the loud one never
  if shown.alert_type != BRAKE_NOW_LOUD:
    return shown.audible_alert
  return hidden if hidden in REPEATING else AudibleAlert.prompt
