"""When the driving screen is calm (lib/calm.py), and what brings the bright look back."""
import time

from openpilot.cereal import log
from openpilot.common.options import is_maverick
from openpilot.selfdrive.ui.lib.calm import CALM, calm
from openpilot.selfdrive.ui.onroad.alert_renderer import Alert, get_alert
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app

AlertSize, AlertStatus = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus


def screen_colors_calm() -> bool:
  """Only where the setting can be found: on this car."""
  return ui_state.screen_colors == CALM and is_maverick(ui_state.CP)


def needs_the_driver(alert: Alert | None) -> bool:
  """Not a short notice: those come often, and the screen would flash."""
  if alert is None or alert.size == AlertSize.none:
    return False
  return alert.size == AlertSize.full or alert.status != AlertStatus.normal


class CalmScreen:
  """The driving screens call update() first thing, every frame."""
  def __init__(self):
    self._last = float('-inf')

  def update(self) -> None:
    now, wanted = time.monotonic(), screen_colors_calm()
    since, self._last = now - self._last, now
    if since > 1.0:  # the driving screen has just come up
      calm.start(wanted)
    calm.update(since, wanted, needs_the_driver(get_alert(ui_state.sm)), ui_state.light_sensor, len(gui_app.mouse_events) > 0)
