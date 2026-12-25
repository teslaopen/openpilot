"""What the status line on the driving screen says (NAPStatusLine): is it steering, is it following, and the real gap to the
car ahead beside the chosen one. No drawing, and nothing here drives. The words are those of the 3X's side view."""
import time

from openpilot.cereal import log
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, clamp_follow_distance, preap_follow_seconds
from openpilot.selfdrive.ui.lib.side_view import (CAR_MAX_AGE_S, GAP_MIN_SPEED, RADAR_MAX_AGE_S, UNKNOWN, car_ahead, following_state, fresh,
                                                  steering_state)
from openpilot.selfdrive.ui.ui_state import ui_state

READ_EVERY_S = 0.5
NO_CAR = "none"


def status_line_on() -> bool:
  """Not under a full alert. Other cars don't report what this shows."""
  return (ui_state.status_line and ui_state.CP is not None and ui_state.CP.carFingerprint == 'TESLA_MODEL_S_PREAP' and
          ui_state.sm['selfdriveState'].alertSize != log.SelfdriveState.AlertSize.full)


class ChosenGap:
  """Seconds to the car ahead as set, read twice a second. One step more while calm traffic of the full stalk push is on,
  as in the planner."""

  def __init__(self):
    self._read_at = float('-inf')
    self._step = 0

  def seconds(self, now: float, calm_traffic: bool) -> float:
    if now - self._read_at >= READ_EVERY_S:
      self._read_at, self._step = now, clamp_follow_distance(ui_state.params.get(PARAM_FOLLOW_DISTANCE, return_default=True))
    return preap_follow_seconds(clamp_follow_distance(self._step + 1) if calm_traffic else self._step)


class StatusLine:
  def __init__(self):
    self._chosen = ChosenGap()

  def parts(self) -> tuple[str, str, str, str]:
    """Steering, following, the real gap, the chosen gap. A dash for what isn't known, "" for a chosen gap that says nothing now."""
    sm, now = ui_state.sm, time.monotonic()
    car, control, lead = sm['carState'], sm['carControl'], sm['radarState'].leadOne
    car_known = fresh(now, sm.recv_time['carState'], CAR_MAX_AGE_S)
    control_known = fresh(now, sm.recv_time['carControl'], CAR_MAX_AGE_S)
    gap, _ = car_ahead(car_known and fresh(now, sm.recv_time['radarState'], RADAR_MAX_AGE_S), lead.present, lead.dRel, lead.vLead,
                       car.vEgo, ui_state.is_metric)
    chosen = "" if gap == UNKNOWN or car.vEgo < GAP_MIN_SPEED else f"{self._chosen.seconds(now, car.preapStalkPush.calm):.1f} s"
    return (steering_state(control_known, control.latActive, control.preapSignalPaused),
            following_state(control_known and car_known, control.longActive, control.cruiseControl.override, car),
            gap, chosen)
