from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.options import is_maverick
from openpilot.common.realtime import DT_MDL

LaneChangeState = log.LaneChangeState
LaneChangeDirection = log.LaneChangeDirection

LANE_CHANGE_SPEED_MIN = 20 * CV.MPH_TO_MS
LANE_CHANGE_TIME_MAX = 10.
LANE_CHANGE_START_TIME = 0.5

# A car's signal status may go dark between flashes (Ford reports the lever, which doesn't). Dark for longer than this
# means the signal is off. A change never starts while it reads dark.
SIGNAL_FLASH_GAP = 0.6

# The model sees the road's edge right beside this lane: no lane there to change into by itself
EDGE_CLOSE = 4.3           # m from the car. Next lane without a shoulder: about 5.2, own lane with a wide one: about 4
EDGE_SURE = 0.5            # m, the model's own doubt about the edge
EDGE_TIME = 0.5            # s


def has_signal_start(CP) -> bool:
  """Cars with the option to start a lane change on the turn signal, without a push on the wheel."""
  return is_maverick(CP)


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

  On the Maverick (`signal_start`) the driver can also switch on `start_on_signal`:
  a pull of the turn signal then starts the change by itself after `start_delay` seconds.
  A push on the wheel still starts it sooner. One pull starts one change: a signal that
  was on before steering started, came on during a change, came on below the minimum
  speed or is still on after a change only waits for a push.

  Where the model sees the edge of the road right there (EdgeWatch), it waits for a push too.
  A car in the blind spot, where the car reports one, holds every change back, and one that would start by itself then waits for a
  push also after that car is gone. Only a truck with Ford's blind spot radars reports one: the driver has to look.
  """
  def __init__(self, signal_start=False):
    self.signal_start = signal_start
    self.start_on_signal = False
    self.start_delay = 1.5
    self.signal = SignalPull()
    self.edges = EdgeWatch()
    self.starts_by_itself = False  # a pull is waiting for its delay
    self.signal_timer = 0.0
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

    # only count steering presses that start after engaging
    self.steering_pressed = lateral_active and carstate.steeringPressed and (self.steering_pressed or not self.prev_steering_pressed)
    self.prev_steering_pressed = carstate.steeringPressed

    can_start = one_blinker and lateral_active and not below_lane_change_speed and self.lane_change_state != LaneChangeState.laneChangeStarting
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

        blindspot_detected = ((carstate.leftBlindspot and self.lane_change_direction == LaneChangeDirection.left) or
                              (carstate.rightBlindspot and self.lane_change_direction == LaneChangeDirection.right))

        if not one_blinker or below_lane_change_speed:
          self.lane_change_state = LaneChangeState.off
          self.lane_change_direction = LaneChangeDirection.none
          self.lane_change_timer = 0.0
        elif (torque_applied or self._delay_over()) and signal_lit and not blindspot_detected:
          self.lane_change_state = LaneChangeState.laneChangeStarting
          self.starts_by_itself = False
          self.lane_change_timer = 0.0

      elif self.lane_change_state == LaneChangeState.laneChangeStarting:
        self.lane_change_timer += DT_MDL

        if lane_change_prob < 0.02 and self.lane_change_timer >= LANE_CHANGE_START_TIME:
          self.lane_change_timer = 0.0
          if one_blinker:
            self.lane_change_state = LaneChangeState.preLaneChange
            self.lane_change_direction = direction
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

  def _update_signal_start(self, carstate, new_pull, direction, can_start):
    self.signal_timer += DT_MDL
    steering_against = self.steering_pressed and ((carstate.steeringTorque < 0 and direction == LaneChangeDirection.left) or
                                                  (carstate.steeringTorque > 0 and direction == LaneChangeDirection.right))
    blindspot = (carstate.leftBlindspot and direction == LaneChangeDirection.left) or \
                (carstate.rightBlindspot and direction == LaneChangeDirection.right)
    if not can_start or not self.start_on_signal or steering_against or blindspot or self.edges.no_lane(direction):
      self.starts_by_itself = False
    elif new_pull:
      self.starts_by_itself = True
      self.signal_timer = 0.0

  def _delay_over(self):
    return self.starts_by_itself and self.signal_timer > self.start_delay - DT_MDL / 2
