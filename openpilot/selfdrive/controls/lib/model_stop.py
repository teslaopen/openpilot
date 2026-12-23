"""When may the driving model slow a car that follows by stepping stock cruise?

Stalk following has no brakes, so the model's own speed plan is not used in
general: only while it plans to (nearly) stop, e.g. for a red light or a stop
sign with nobody ahead. Then its request may slow the car, never speed it up.
Curves are left out on purpose. The driver still has to finish the stop.
"""
from openpilot.common.filter_simple import FirstOrderFilter
from openpilot.common.realtime import DT_MDL

STOP_SPEED = 1.0  # m/s, planned speed that counts as stopping
# Regen needs a long run-up, so also act on a plan that does not reach zero
# within the model's 10 s yet, but loses most of the car's speed.
SLOW_FRACTION = 0.4
SLOW_SPEED_MAX = 10.0  # m/s
# The planned stop comes and goes frame to frame: about 0.5 s of it to start
# slowing, about 0.8 s without it to let go.
FILTER_TIME = 0.5
ON, OFF = 0.6, 0.2
# A camera-only stop has nothing to confirm it, so for its first second only
# step the set speed down: below stalk_acc.py's REGEN_DROP_ACCEL, which would
# cancel cruise and leave the car slowing until the driver acts.
UNSURE_TIME = 1.0
UNSURE_ACCEL_MIN = -1.4


def plans_to_stop(v_ego: float, speeds) -> bool:
  return len(speeds) > 0 and min(speeds) < max(STOP_SPEED, min(SLOW_FRACTION * v_ego, SLOW_SPEED_MAX))


class ModelStop:
  def __init__(self, dt=DT_MDL):
    self.filter = FirstOrderFilter(0.0, FILTER_TIME, dt)
    self.dt = dt
    self.active = False
    self.active_time = 0.0

  def reset(self):
    self.filter.x = 0.0
    self.active = False
    self.active_time = 0.0

  def update(self, v_ego: float, speeds) -> bool:
    x = self.filter.update(float(plans_to_stop(v_ego, speeds)))
    self.active = x > ON or (self.active and x > OFF)
    self.active_time = self.active_time + self.dt if self.active else 0.0
    return self.active

  def accel(self, desired_accel: float) -> float:
    """The model's request while a stop is planned: slow down only."""
    a = min(desired_accel, 0.0)
    return max(a, UNSURE_ACCEL_MIN) if self.active_time < UNSURE_TIME else a
