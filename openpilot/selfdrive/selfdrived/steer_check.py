"""Is the car doing what steering asks for? (NAPSteerCheck, pre-AP Model S)

The steering unit can stop obeying without reporting a fault. Its "inhibited" state is
normal on this car while nothing steers, so that alone says nothing. What counts is the
wheel: it stays away from every angle it was sent to lately, although nobody holds it.
"""
import math
from collections import deque

MIN_SPEED = 5.0          # m/s
LAT_ACCEL = 0.4          # m/s^2: this much less or more than asked for is not normal lag
ANGLE_MIN, ANGLE_MAX = 2.0, 6.0  # degrees at the steering wheel
CURVATURE_TO_WHEEL = math.degrees(1.0) * 15.0 * 2.96  # steering ratio, wheelbase
SETTLE_S = 0.5           # after steering came on
HANDS_S = 1.0            # after the driver let go
LAG_S = 0.5              # the wheel may be anywhere that it was sent to in this time
WRONG_S = 0.5
RIGHT_AGAIN = 3.0        # the time runs back this much faster
HOLD_S = 1.0             # never on for shorter than this

# EPAS_eacErrorCode, as the driver would say it. The rest has no meaning to a driver.
REASONS = {1: "too slow", 2: "too fast", 3: "hands on the wheel", 4: "temporary fault", 5: "angle refused", 6: "angle refused", 7: "angle refused",
           8: "angle refused", 9: "angle refused", 10: "motor force", 11: "force at the wheel", 12: "low steering assist", 13: "sensors differ",
           14: "parking brake"}


def allowed_error(v_ego: float) -> float:
  return min(ANGLE_MAX, max(ANGLE_MIN, LAT_ACCEL / max(v_ego, 1.0) ** 2 * CURVATURE_TO_WHEEL))


class SteerCheck:
  def __init__(self, dt: float):
    self.dt = dt
    self.sent: deque[float] = deque(maxlen=round(LAG_S / dt))
    self.reset()

  def reset(self):
    self.active_s = self.wrong_s = self.hold_s = 0.0
    self.free_s = HANDS_S
    self.side = 0
    self.sent.clear()

  def update(self, active: bool, commanded: float, actual: float, hands: bool, v_ego: float) -> bool:
    """One control frame. True: the driver has to steer, the car does not."""
    if not active:
      self.reset()
      return False
    self.active_s += self.dt
    self.free_s = 0.0 if hands else self.free_s + self.dt
    self.hold_s = max(0.0, self.hold_s - self.dt)
    self.sent.append(commanded)
    low, high = min(self.sent) - actual, max(self.sent) - actual
    error = low if low > 0 else -high if high < 0 else 0.0
    side = 1 if low > 0 else -1
    watch = self.active_s > SETTLE_S and self.free_s >= HANDS_S and v_ego > MIN_SPEED
    if watch and error > allowed_error(v_ego) and self.side in (0, side):
      self.side = side
      self.wrong_s = min(self.wrong_s + self.dt, WRONG_S + self.dt)
    else:
      self.wrong_s = max(0.0, self.wrong_s - RIGHT_AGAIN * self.dt)
      if self.wrong_s == 0.0:
        self.side = 0
    if self.wrong_s >= WRONG_S:
      self.hold_s = HOLD_S
    return self.hold_s > 0.0
