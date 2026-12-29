"""When may the driving model slow a car that follows by stepping stock cruise?

Stalk following has no brakes, so the model's own speed plan is not used in
general: only while it plans to (nearly) stop, e.g. for a red light or a stop
sign with nobody ahead. Then its request may slow the car, never speed it up.
Curves are left out on purpose. The driver still has to finish the stop.

Without brakes every second counts, so this starts gently at the first sign and
gets serious only once the plan has lasted.
"""
import numpy as np

from openpilot.common.filter_simple import FirstOrderFilter
from openpilot.common.realtime import DT_MDL

STOP_SPEED = 1.0  # m/s, planned speed that counts as stopping
# Regen needs a long run-up, so also act on a plan that does not reach zero
# within the model's 10 s yet, but loses most of the car's speed.
SLOW_FRACTION = 0.4
SLOW_SPEED_MAX = 10.0  # m/s
# The planned stop comes and goes frame to frame: about 0.2 s of it to start
# slowing, up to about 0.8 s without it to let go.
FILTER_TIME = 0.5
ON, OFF = 0.32, 0.2
# A camera-only stop has nothing to confirm it, so for its first 1.5 s only
# step the set speed down: below stalk_acc.py's REGEN_DROP_ACCEL, which would
# cancel cruise and leave the car slowing until the driver acts.
UNSURE_TIME = 1.3
UNSURE_ACCEL_MIN = -1.4
WHERE_TIME = 0.25  # so half a second of plan, as long as it has always been, before BRAKE NOW can sound for it
# The model plans 10 s ahead. From 60 mph a driver's stop takes longer than that, so its
# beginning is all there is to see: much slower at the end of the plan, and braking there.
# Cruise is tapped down for that, no more, and not for long unless the stop itself shows.
FIRST_SIGN_FRACTION = 0.75
FIRST_SIGN_DECEL = 1.0        # m/s^2 at the end of the plan
FIRST_SIGN_LAST_S = 2.0       # which is this much of it
FIRST_SIGN_SPEED = 13.0       # m/s, below 29 mph the plan reaches the stop itself
FIRST_SIGN_ACCEL = -0.5       # what cruise gives
FIRST_SIGN_TIME = 4.0         # s, costs 4 mph if it was nothing
FIRST_SIGN_AGAIN = 10.0       # s without a sign before the next one counts
FIRST_SIGN_CURVE = 1.0        # m/s^2 to the side: it slows for a curve


def plans_to_stop(v_ego: float, speeds) -> bool:
  return len(speeds) > 0 and min(speeds) < max(STOP_SPEED, min(SLOW_FRACTION * v_ego, SLOW_SPEED_MAX))


def begins_to_stop(v_ego: float, speeds, times, yaw_rates) -> bool:
  """The plan ends before the car stands, but goes there."""
  if v_ego < FIRST_SIGN_SPEED or len(speeds) < 2 or not len(speeds) == len(times) == len(yaw_rates):
    return False
  v, t = np.asarray(speeds), np.asarray(times)
  i = min(int(np.searchsorted(t, t[-1] - FIRST_SIGN_LAST_S)), len(t) - 2)
  slowing = (v[i] - v[-1]) / max(t[-1] - t[i], 0.1)
  return bool(v[-1] < FIRST_SIGN_FRACTION * v_ego and slowing > FIRST_SIGN_DECEL and np.max(np.abs(v * np.asarray(yaw_rates))) < FIRST_SIGN_CURVE)


class ModelStop:
  def __init__(self, dt=DT_MDL):
    self.filter = FirstOrderFilter(0.0, FILTER_TIME, dt)
    self.sign_filter = FirstOrderFilter(0.0, FILTER_TIME, dt)
    self.dt = dt
    self.active = False
    self.now = False    # the newest plan stops, active stays on a little longer
    self.where = False  # and where may be believed: that decides about the brake alarm
    self.active_time = 0.0
    self.first_sign = False
    self.sign_time = 0.0
    self.no_sign_time = FIRST_SIGN_AGAIN

  def reset(self):
    self.filter.x = self.sign_filter.x = 0.0
    self.active = self.now = self.where = self.first_sign = False
    self.active_time = 0.0

  def update_first_sign(self, sign: bool, light: bool = False) -> bool:
    """sign: begins_to_stop() with no car seen ahead. light: the map has a traffic light there, so it isn't about nothing."""
    x = self.sign_filter.update(float(sign or self.active))
    seen = x > ON or (self.first_sign and x > OFF)
    self.no_sign_time = 0.0 if seen else self.no_sign_time + self.dt
    if self.active or light or self.no_sign_time >= FIRST_SIGN_AGAIN:
      self.sign_time = 0.0
    elif seen:
      self.sign_time += self.dt
    self.first_sign = seen and self.sign_time < FIRST_SIGN_TIME
    return self.first_sign and not self.active

  def update(self, v_ego: float, speeds) -> bool:
    self.now = plans_to_stop(v_ego, speeds)
    x = self.filter.update(float(self.now))
    self.active = x > ON or (self.active and x > OFF)
    self.active_time = self.active_time + self.dt if self.active else 0.0
    self.where = self.now and self.active_time > WHERE_TIME
    return self.active

  def accel(self, desired_accel: float) -> float:
    """The model's request while a stop is planned, and at least a gentle one: it means to roll on and brake later."""
    a = min(desired_accel, FIRST_SIGN_ACCEL if self.now else 0.0)
    return max(a, UNSURE_ACCEL_MIN) if self.active_time < UNSURE_TIME else a
