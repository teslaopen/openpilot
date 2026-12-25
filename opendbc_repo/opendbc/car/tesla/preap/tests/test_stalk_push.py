"""NAPStalkPush: a held click keeps stepping by 1, a full push counts as 1, and the car's own 5 mph jump is taken back.

Nobody has measured what the car does with a lever that is held, or with our frame in the
middle of it. So everything here has to hold for each habit it may have (push_rig.Habits).
"""
import math
import random

import pytest

from opendbc.car.tesla.preap.nap_params import DEFAULTS, NAPParamKeys, STALK_PUSH_OFF, STALK_PUSH_ONE, clamp_stalk_push
from opendbc.car.tesla.preap.tests.push_rig import ALL_HABITS, CANCEL, DOWN, DOWN5, ENABLED, IDLE, STANDBY, UP, UP5, PushCar

ON = (STALK_PUSH_ONE,)
NAME = lambda h: f"snap{h.snap:d}-idle{h.needs_idle:d}-repeat{h.repeat_s}-same{h.same_counter:d}"  # noqa: E731
EACH_HABIT = pytest.mark.parametrize("habits", ALL_HABITS, ids=NAME)
SOME_HABITS = pytest.mark.parametrize("habits", ALL_HABITS[::4], ids=NAME)  # each value of each habit at least once


def speeds(c):
  return [r[4] for r in c.log]


@EACH_HABIT
@pytest.mark.parametrize("mph", [22, 27.4, 33])
def test_a_full_push_is_one_mph(monkeypatch, habits, mph):
  for lever, step in ((UP5, 1), (DOWN5, -1)):
    c = PushCar(monkeypatch, mph=mph, habits=habits)
    c.engage()
    start = c.set_speed, round(c.maximum), c.speed
    c.push(lever, 0.25)
    c.step(frames=20)
    assert str(c.CS.preapStalkPush.shown) == ("stepUp" if step > 0 else "stepDown")
    c.step(frames=250)
    assert str(c.CS.preapStalkPush.shown) == "none"
    assert round(c.maximum) == start[1] + step
    # at 22 mph the jump down switches the car's cruise off: it is set again at the speed the car then has
    assert c.cruise == ENABLED and abs(c.set_speed - (start[0] + step)) <= (2 if mph == 22 else 1)
    assert max(speeds(c)) < start[2] + 1.9 and min(speeds(c)) > start[2] - 2.8
    assert CANCEL not in [x for _, x in c.sent]


def test_how_fast_the_jump_is_gone(monkeypatch):
  """From the first frame of the push until the set speed is where one click belongs."""
  for mph in range(23, 36, 2):
    for lever, step, most in ((UP5, 1, 1.5), (DOWN5, -1, 1.9)):
      c = PushCar(monkeypatch, mph=mph)
      c.engage()
      goal = c.set_speed + step
      c.push(lever, 0.25)
      c.step(frames=300)
      done = next(i for i in range(len(c.log)) if i > 20 and c.log[i][3] == goal)
      assert done / 100 <= most, (mph, lever)


@EACH_HABIT
def test_held_click_keeps_stepping(monkeypatch, habits):
  for lever in (UP, DOWN):
    c = PushCar(monkeypatch, mph=40, habits=habits)
    c.engage()
    start = round(c.maximum)
    c.push(lever, 1.8)                                # 1, then at 0.5, 0.8, 1.1, 1.4 and 1.7 s
    counted = round(c.maximum)
    if lever == UP:
      assert counted - start in (5, 6)
    else:
      assert counted - start <= -5
    c.step(frames=900)
    assert round(c.maximum) == counted
    assert abs(c.set_speed - counted) <= 1
    assert max(r[3] for r in c.log[-300:]) <= counted
    assert c.speed == pytest.approx(counted, abs=1.1)


def test_held_click_down_ends_where_cruise_does(monkeypatch):
  for units, lowest in (("MPH", 18), ("KPH", 29)):
    c = PushCar(monkeypatch, mph=lowest + 6, units=units)
    c.engage()
    c.push(DOWN, 6)
    c.step(frames=600)
    assert c.cruise == ENABLED and c.set_speed == lowest and round(c.maximum) == lowest


