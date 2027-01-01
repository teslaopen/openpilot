"""Says once, and once more, which lane the route needs for the next freeway exit or split. Sound and text only.

navd decides what and when (navigation/lanes.py). The driver's turn signal starts the lane change, never this."""
from openpilot.cereal import log
from openpilot.common.hardware import HARDWARE
from openpilot.selfdrive.controls.lib.desire_helper import EdgeWatch, has_signal_start
from openpilot.selfdrive.navigation.lane_words import alert_lines

LaneChangeState = log.LaneChangeState
LaneChangeDirection = log.LaneChangeDirection
SIDES = {'left': LaneChangeDirection.left, 'right': LaneChangeDirection.right}

SHOW_TIME = 6.0  # s
ALERT_TYPE = 'navLaneCall/permanent'


class LaneCallAlert:
  """`update` is True while the alert is up. A call that comes during a lane change waits for its end, and the driver's signal ends it."""
  def __init__(self, CP, dt: float):
    self.signal_start = has_signal_start(CP)
    self.dt = dt
    self.number = 0
    self.waiting = False
    self.showing = 0.0
    self.edges = EdgeWatch()
    self.at_edge = False  # the camera sees no lane on that side
    self.by_itself = False  # the driver's setting: the turn signal alone starts a lane change

  def update(self, sm, v_ego: float) -> bool:
    call = sm['navInstruction'].laneCall
    if not (sm.alive['navInstruction'] and sm.valid['navInstruction'] and str(call.stage) in ('early', 'now')):
      self.waiting, self.showing = False, 0.0
      return False

    if sm.updated['modelV2']:
      self.edges.update(sm['modelV2'], v_ego)
    self.at_edge = self.edges.no_lane(SIDES.get(str(call.side)))
    self.waiting = self.waiting or call.number != self.number
    self.number = call.number
    self.showing = max(0.0, self.showing - self.dt)
    if sm['modelV2'].meta.laneChangeState != LaneChangeState.off:
      self.showing = 0.0
    elif self.waiting:
      self.waiting = False
      # in the outermost lane already: the second call would only be noise
      self.showing = 0.0 if self.at_edge and call.outerLane and str(call.stage) == 'now' else SHOW_TIME
    return self.showing > 0.0

  def word(self, alerts, sm, metric: bool) -> None:
    """Put the words of this moment on the alert, if it is among these."""
    for alert in alerts:
      if alert.alert_type == ALERT_TYPE:
        instruction = sm['navInstruction']
        alert.alert_text_1, alert.alert_text_2 = alert_lines(instruction.laneCall, instruction.lanes, metric, sm['carControl'].latActive,
                                                             self.by_itself and self.signal_start, self.at_edge, small=HARDWARE.get_device_type() == 'mici')
