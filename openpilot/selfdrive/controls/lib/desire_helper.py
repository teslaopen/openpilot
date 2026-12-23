from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.realtime import DT_MDL

LaneChangeState = log.LaneChangeState
LaneChangeDirection = log.LaneChangeDirection

LANE_CHANGE_SPEED_MIN = 20 * CV.MPH_TO_MS
LANE_CHANGE_TIME_MAX = 10.
LANE_CHANGE_START_TIME = 0.5

# Signal-only lane changes (pre-AP Model S): no push on the wheel, the change
# starts this long after the turn signal is pulled.
SIGNAL_ONLY_DELAY = 1.5
# The car's signal status may go dark between flashes. Dark for longer than this
# means the signal is off. A change never starts while it reads dark.
SIGNAL_FLASH_GAP = 0.6


def signal_only_lane_change(CP) -> bool:
  return CP.brand == "tesla" and CP.carFingerprint == "TESLA_MODEL_S_PREAP"


class SignalPull:
  """Turns the turn signal into single pulls: `new` is True for one frame per pull."""
  def __init__(self):
    self.direction = LaneChangeDirection.none
    self.new = False
    self.lit = False
    self.dark_time = 0.0
    self.hazard = False

  def update(self, left, right):
    self.new = False
    # After hazard lights, everything has to go dark before a pull counts again.
    self.hazard = self.hazard or (left and right)
    self.lit = left != right and not self.hazard
    if self.lit:
      direction = LaneChangeDirection.left if left else LaneChangeDirection.right
      self.new = direction != self.direction
      self.direction = direction

    self.dark_time = 0.0 if left or right else self.dark_time + DT_MDL
    if self.dark_time > SIGNAL_FLASH_GAP:
      self.hazard = False
    if self.hazard or self.dark_time > SIGNAL_FLASH_GAP:
      self.direction = LaneChangeDirection.none


class DesireHelper:
  def __init__(self, signal_only=False, allowed=True):
    self.signal_only = signal_only
    self.allowed = allowed  # signal_only: the driver accepted the crash warning in the settings
    self.signal = SignalPull()
    self.lane_change_state = LaneChangeState.off
    self.lane_change_direction = LaneChangeDirection.none
    self.lane_change_timer = 0.0
    self.prev_one_blinker = False
    self.prev_steering_pressed = False
    self.steering_pressed = False
    self.desire = log.Desire.none

  @staticmethod
  def get_lane_change_direction(CS):
    return LaneChangeDirection.left if CS.leftBlinker else LaneChangeDirection.right

  def update(self, carstate, lateral_active, lane_change_prob):
    v_ego = carstate.vEgo
    one_blinker = carstate.leftBlinker != carstate.rightBlinker
    below_lane_change_speed = v_ego < LANE_CHANGE_SPEED_MIN

    # only count steering presses that start after engaging
    self.steering_pressed = lateral_active and carstate.steeringPressed and (self.steering_pressed or not self.prev_steering_pressed)
    self.prev_steering_pressed = carstate.steeringPressed

    if self.signal_only:
      self._update_signal_only(carstate, lateral_active, below_lane_change_speed, lane_change_prob)
    elif not lateral_active or self.lane_change_timer > LANE_CHANGE_TIME_MAX:
      self.lane_change_state = LaneChangeState.off
      self.lane_change_direction = LaneChangeDirection.none
      self.lane_change_timer = 0.0
    else:
      if self.lane_change_state == LaneChangeState.off and one_blinker and not self.prev_one_blinker and not below_lane_change_speed:
        self.lane_change_state = LaneChangeState.preLaneChange
        self.lane_change_timer = 0.0
        # Initialize lane change direction to prevent UI alert flicker
        self.lane_change_direction = self.get_lane_change_direction(carstate)

      elif self.lane_change_state == LaneChangeState.preLaneChange:
        # Update lane change direction
        self.lane_change_direction = self.get_lane_change_direction(carstate)

        torque_applied = self.steering_pressed and \
                         ((carstate.steeringTorque > 0 and self.lane_change_direction == LaneChangeDirection.left) or
                          (carstate.steeringTorque < 0 and self.lane_change_direction == LaneChangeDirection.right))

        blindspot_detected = ((carstate.leftBlindspot and self.lane_change_direction == LaneChangeDirection.left) or
                              (carstate.rightBlindspot and self.lane_change_direction == LaneChangeDirection.right))

        if not one_blinker or below_lane_change_speed:
          self.lane_change_state = LaneChangeState.off
          self.lane_change_direction = LaneChangeDirection.none
          self.lane_change_timer = 0.0
        elif torque_applied and not blindspot_detected:
          self.lane_change_state = LaneChangeState.laneChangeStarting
          self.lane_change_timer = 0.0

      elif self.lane_change_state == LaneChangeState.laneChangeStarting:
        self.lane_change_timer += DT_MDL

        if lane_change_prob < 0.02 and self.lane_change_timer >= LANE_CHANGE_START_TIME:
          self.lane_change_timer = 0.0
          if one_blinker:
            self.lane_change_state = LaneChangeState.preLaneChange
            self.lane_change_direction = self.get_lane_change_direction(carstate)
          else:
            self.lane_change_state = LaneChangeState.off
            self.lane_change_direction = LaneChangeDirection.none

    self.prev_one_blinker = one_blinker and lateral_active

    self.desire = log.Desire.none
    if self.lane_change_state == LaneChangeState.laneChangeStarting:
      if self.lane_change_direction == LaneChangeDirection.left:
        self.desire = log.Desire.laneChangeLeft
      elif self.lane_change_direction == LaneChangeDirection.right:
        self.desire = log.Desire.laneChangeRight

  def _update_signal_only(self, carstate, lateral_active, below_lane_change_speed, lane_change_prob):
    """One pull of the turn signal gives one lane change, without a push on the wheel.

    Only a pull made while openpilot is steering above the minimum speed counts.
    A signal that was already on when steering started, or that is still on after a
    change, does nothing until it is pulled again. Without `allowed` there are no
    lane changes at all. One that has started finishes: the model already has it.
    """
    self.signal.update(carstate.leftBlinker, carstate.rightBlinker)
    self.lane_change_timer += DT_MDL

    if not lateral_active:
      self._set_state(LaneChangeState.off)

    elif self.lane_change_state == LaneChangeState.laneChangeStarting:
      done = lane_change_prob < 0.02 and self.lane_change_timer >= LANE_CHANGE_START_TIME
      if done or self.lane_change_timer > LANE_CHANGE_TIME_MAX:
        self._set_state(LaneChangeState.off)

    elif below_lane_change_speed or not self.allowed:
      self._set_state(LaneChangeState.off)

    elif self.signal.new:
      self._set_state(LaneChangeState.preLaneChange, self.signal.direction)

    elif self.lane_change_state == LaneChangeState.preLaneChange:
      left = self.lane_change_direction == LaneChangeDirection.left
      blindspot_detected = carstate.leftBlindspot if left else carstate.rightBlindspot
      steering_against = self.steering_pressed and (carstate.steeringTorque < 0 if left else carstate.steeringTorque > 0)

      if self.signal.direction == LaneChangeDirection.none or steering_against:
        self._set_state(LaneChangeState.off)
      elif self.lane_change_timer > SIGNAL_ONLY_DELAY - DT_MDL / 2 and self.signal.lit and not blindspot_detected:
        self._set_state(LaneChangeState.laneChangeStarting, self.lane_change_direction)

  def _set_state(self, state, direction=LaneChangeDirection.none):
    self.lane_change_state = state
    self.lane_change_direction = direction
    self.lane_change_timer = 0.0
