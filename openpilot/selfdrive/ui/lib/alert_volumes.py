"""Routine sounds can be turned down, everything else always plays as loud as before.

Routine is only the engage sound, the two chimes of selfdrived/chimes.py and the lane that the route needs. Steering that
turns off or refuses to turn on, brake and driver monitoring alerts and any sound not named
here keep their volume.
"""
from openpilot.cereal import log

AudibleAlert = log.SelfdriveState.AudibleAlert

ROUTINE_VOLUMES = (0.25, 0.5, 0.75, 1.0)
ROUTINE_VOLUME_DEFAULT = 3

ROUTINE_SOUNDS = (AudibleAlert.engage,)
# These share their sound with a brake alert, so they go by type.
ROUTINE_ALERT_TYPES = ("preapLeadDeparted/warning", "preapCheckTheLight/warning", "navLaneCall/permanent")


def clamp_routine_volume(value) -> int:
  return value if value in range(len(ROUTINE_VOLUMES)) else ROUTINE_VOLUME_DEFAULT


def volume_factor(sound: int, alert_type: str, setting: int) -> float:
  if sound in ROUTINE_SOUNDS or (sound == AudibleAlert.preAlert and alert_type in ROUTINE_ALERT_TYPES):
    return ROUTINE_VOLUMES[clamp_routine_volume(setting)]
  return 1.0
