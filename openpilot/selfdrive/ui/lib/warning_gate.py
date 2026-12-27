"""When the safety warning of an option may be accepted. Every option with a warning uses this.

Accepting while driving is allowed for the testing phase (owner, 2026-12-24). To allow it
only while parked, set PARKED_ONLY to True: nothing else has to change.

This is only about accepting warnings. Putting a settings backup back, the steering
software and switching driving models have their own checks and stay parked only.
"""
import time

from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.updated.while_on import driving

PARKED_ONLY = False
CLOSE_AFTER_S = 15.0        # an untouched warning closes by itself while the car is on
ALERTS_SILENT_S = 5.0       # selfdrived has stopped: the driving screen shows its own alert then

AlertSize, AlertStatus = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus


def may_accept() -> bool:
  return ui_state.is_offroad() or not PARKED_ONLY


def driving_alert() -> bool:
  """An alert the driver has to act on, not a short notice like "Steering Stays On"."""
  sm = ui_state.sm
  if not ui_state.started or not sm.seen['selfdriveState']:
    return False
  if time.monotonic() - sm.recv_time['selfdriveState'] > ALERTS_SILENT_S:
    return True
  ss = sm['selfdriveState']
  return ss.alertSize == AlertSize.full or (ss.alertSize != AlertSize.none and ss.alertStatus != AlertStatus.normal)


def moving_text() -> str:
  """The speed, for a warning that covers the driving screen. Empty while the car is off."""
  sm = ui_state.sm
  if ui_state.is_offroad() or not sm.seen['carState']:
    return ""
  cs = sm['carState']
  speed = max(0.0, cs.vEgoCluster or cs.vEgo) * (CV.MS_TO_KPH if ui_state.is_metric else CV.MS_TO_MPH)
  return f"{round(speed)} {'km/h' if ui_state.is_metric else 'mph'}"


class WarningGate:
  """For an open warning. While the car is on, it closes as declined when a driving alert comes or nobody touches it."""
  def __init__(self):
    self._touched = time.monotonic()

  def must_close(self, touching: bool = False) -> bool:
    now = time.monotonic()
    if touching or ui_state.is_offroad():
      self._touched = now
    return self._interrupted() or now - self._touched > CLOSE_AFTER_S

  def _interrupted(self) -> bool:
    return driving_alert()


class StandingGate(WarningGate):
  """For a warning about a car that stands. A car that is off but counts as on can have an alert all the time."""
  def _interrupted(self) -> bool:
    return driving(ui_state.sm)
