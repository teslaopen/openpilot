import math
from collections import deque

from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.realtime import DT_MDL

LaneChangeState = log.LaneChangeState
LaneChangeDirection = log.LaneChangeDirection

LANE_CHANGE_SPEED_MIN = 20 * CV.MPH_TO_MS
LANE_CHANGE_TIME_MAX = 10.
LANE_CHANGE_START_TIME = 0.5

# The car's signal status may go dark between flashes. Dark for longer than this
# means the signal is off. A change never starts while it reads dark.
SIGNAL_FLASH_GAP = 0.6

# Pre-AP Model S: lane changes at any speed. Below LANE_CHANGE_SPEED_MIN a signal and a
# hand on the wheel can just as well mean a turn, so these tell the two apart there.
STOPPED_SPEED = 1.0        # m/s: nothing starts while the car stands
PUSH_TIME_MAX = 1.5        # s: a longer push is the driver steering
TURN_CURVATURE = 1 / 15    # 1/m: tighter than a lane change needs
TURN_HEADING = math.radians(45)
TURN_HEADING_TIME = 5.0    # s
SLOWING_ACCEL = -0.7       # m/s^2: slowing down for a turn or a stop
SLOWING_TIME = 0.25        # s


# The model sees the road's edge right beside this lane: no lane there to change into by itself
EDGE_CLOSE = 4.3           # m from the car. Next lane without a shoulder: about 5.2, own lane with a wide one: about 4
EDGE_SURE = 0.5            # m, the model's own doubt about the edge
EDGE_TIME = 0.5            # s


def has_signal_start(CP) -> bool:
  """Cars with the option to start a lane change on the turn signal, without a push on the wheel."""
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


class EdgeWatch:
  """Is there no lane on the left or the right? Only where the edge stays close all along the next seconds of road, so an exit
  or a lane that opens ahead is not taken for one."""
  def __init__(self):
    self.seen = [0, 0]

  def update(self, model, v_ego: float) -> None:
    reach = max(30.0, 2.5 * v_ego)
    for side in range(2):
      close = len(model.roadEdges) > side and len(model.roadEdgeStds) > side and model.roadEdgeStds[side] < EDGE_SURE
      if close:
        edge = model.roadEdges[side]
        near = [abs(y) for x, y in zip(edge.x, edge.y, strict=False) if 5.0 <= x <= reach]
        close = len(near) > 0 and max(near) < EDGE_CLOSE
      self.seen[side] = min(self.seen[side] + 1, round(EDGE_TIME / DT_MDL)) if close else 0

  def no_lane(self, direction) -> bool:
    side = {LaneChangeDirection.left: 0, LaneChangeDirection.right: 1}.get(direction)
    return side is not None and self.seen[side] >= round(EDGE_TIME / DT_MDL)


