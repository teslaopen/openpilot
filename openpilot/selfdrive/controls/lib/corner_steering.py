"""Corner steering: the comma's motion sensor says how much the car really turns, and the steering request makes up for it.

openpilot turns a wanted curve into a steering wheel angle with a model of the car: steering ratio, tires, wheel offset. Where that
model is off by some percent, every corner is missed by that share, to the inside or to the outside, whatever line is aimed for.
paramsd learns the same numbers, but needs many minutes of bends. This compares two curves in every corner: the one that the wheel's
own angle should give, and the one that the sensor feels. It needs a corner or two for each drive, and starts over with the next.

Off by default, behind a warning (Settings, Developer). While it is off it only measures, and says so in the log. It goes before all
limits of the car's own steering code and of the panda, and changes the wheel's request by 15% at most.
"""
import math

from openpilot.common.params import Params
from openpilot.common.realtime import DT_CTRL
from openpilot.common.swaglog import cloudlog
from opendbc.car.tesla.preap.nap_params import NAPParamKeys

STEP = 5                    # frames of controlsd: 20 Hz, as often as the sensor
DT = STEP * DT_CTRL
SMOOTH_S = 0.3              # s, on both curves alike
SPEED_NONE, SPEED_FULL = 5.0, 7.0  # m/s. Slower, the wheel goes far beyond what the car model is made for
CORNER = 0.6                # m/s^2 to the side, less is a straight road
MOST = 2.6                  # m/s^2. Beyond it tires begin to slip more, which is not the car's ratio
STEADY = 1.5                # m/s^3. While the wheel moves fast the car is still on its way
ODD = 0.35                  # a car that turns this much more or less than it should slides, or the sensor is wrong: nothing to learn
REMEMBER_S = 60.0           # s of corners
DOUBT_RATIO, DOUBT_OFFSET = 3.0, 1.0  # what the first corner has to outweigh
ENOUGH = 6.0                # s of corners before it says a number in the log
MAX_CHANGE = 0.15
PER_SECOND = 0.03           # how fast the correction may move
STALE_S = 1.0
LOG_EVERY_S = 60.0


def read_corner_steering(params: Params) -> bool:
  try:
    return params.get_bool(NAPParamKeys.CORNER_STEERING)
  except Exception:
    cloudlog.exception("reading the corner steering setting failed, it is off")
    return False


class CornerSteering:
  def __init__(self):
    self.on = False
    self.scale = 1.0          # what the wanted curvature is multiplied with
    self.turns = 1.0          # how much the car turns, 1.0 is as much as it should
    self.corner_s = 0.0
    self._frame = 0
    self._since_sensor = math.inf
    self._since_log = 0.0
    self._expected = self._felt = 0.0
    self._sums = [0.0] * 5    # weight, x, y, xx, xy of the corners so far

  def update(self, sensor_new: bool, sensor_ok: bool, yaw_rate: float, wheel_curvature: float, v_ego: float, wanted: float) -> float:
    """At 100 Hz. Curvatures and yaw rate: right is positive. Returns the curvature to ask the wheel for."""
    self._frame += 1
    self._since_sensor = 0.0 if sensor_new and sensor_ok else self._since_sensor + DT_CTRL
    fresh = self._since_sensor < STALE_S
    if not all(math.isfinite(x) for x in (yaw_rate, wheel_curvature, v_ego)):
      fresh = False
    elif self._frame % STEP == 0 and fresh:
      self._learn(yaw_rate * v_ego, wheel_curvature * v_ego ** 2, v_ego)

    # without the sensor, or switched off, it goes back to nothing just as gently
    target = 1.0 / self.turns if self.on and fresh else 1.0
    target = min(max(target, 1.0 - MAX_CHANGE), 1.0 + MAX_CHANGE)
    step = PER_SECOND * DT_CTRL
    self.scale += min(max(target - self.scale, -step), step)
    if abs(self.scale - 1.0) < 1e-9 or not math.isfinite(v_ego):
      return wanted
    share = min(max((v_ego - SPEED_NONE) / (SPEED_FULL - SPEED_NONE), 0.0), 1.0)
    return wanted * (1.0 + (self.scale - 1.0) * share)

  def _learn(self, felt: float, expected: float, v_ego: float):
    """Both as acceleration to the side. A line through the points: its slope is the ratio, where it crosses is the wheel's offset or
    a banked road, which is not for this to correct."""
    before = self._expected
    k = 1.0 - math.exp(-DT / SMOOTH_S)
    self._expected += k * (expected - self._expected)
    self._felt += k * (felt - self._felt)
    x, y = self._expected, self._felt
    if v_ego < SPEED_FULL or abs(x) > MOST or abs(x - before) / DT > STEADY:
      return
    corner = abs(x) > CORNER
    if corner and abs(y / x - 1.0) > ODD:
      return
    # straight road says where zero is, but there is far more of it
    weight, keep = (DT, math.exp(-DT / REMEMBER_S)) if corner else (DT * 0.1, 1.0 - 0.1 * DT / REMEMBER_S)
    self._sums = [s * keep + weight * p for s, p in zip(self._sums, (1.0, x, y, x * x, x * y), strict=True)]
    self.corner_s += DT if corner else 0.0

    n, sx, sy, sxx, sxy = self._sums
    n, sxx, sxy = n + DOUBT_OFFSET, sxx + DOUBT_RATIO, sxy + DOUBT_RATIO  # as if it had been seen turning as it should
    det = n * sxx - sx * sx
    if det > 1e-6:
      self.turns = min(max((n * sxy - sx * sy) / det, 1.0 - 2 * MAX_CHANGE), 1.0 + 2 * MAX_CHANGE)

    self._since_log += DT
    if self._since_log > LOG_EVERY_S and self.corner_s > ENOUGH:
      self._since_log = 0.0
      cloudlog.warning(f"corner steering {'on' if self.on else 'off'}: the car turns {self.turns:.3f} of what its wheel says, " +
                       f"{self.corner_s:.0f} s of corners, request times {self.scale:.3f}")
