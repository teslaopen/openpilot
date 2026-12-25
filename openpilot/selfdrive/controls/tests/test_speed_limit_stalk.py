"""A tap of the stalk while cruise goes by a speed limit: what the car, its MAX and the held speed do.

Real car interface (CAN in, stalk frames out), real planner and real hold, on a simple car. Not a real car."""
import numpy as np
import pytest

from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.tests.test_max_speed import DOWN, RealCar, UP
from opendbc.car.tesla.preap.tests.test_regen_drop import ENABLED, IDLE
from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.tests.test_speed_limit_following import ASSIST, Messages
from openpilot.selfdrive.controls.tests.test_stalk_following_calm import MPH, inputs, model_and_radar, preap_params
from openpilot.selfdrive.speedlimit.hold import Hold
from openpilot.selfdrive.speedlimit.matcher import Status
from openpilot.selfdrive.speedlimit.speedlimitd import driver_now


class CarState(dict):
  alive = {"carState": True}


def drive(monkeypatch, limit, seconds, v0=60, levers=(), assist=True):
  """limit(t): mph or None. levers: (at, lever, seconds). Per 0.01 s: speed, set speed, MAX and the held or known limit, in mph."""
  with OpenpilotPrefix():
    Params().put_bool(ASSIST, assist, block=True)
    c, planner, hold = RealCar(monkeypatch, mph=v0), LongitudinalPlanner(preap_params(), init_v=v0 * MPH), Hold()
    c.pull_twice()
    v, a, shown, out = float(v0), 0.0, 0.0, []
    for i in range(round(seconds * 100)):
      t = i / 100
      if i % 50 == 0:
        now = limit(t)
        status, speed = hold.update(Status.known if now else Status.noLimit, (now or 0) * MPH, assist, 0.0, driver_now(CarState(carState=c.CS)))
        shown = speed / MPH
      if i % 5 == 0:
        planner.update(Messages(inputs(*model_and_radar(v * MPH, 0, 0, present=False), v * MPH, a, v_max=c.CS.preapDriverMaxSpeed), speed))
      lever = next((x for at, x, long in levers if at <= t < at + long), IDLE)
      c.speed = v
      c.step(accel=float(planner.output_a_target), lever=lever)
      target = float(np.clip(0.3 * (c.set_speed - v), -1.2, 0.65)) if c.cruise == ENABLED else -1.0
      a += (target - a) * 0.01 / 0.7
      v = max(v + a / MPH * 0.01, 0.0)
      out.append((v, c.set_speed, c.max_units, shown))
    return np.array(out).T


@pytest.fixture(params=[0, 1], ids=["cars_own_5", "only_1"])
def full_push(request, monkeypatch):
  """What a full push counts for, with the NAPStalkPush setting at 0 and 1."""
  monkeypatch.setattr(NAPConf, "stalk_push", property(lambda s: request.param))
  return 1 if request.param else 5


def test_taps_while_held(monkeypatch, full_push):
  taps = ((60, UP, 0.12), (90, UP, 0.12), (90.12, 4, 0.12), (120, DOWN, 0.12))
  v, car, top, held = drive(monkeypatch, lambda t: 25 if t < 40 else None, 150, levers=taps)
  for at, speed, maximum in ((59, 25, 60), (89, 26, 61), (119, 26 + full_push, 61 + full_push), (149, 25 + full_push, 60 + full_push)):
    i = at * 100
    assert held[i] == pytest.approx(speed, abs=0.05) and top[i] == pytest.approx(maximum, abs=0.05), (at, held[i], top[i])
    assert abs(v[i] - speed) < 1.6 and abs(car[i] - speed) <= 2, (at, v[i], car[i])  # the number on the screen is what the car does
  assert v[4500:9000].max() < 28 and v[4500:].max() < 33     # never on its way to MAX


def test_a_known_limit_takes_the_car_back(monkeypatch, full_push):
  """No jump to MAX there either. A push of 5 is undone in seconds; one single mph too much isn't worth a step to the planner."""
  v, car, top, limit = drive(monkeypatch, lambda t: 45, 120, levers=((60, UP, 0.12), (60.12, 4, 0.12), (90, DOWN, 0.12), (90.12, 8, 0.12)))
  assert set(limit[100:].round(3)) == {45.0} and top[7000] == pytest.approx(60 + full_push, abs=0.05) and top[-1] == pytest.approx(60, abs=0.05)
  assert v[5000:].max() < 50 and v[5000:].min() > 39.5
  for i in (7500, -1):
    assert abs(car[i] - 45) <= 1 and abs(v[i] - 45) < 1.6


def test_with_the_assist_off_a_tap_is_the_drivers_maximum_as_before(monkeypatch):
  v, car, top, _ = drive(monkeypatch, lambda t: 25, 60, v0=50, levers=((20, UP, 0.12),), assist=False)
  assert top[-1] == pytest.approx(51, abs=0.05) and car[-1] == 51 and abs(v[-1] - 51) < 1