class DesireHelper:
  """Signal, then a push on the wheel toward the lane, starts a lane change.

  On a pre-AP Model S (`signal_start`) the driver can also switch on `start_on_signal`:
  a pull of the turn signal then starts the change by itself after `start_delay` seconds.
  A push on the wheel still starts it sooner. One pull starts one change: a signal that
  was on before steering started, came on during a change or is still on after one only
  waits for a push.

  Where the model sees the edge of the road right there (EdgeWatch), it waits for a push too.

  Those cars have no minimum speed. At low speed a push counts when the driver lets go
  again: a longer one is the driver steering a turn. A turn ends the lane change and uses
  up the signal. Slowing down, or a stop, means the change no longer starts by itself.
  While `signal_means_turn` (turn_helper.py) a signal starts no lane change.
  """
  def __init__(self, signal_start=False):
    self.signal_start = signal_start
    self.start_on_signal = False
    self.start_delay = 1.5
    self.signal = SignalPull()
    self.edges = EdgeWatch()
    self.starts_by_itself = False  # a pull is waiting for its delay
    self.signal_timer = 0.0
    self.push_time = 0.0
    self.push_valid = 0.0
    self.slowing_time = 0.0
    self.headings: deque[float] = deque(maxlen=round(TURN_HEADING_TIME / DT_MDL))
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

  def update(self, carstate, lateral_active, lane_change_prob, curvature=0.0, signal_means_turn=False):
    v_ego = carstate.vEgo
    one_blinker = signal_lit = carstate.leftBlinker != carstate.rightBlinker
    direction = self.get_lane_change_direction(carstate)
    new_pull = False
    if self.signal_start:
      self.signal.update(carstate.leftBlinker, carstate.rightBlinker)
      one_blinker = self.signal.direction != LaneChangeDirection.none
      signal_lit = self.signal.lit
      direction = self.signal.direction
      new_pull = self.signal.new
    below_lane_change_speed = v_ego < LANE_CHANGE_SPEED_MIN
    low_speed = self.signal_start and below_lane_change_speed
    stopped = self.signal_start and v_ego < STOPPED_SPEED
    turning = self._is_turning(curvature, v_ego) and low_speed
    if self.signal_start:
      below_lane_change_speed = signal_means_turn

    # only count steering presses that start after engaging, and not in a stop
    self.steering_pressed = lateral_active and carstate.steeringPressed and \
                            (self.steering_pressed or not (self.prev_steering_pressed or stopped))
    self.prev_steering_pressed = carstate.steeringPressed

    self.slowing_time = self.slowing_time + DT_MDL if low_speed and carstate.aEgo < SLOWING_ACCEL else 0.0
    slowing = self.slowing_time > SLOWING_TIME
    can_start = one_blinker and lateral_active and not (below_lane_change_speed or stopped or turning or slowing) and \
                self.lane_change_state != LaneChangeState.laneChangeStarting
    self._update_signal_start(carstate, new_pull, direction, can_start)

    if not lateral_active or self.lane_change_timer > LANE_CHANGE_TIME_MAX:
      self.lane_change_state = LaneChangeState.off
      self.lane_change_direction = LaneChangeDirection.none
      self.lane_change_timer = 0.0
    else:
      if self.lane_change_state == LaneChangeState.off and one_blinker and (new_pull or not self.prev_one_blinker) and not below_lane_change_speed:
        self.lane_change_state = LaneChangeState.preLaneChange
        self.lane_change_timer = 0.0
        # Initialize lane change direction to prevent UI alert flicker
        self.lane_change_direction = direction

      elif self.lane_change_state == LaneChangeState.preLaneChange:
        # Update lane change direction
        self.lane_change_direction = direction

        torque_applied = self.steering_pressed and \
                         ((carstate.steeringTorque > 0 and self.lane_change_direction == LaneChangeDirection.left) or
                          (carstate.steeringTorque < 0 and self.lane_change_direction == LaneChangeDirection.right))
        torque_applied = self._push_counts(torque_applied, low_speed, stopped)

        blindspot_detected = ((carstate.leftBlindspot and self.lane_change_direction == LaneChangeDirection.left) or
                              (carstate.rightBlindspot and self.lane_change_direction == LaneChangeDirection.right))

        if not one_blinker or below_lane_change_speed or turning:
          self.lane_change_state = LaneChangeState.off
          self.lane_change_direction = LaneChangeDirection.none
          self.lane_change_timer = 0.0
        elif (torque_applied or self._delay_over()) and signal_lit and not blindspot_detected:
          self.lane_change_state = LaneChangeState.laneChangeStarting
          self.starts_by_itself = False
          self.lane_change_timer = 0.0

      elif self.lane_change_state == LaneChangeState.laneChangeStarting:
        self.lane_change_timer += DT_MDL

        if (lane_change_prob < 0.02 and self.lane_change_timer >= LANE_CHANGE_START_TIME) or turning or stopped:
          self.lane_change_timer = 0.0
          if one_blinker and not turning:
            self.lane_change_state = LaneChangeState.preLaneChange
            self.lane_change_direction = direction
          else:
            self.lane_change_state = LaneChangeState.off
            self.lane_change_direction = LaneChangeDirection.none

    self.prev_one_blinker = one_blinker and lateral_active and not (self.signal_start and signal_means_turn)

    self.desire = log.Desire.none
    if self.lane_change_state == LaneChangeState.laneChangeStarting:
      if self.lane_change_direction == LaneChangeDirection.left:
        self.desire = log.Desire.laneChangeLeft
      elif self.lane_change_direction == LaneChangeDirection.right:
        self.desire = log.Desire.laneChangeRight

  def _update_signal_start(self, carstate, new_pull, direction, can_start):
    self.signal_timer += DT_MDL
    steering_against = self.steering_pressed and ((carstate.steeringTorque < 0 and direction == LaneChangeDirection.left) or
                                                  (carstate.steeringTorque > 0 and direction == LaneChangeDirection.right))
    if not can_start or not self.start_on_signal or steering_against or self.edges.no_lane(direction):
      self.starts_by_itself = False
    elif new_pull:
      self.starts_by_itself = True
      self.signal_timer = 0.0

  def _is_turning(self, curvature, v_ego):
    self.headings.append(curvature * v_ego * DT_MDL)
    return abs(curvature) > TURN_CURVATURE or abs(sum(self.headings)) > TURN_HEADING

  def _push_counts(self, pushing, low_speed, stopped):
    """Right away at speed. At low speed once let go, so that steering a turn is not a push."""
    let_go = not pushing and 0.0 < self.push_time <= PUSH_TIME_MAX
    self.push_time = self.push_time + DT_MDL if pushing else 0.0
    # the signal may be dark between two flashes just then
    self.push_valid = SIGNAL_FLASH_GAP if let_go and low_speed else max(0.0, self.push_valid - DT_MDL)
    return not stopped and (self.push_valid > 0.0 if low_speed else pushing)

  def _delay_over(self):
    return self.starts_by_itself and self.signal_timer > self.start_delay - DT_MDL / 2
