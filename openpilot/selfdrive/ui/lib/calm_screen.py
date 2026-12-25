"""When the driving screen is calm (lib/calm.py), and what brings the bright look back."""
import time

from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.calm import CALM, calm
from openpilot.selfdrive.ui.onroad.alert_renderer import Alert, is_banner, get_alert
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app

AlertSize, AlertStatus = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus


def screen_colors_calm() -> bool:
  """Only where the setting can be found: on this car."""
  return ui_state.screen_colors == CALM and ui_state.CP is not None and ui_state.CP.carFingerprint == 'TESLA_MODEL_S_PREAP'


def needs_the_driver(alert: Alert | None) -> bool:
  """Not a short notice such as "Steering Stays On": those come often, and the screen would flash."""
  if alert is None or alert.size == AlertSize.none:
    return False
  return alert.size == AlertSize.full or alert.status != AlertStatus.normal or is_banner(alert.alert_type)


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
