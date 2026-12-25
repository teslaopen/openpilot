"""Changing the tune while driving: nothing jumps, and nothing that keeps the driver safe depends on it."""
import itertools
import random

import pytest

from opendbc.car.tesla.preap.cruise_tune import FROM_TEST_DRIVES, TUNE_LIMITS, CruiseTune, ease
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.stalk_acc import DECEL_5, DECEL_SET, DOWN_INTERVAL_FRAMES, REAL_DECEL, RES_ACCEL, StalkACC
from opendbc.car.tesla.preap.tests.test_speed_test_car import TestCar as SpeedTestCar

EXTREMES = [CruiseTune(**{n: TUNE_LIMITS[n][i] for n, i in zip(TUNE_LIMITS, ends, strict=True)})
            for ends in itertools.islice(itertools.product((0, 1), repeat=len(TUNE_LIMITS)), 0, None, 37)]


def step(acc, frame, accel, v, set_speed, max_speed=65.0, state="ENABLED", **kw):
  return acc.update(frame=frame, active=True, accel=accel, v_ego_units=v, set_speed_units=set_speed, max_speed_units=max_speed,
                    speed_units="MPH", di_cruise_state=state, gas_pressed=False, brake_pressed=False, **kw)


def drive(acc, accel, seconds, change=None, v=60.0, max_speed=65.0):
  """The car answers like stock cruise. change: (second, tune). Returns [(frame, button)], [acceleration]."""
  set_speed, a, taps, accels = round(v), 0.0, [], []
  for i in range(round(seconds * 100)):
    if change is not None and i == round(change[0] * 100):
      acc.follow_tune(change[1])
    button = step(acc, i, accel(i / 100), v, float(set_speed), max_speed, a_ego=a)
    if button is not None:
      taps.append((i, button))
      set_speed += {DECEL_SET: -1, DECEL_5: -5, RES_ACCEL: 1}[button]
      assert set_speed <= max_speed
    error = set_speed - v
    a += (max(-1.0, min(0.7, error * (0.5 if error > 0 else 0.2))) - a) * 0.01 / 0.9
    v += a * 0.01 / 0.44704
    accels.append(a)
  return taps, accels


def test_standard_values_change_nothing():
  acc = StalkACC()
  for accel in [x / 100 for x in range(-300, 1)]:
    assert acc._strength(accel) == 1.0 and acc._down_interval(accel) == DOWN_INTERVAL_FRAMES
  acc.follow_tune(CruiseTune.from_json("{}"))
  step(acc, 0, 0.0, 60.0, 60.0)
  assert acc.tune == acc.tune_wanted == CruiseTune()


def test_a_change_is_eased_in():
  now, wanted, n = CruiseTune(), CruiseTune(gain_down=0.16, jerk_up=0.6, up_strength=0.7), 0
  while now != wanted:
    new = ease(now, wanted, 0.1)
    for name in TUNE_LIMITS:
      assert abs(getattr(new, name) - getattr(now, name)) <= 0.02 * getattr(CruiseTune(), name) + 1e-9
    now, n = new, n + 1
  assert 40 < n < 70  # 0.1 s each


def test_no_step_because_of_a_change():
  # cruise holds its speed: whatever is changed, the set speed stays
  for tune in EXTREMES:
    taps, _ = drive(StalkACC(), lambda t: 0.0, 20, change=(5, tune))
    assert taps == []


@pytest.mark.parametrize("accel", (-0.5, 0.5))
def test_no_jump_in_the_middle_of_a_change_of_speed(accel):
  def most_jerk(tune):
    v, top = (60.0, 65.0) if accel < 0 else (35.0, 65.0)
    taps, a = drive(StalkACC(), lambda t: accel, 14, change=(6, tune), v=v, max_speed=top)
    frames = [f for f, _ in taps if f >= 600]
    assert all(b - x >= 30 for x, b in itertools.pairwise(frames))  # never a burst
    return max(abs(a[i + 50] - a[i]) / 0.5 for i in range(600, 1300))
  usual = max(abs(x) for x in (most_jerk(CruiseTune()),))
  for tune in EXTREMES:
    if not tune.five_down:
      assert most_jerk(tune) < usual + 0.45, tune