@pytest.mark.parametrize("lever, seconds", [(UP, 2), (DOWN, 2), (UP5, 0.3), (DOWN5, 0.3), (UP5, 1.5), (DOWN5, 3)])
def test_brake_wins_and_cruise_stays_off(monkeypatch, lever, seconds):
  for habits in ALL_HABITS[::3]:
    c = PushCar(monkeypatch, mph=50, habits=habits)
    c.engage()
    c.push(lever, seconds / 2)
    c.brake = True
    c.clear()
    c.step(lever, max(5, round(seconds * 50)))
    assert c.cruise == STANDBY and not c.CS.preapCruiseDropped
    c.step(frames=30)
    c.brake = False
    c.step(frames=400)
    assert not [x for _, x in c.sent if x != CANCEL] and c.cruise == STANDBY
    assert c.CS.cruiseState.enabled                     # steering stays on, as always


@SOME_HABITS
def test_stalk_away_and_double_pull_as_always(monkeypatch, habits):
  for lever in (UP, DOWN, UP5, DOWN5):
    c = PushCar(monkeypatch, mph=45, habits=habits)
    c.engage(60)
    c.push(lever, 1.2)
    c.step(CANCEL, 20)
    c.step(frames=60)
    assert not c.CS.cruiseState.enabled and c.CS.preapDriverMaxSpeed == 0
    c.clear()
    c.step(frames=300)
    assert not c.sent and c.cruise == STANDBY
    c.engage()
    assert round(c.maximum) == pytest.approx(c.speed, abs=2.2)  # just set, still settling


def test_up_step_waits_for_the_car_ahead(monkeypatch):
  c = PushCar(monkeypatch, mph=45)
  c.engage(60)
  c.accel = -0.4
  c.push(DOWN5, 0.25)
  c.step(frames=300)
  assert UP not in [x for _, x in c.sent]


@pytest.mark.parametrize("seed", range(12))
def test_random_drives(monkeypatch, seed):
  """Pushes, holds, feet and lost stalk frames at random, against the real panda code."""
  rng = random.Random(seed)
  loss = rng.choice((0, 0.1, 0.3))
  lossy = [False]
  c = PushCar(monkeypatch, choice=rng.choice(ON), mph=rng.uniform(25, 60), habits=rng.choice(ALL_HABITS), units="MPH",
              lose=lambda: lossy[0] and rng.random() < loss)
  c.engage()
  lossy[0] = True
  plan = []
  for _ in range(2500):
    if not plan:
      short, long = rng.randint(5, 60), rng.randint(70, 300)
      small, full = rng.choice(((UP, UP5), (DOWN, DOWN5)))
      plan = rng.choice(([(IDLE, long)], [(small, rng.choice((short, long))), (IDLE, short)],
                         [(small, rng.randint(1, 15)), (full, rng.choice((short, long))), (small, rng.randint(1, 15)), (IDLE, long)],
                         [("brake", short), (IDLE, long)], [("gas", long), (IDLE, long)]))
      c.accel = rng.choice((None, None, None, -0.3, 0.4, -1.2))
    what, left = plan[0]
    plan[0:1] = [(what, left - 1)] if left > 1 else []
    c.brake, c.pedal = what == "brake", 20.0 if what == "gas" else 0.0
    before, cruise, sent, refused = c.set_speed, c.cruise, len(c.sent), len(c.refused)
    c.step(what if isinstance(what, int) else IDLE)
    engagement = c.CI.CS.engagement
    for _, x in c.sent[sent:]:
      assert x == CANCEL or not c.brake
      if x == UP and cruise == ENABLED:
        assert c.set_speed <= max(c.maximum + 0.01, before)
    if engagement.driver_max_units is not None and engagement.enableLongControl:
      panda = c.panda.get_tesla_preap_driver_max_set()
      assert abs(panda - engagement.driver_max_units) <= 1.01
    # what the panda refuses is at most a step to a cruise that had just gone off, or that it has not seen move
    assert all(x in (UP, DOWN) for _, x in c.refused[refused:])
  assert len(c.refused) <= 4


def test_setting(monkeypatch):
  assert DEFAULTS[NAPParamKeys.STALK_PUSH] == STALK_PUSH_ONE
  assert [clamp_stalk_push(x) for x in (0, 1, "0", None, "x", math.nan, 99, -1)] == [0, 1, 0, 1, 1, 1, 1, 1]
  for choice, param in ((STALK_PUSH_OFF, 40), (STALK_PUSH_ONE, 296)):
    c = PushCar(monkeypatch, choice=choice)
    assert c.CI.CP.safetyConfigs[0].safetyParam == param
    c.step()
    assert c.CI.CS.engagement.push.choice == choice
