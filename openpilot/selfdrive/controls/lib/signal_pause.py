"""Steering waits while the driver signals and drives slowly, on a pre-AP Model S. Off by default, behind a warning.

For turning by hand at a corner without working against the car. Engagement and cruise stay as they
are. Steering comes back from the wheel's own angle, once the signal is off (or the car is faster
again), nobody turns the wheel and it is about straight.
"""
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.realtime import DT_CTRL
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.controls.lib.desire_helper import SIGNAL_FLASH_GAP
from openpilot.selfdrive.controls.lib.turn_helper import RESUME_TIME, STRAIGHT_CURVATURE
from opendbc.car.tesla.preap.nap_params import NAPParamKeys, clamp_signal_pause_speed

SPEED_HYSTERESIS = 2 * CV.MPH_TO_MS


def read_pause_speed(params: Params) -> float:
  """m/s, 0 when off. With turns steered by the car on, the same signal asks for such a turn."""
  try:
    if params.get_bool(NAPParamKeys.SIGNAL_PAUSE) and not params.get_bool(NAPParamKeys.TURN_STEERING):
      return clamp_signal_pause_speed(params.get(NAPParamKeys.SIGNAL_PAUSE_SPEED, return_default=True)) * CV.MPH_TO_MS
  except Exception:
    cloudlog.exception("reading the signal pause setting failed, it is off")
  return 0.0


class SignalPause:
  def __init__(self):
    self.max_speed = 0.0
    self.paused = False
    self.signal = False
    self.hazard = False
    self.dark_time = 0.0
    self.ready_time = 0.0

  def update(self, engaged: bool, lane_changing: bool, CS, curvature: float) -> bool:
    if self.max_speed <= 0.0 and not self.paused:
      return False
    self._update_signal(CS.leftBlinker, CS.rightBlinker)
    wanted = self.signal and CS.vEgo < self.max_speed + (SPEED_HYSTERESIS if self.paused else 0.0)

    if not engaged:
      self.paused = False
    elif not self.paused:
      self.paused = wanted and not lane_changing
      self.ready_time = 0.0
    else:
      busy = wanted or CS.steeringPressed or abs(curvature) > STRAIGHT_CURVATURE
      self.ready_time = 0.0 if busy else self.ready_time + DT_CTRL
      self.paused = self.ready_time < RESUME_TIME
    return self.paused

  def _update_signal(self, left: bool, right: bool):
    """The car's signal status may go dark between flashes. Hazard lights are no signal."""
    self.dark_time = 0.0 if left or right else self.dark_time + DT_CTRL
    self.hazard = (self.hazard or (left and right)) and self.dark_time <= SIGNAL_FLASH_GAP
    self.signal = not self.hazard and (left or right or (self.signal and self.dark_time <= SIGNAL_FLASH_GAP))