def test_warnings_and_the_hard_slowdown_do_not_depend_on_it():
  # the same drive, seen by the standard values and by others: same alarm, same cancel
  rng = random.Random(3)
  for tune in EXTREMES:
    a, b = StalkACC(), StalkACC(tune)
    accel, v, set_speed, state, seen = 0.0, 55.0, 55.0, "ENABLED", 0
    for i in range(6000):
      if i % 50 == 0:  # the set speed keeps moving, so no step counts as unanswered
        accel = rng.choice((0.3, 0.0, -0.3, -0.8, -1.2, -1.8, accel, accel))
        set_speed = max(18.0, min(65.0, set_speed + rng.choice((-1, 1))))
      v = max(5.0, min(70.0, v + rng.gauss(0, 0.02)))
      kw = {"a_ego": min(0.0, accel / 2), "stop_targets": ((max(5.0, 80.0 - (i % 2000) / 20), 10.0, 0.0, 0.0),)}
      for x in (a, b):
        step(x, i, accel, v, set_speed, state=state, **kw)
      out = [(x.brake_now, x.brake_soon, x.cancel_request, x.resume_request, x.regen_drop, x.slowing_for) for x in (a, b)]
      assert out[0] == out[1], (i, tune, out)
      seen |= a.brake_now | a.cancel_request << 1
      if a.cancel_request:
        state = "STANDBY"
      elif a.resume_request:
        state = "ENABLED"
    assert seen == 3


def test_a_real_slowdown_is_never_softer_or_later():
  for tune in EXTREMES:
    acc = StalkACC(tune)
    for accel in (REAL_DECEL[1], -0.8, -2.0):
      assert acc._strength(accel) >= 1.0 and acc._down_interval(accel) == DOWN_INTERVAL_FRAMES
      acc._update_a_ego(0.0)
      assert acc._desired_set(accel, 60.0, "MPH") <= StalkACC()._desired_set(accel, 60.0, "MPH") + 1e-9


def test_never_above_the_drivers_maximum():
  for tune in EXTREMES:
    taps, _ = drive(StalkACC(tune), lambda t: 0.8, 60, v=40.0, max_speed=60.0)  # drive() checks
    assert sum(1 for _, b in taps if b == RES_ACCEL) == 20


def test_from_the_test_drives():
  tune = CruiseTune.from_json(FROM_TEST_DRIVES)
  assert tune != CruiseTune() and all(TUNE_LIMITS[k][0] <= v <= TUNE_LIMITS[k][1] for k, v in FROM_TEST_DRIVES.items())
  # further down for the same slowdown, on a cruise that slows by less per mph
  assert StalkACC(tune)._desired_set(-0.5, 60.0, "MPH") < StalkACC()._desired_set(-0.5, 60.0, "MPH") - 0.5


def test_following_switched_off_takes_a_change_at_once():
  acc = StalkACC()
  acc.follow_tune(CruiseTune(gain_down=0.16))
  acc.reset()
  assert acc.tune == acc.tune_wanted == CruiseTune(gain_down=0.16)


def test_through_the_car(monkeypatch):
  """The real car interface: the setting changes while driving, and only the size and time of steps follow."""
  saved = {"tune": CruiseTune()}
  monkeypatch.setattr(NAPConf, "read_cruise_tune", lambda conf: saved["tune"])
  c = SpeedTestCar(monkeypatch)
  c.double_pull()
  c.drive(8)
  acc = c.CI.CC.stalk_acc
  c.sent.clear()
  saved["tune"] = CruiseTune(gain_down=0.16, up_strength=0.7)
  c.drive(0.6)
  assert acc.tune_wanted == saved["tune"] and acc.tune not in (CruiseTune(), saved["tune"])
  c.drive(8)
  assert acc.tune == saved["tune"] and c.sent == []  # at a steady speed no step goes out for it
  saved["tune"] = None  # can't be read: stays as it is
  c.drive(3)
  assert acc.tune == CruiseTune(gain_down=0.16, up_strength=0.7)
  c.drive(4, accel=-0.5)
  assert c.sent and set(c.sent) == {DECEL_SET} and c.CS.cruiseState.enabled
