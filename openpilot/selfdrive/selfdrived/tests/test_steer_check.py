import numpy as np
import pytest

from openpilot.selfdrive.selfdrived.steer_check import CURVATURE_TO_WHEEL, LAG_S, REASONS, SETTLE_S, WRONG_S, SteerCheck

DT = 0.01


def drive(seconds, commanded, actual, v=25.0, hands=lambda t: False, active=lambda t: True, check=None):
  """When it warns, in seconds."""
  check = check or SteerCheck(DT)
  return [i * DT for i in range(int(seconds / DT)) if check.update(active(i * DT), commanded(i * DT), actual(i * DT), hands(i * DT), v)]


def test_wheel_stands_still_in_a_curve():
  warned = drive(6, lambda t: max(0.0, min(5.0, (t - 2) * 5)), lambda t: 0.0)
  assert warned and warned[0] < 2 + 0.4 + LAG_S + WRONG_S + 0.1
  assert np.allclose(np.diff(warned), DT)  # one warning, not many


def test_straight_ahead_says_nothing():
  assert not drive(30, lambda t: np.sin(t), lambda t: 0.0)


@pytest.mark.parametrize("lag", [0.1, 0.2, 0.3, 0.4])
@pytest.mark.parametrize("v", [8.0, 15.0, 30.0])
def test_normal_lag(lag, v):
  # from 3 m/s^2 on one side to 3 on the other in 1.2 s, back and forth, and a tenth of it missing
  top = 3.0 / v ** 2 * CURVATURE_TO_WHEEL
  def wave(t):
    x = t % 4
    return top * (min(1.0, x / 0.6 - 1.0) if x < 2 else max(-1.0, 1.0 - (x - 2) / 0.6))
  assert not drive(20, wave, lambda t: 0.9 * wave(max(0.0, t - lag)), v=v)


def test_a_steady_offset_is_not_it():
  assert not drive(20, lambda t: 10.0 + np.sin(t), lambda t: 8.3 + np.sin(t - 0.2), v=30.0)


def test_the_driver_holds_the_wheel():
  assert not drive(6, lambda t: 10.0, lambda t: 0.0, hands=lambda t: True)
  warned = drive(8, lambda t: 10.0, lambda t: 0.0, hands=lambda t: t < 3)
  assert warned and warned[0] >= 3 + 1.0 + WRONG_S - 0.02  # a second to come back by itself


def test_after_steering_came_on_and_slow():
  assert drive(3, lambda t: 10.0, lambda t: 0.0)[0] >= SETTLE_S + WRONG_S - 0.02
  assert not drive(10, lambda t: 60.0, lambda t: 0.0, v=4.0)


def test_off_forgets():
  check = SteerCheck(DT)
  assert drive(2, lambda t: 10.0, lambda t: 0.0, check=check)
  assert not check.update(False, 10.0, 0.0, False, 25.0)
  assert not drive(0.9, lambda t: 10.0, lambda t: 0.0, check=check)


def test_it_ends_when_the_wheel_follows_again():
  warned = drive(10, lambda t: 10.0, lambda t: 0.0 if t < 3 else 10.0)
  assert warned and warned[-1] < 4.6


def test_the_reasons_fit():
  assert all(len("The Car Isn't Steering: " + reason) <= 45 for reason in REASONS.values())
