"""Turns steered by the car on a pre-AP Model S. Experimental, off until the driver accepts its warning.

Below TURN_SPEED_MAX the turn signal then means a turn, above it a lane change. The driver
decides when to go: signal, then a short push on the wheel. The driving model is asked for a
turn once and steers it within the normal limits. It can go wide or straight on.

A push on the wheel or the brake during a turn takes the steering away from the car at once
(TurnTakeover, in controlsd). Firm steering and the stalk end engagement as always.
"""
import math

from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.realtime import DT_CTRL, DT_MDL
from openpilot.selfdrive.controls.lib.desire_helper import LANE_CHANGE_SPEED_MIN, PUSH_TIME_MAX, SIGNAL_FLASH_GAP, STOPPED_SPEED, SignalPull

Direction = log.LaneChangeDirection
TurnState = log.TurnState

TURN_SPEED_MAX = LANE_CHANGE_SPEED_MIN   # a signal means a turn below this
TURN_SPEED_HYSTERESIS = 2 * CV.MPH_TO_MS
STOPPED_HYSTERESIS = 0.5                 # m/s
TURN_SPEED_END = 25 * CV.MPH_TO_MS
TURN_TIME_MAX = 15.0                     # s
TURN_BEGUN = math.radians(15)
TURN_BEGIN_TIME = 6.0                    # s: about how long the model remembers being asked
TURN_DONE = math.radians(60)
TURN_HEADING_MAX = math.radians(130)
STRAIGHT_CURVATURE = 1 / 50              # 1/m
RESUME_TIME = 1.0                        # s

TURN_DESIRE = {Direction.left: log.Desire.turnLeft, Direction.right: log.Desire.turnRight}


class TurnHelper:
  def __init__(self):
    self.enabled = False
    self.signal = SignalPull()
    self.state = TurnState.off
    self.direction = Direction.none
    self.slow = False
    self.moving = False
    self.lane_changed = False  # this signal already started a lane change
    self.turned = False        # this signal already started a turn
    self.pressed = False
    self.pushing = False
    self.push_time = 0.0
    self.push_valid = 0.0
    self.timer = 0.0
    self.heading = 0.0
    self.ended = False         # for one frame: the model has to forget the turn

  @property
  def owns_signal(self) -> bool:
    """The signal means a turn, so it must not start a lane change."""
    return self.enabled and (self.slow or self.turned)

  @property
  def desire(self):
    return TURN_DESIRE[self.direction] if self.state == TurnState.turning else log.Desire.none

  def update(self, CS, lateral_active, turn_prob, curvature, lane_changing):
    self.ended = False
    self.signal.update(CS.leftBlinker, CS.rightBlinker)
    signal_on = self.signal.direction != Direction.none
    turning = self.state == TurnState.turning
    if self.signal.new or (not signal_on and not turning):
      self.lane_changed = self.turned = False
    self.lane_changed = self.lane_changed or lane_changing
    self.slow = CS.vEgo < TURN_SPEED_MAX + (TURN_SPEED_HYSTERESIS if self.slow else 0.0)

    self.moving = CS.vEgo > STOPPED_SPEED - (STOPPED_HYSTERESIS if self.moving else 0.0)

    if turning:
      self.turned = True
      if self._turn_over(CS, lateral_active, turn_prob, curvature, signal_on):
        self.state = TurnState.off
        self.direction = Direction.none
        self.ended = True
      self._reset_push(CS)
      return

    waiting = self.enabled and lateral_active and self.slow and self.moving and signal_on and \
              not (lane_changing or self.lane_changed or self.turned)
    if not waiting:
      self.state = TurnState.off
      self.direction = Direction.none
      self._reset_push(CS)
      return

    if self.direction != self.signal.direction:
      self._reset_push(CS)
    self.state = TurnState.waiting
    self.direction = self.signal.direction
    if self._pushed(CS) and self.signal.lit and not (CS.steeringPressed or CS.preapDriverBrake):
      self.state = TurnState.turning
      self.timer = self.heading = 0.0

  def _turn_over(self, CS, lateral_active, turn_prob, curvature, signal_on) -> bool:
    self.timer += DT_MDL
    self.heading += curvature * CS.vEgo * DT_MDL * (1 if self.direction == Direction.right else -1)
    taken_over = not (self.enabled and lateral_active) or CS.steeringPressed or CS.preapDriverBrake
    # the lever springs back by itself in a turn, so signal off only calls off a turn that has not begun
    called_off = self.heading < TURN_BEGUN and (not signal_on or self.signal.direction != self.direction)
    never_begun = self.heading < TURN_BEGUN and self.timer > TURN_BEGIN_TIME
    done = (self.heading > TURN_DONE and abs(curvature) < STRAIGHT_CURVATURE) or (self.timer > 0.5 and turn_prob < 0.02)
    too_far = self.heading > TURN_HEADING_MAX or self.timer > TURN_TIME_MAX or not self.moving or CS.vEgo > TURN_SPEED_END
    return taken_over or called_off or never_begun or done or too_far

  def _reset_push(self, CS):
    self.pressed = CS.steeringPressed
    self.pushing = False
    self.push_time = self.push_valid = 0.0

  def _pushed(self, CS) -> bool:
    """A push toward the turn counts once let go. A longer one is the driver steering."""
    toward = CS.steeringPressed and (CS.steeringTorque > 0) == (self.direction == Direction.left)
    self.pushing = toward and (self.pushing or not self.pressed)
    self.pressed = CS.steeringPressed
    let_go = not self.pressed and 0.0 < self.push_time <= PUSH_TIME_MAX
    self.push_time = self.push_time + DT_MDL if self.pushing else 0.0
    self.push_valid = SIGNAL_FLASH_GAP if let_go else max(0.0, self.push_valid - DT_MDL)
    return self.push_valid > 0.0


class TurnTakeover:
  """Pauses steering from the moment the driver steps in during a turn, until the wheel is let go and about straight."""
  def __init__(self):
    self.paused = False
    self.quiet_time = 0.0

  def update(self, engaged: bool, turning: bool, CS, curvature: float) -> bool:
    driver = CS.steeringPressed or CS.preapDriverBrake
    if not engaged:
      self.paused = False
    elif turning and driver:
      self.paused = True
      self.quiet_time = 0.0
    elif self.paused:
      self.quiet_time = 0.0 if driver or abs(curvature) > STRAIGHT_CURVATURE else self.quiet_time + DT_CTRL
      self.paused = self.quiet_time < RESUME_TIME
    return self.paused
