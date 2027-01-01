"""What the status line on the driving screen says (NAPStatusLine): is it steering, is cruise on, and the real gap to the
car ahead. No drawing, and nothing here drives. The words are those of the 3X's side view."""
import time

from openpilot.cereal import log
from openpilot.common.options import is_maverick
from openpilot.selfdrive.ui.lib.side_view import CAR_MAX_AGE_S, RADAR_MAX_AGE_S, car_ahead, cruise_state, fresh, steering_state
from openpilot.selfdrive.ui.ui_state import ui_state

NO_CAR = "none"


def status_line_on() -> bool:
  """Not under a full alert."""
  return ui_state.status_line and is_maverick(ui_state.CP) and ui_state.sm['selfdriveState'].alertSize != log.SelfdriveState.AlertSize.full


def status_parts() -> tuple[str, str, str]:
  """Steering, cruise, the real gap. A dash for what isn't known."""
  sm, now = ui_state.sm, time.monotonic()
  car, control, lead = sm['carState'], sm['carControl'], sm['radarState'].leadOne
  car_known = fresh(now, sm.recv_time['carState'], CAR_MAX_AGE_S)
  control_known = fresh(now, sm.recv_time['carControl'], CAR_MAX_AGE_S)
  gap, _ = car_ahead(car_known and fresh(now, sm.recv_time['radarState'], RADAR_MAX_AGE_S), lead.present, lead.dRel, lead.vLead,
                     car.vEgo, ui_state.is_metric)
  return (steering_state(control_known, control.latActive),
          cruise_state(control_known and car_known, ui_state.has_longitudinal_control, control, car), gap)
