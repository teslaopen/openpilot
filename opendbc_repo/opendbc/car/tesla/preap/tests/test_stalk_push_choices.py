"""The experimental NAPStalkPush choices, on the simulated car of push_rig.py with each habit it may have."""
import os
import random

import pytest

from opendbc.car.tesla.preap import nap_params
from opendbc.car.tesla.preap.nap_params import STALK_PUSH_CHOICES, STALK_PUSH_FREE, STALK_PUSH_ONE, stalk_push_in_force
from opendbc.car.tesla.preap.tests.push_rig import ALL_HABITS, CANCEL, DOWN, DOWN5, ENABLED, IDLE, STANDBY, UP, UP5, Habits, PushCar

EXPERIMENTAL = [x for x in STALK_PUSH_CHOICES if x not in STALK_PUSH_FREE]
SIMPLE = Habits(needs_idle=True, same_counter=True)    # a held lever does nothing more
SOME_HABITS = pytest.mark.parametrize("habits", ALL_HABITS[::3], ids=lambda h: f"snap{h.snap:d}-idle{h.needs_idle:d}-repeat{h.repeat_s}-same{h.same_counter:d}")


def speeds(c):
  return [r[4] for r in c.log]


def test_only_with_the_warning_accepted():
  assert [stalk_push_in_force(x, STALK_PUSH_ONE) for x in range(9)] == [0] + [1] * 8
  assert [stalk_push_in_force(x, x) for x in STALK_PUSH_CHOICES] == list(STALK_PUSH_CHOICES)
  assert stalk_push_in_force(0, 5) == 0 and stalk_push_in_force(1, 5) == 1 and stalk_push_in_force(5, 0) == 1


@pytest.mark.parametrize("choice", EXPERIMENTAL)
@pytest.mark.parametrize("lever, seconds", [(UP5, 0.3), (DOWN5, 0.3), (UP5, 2), (DOWN5, 2)])
def test_brake_wins_and_cruise_stays_off(monkeypatch, choice, lever, seconds):
  c = PushCar(monkeypatch, choice=choice, mph=50, habits=ALL_HABITS[(choice * 7 + lever) % len(ALL_HABITS)])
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


@pytest.mark.parametrize("choice", EXPERIMENTAL)
@pytest.mark.parametrize("lever", [UP5, DOWN5])
def test_stalk_away_and_double_pull_as_always(monkeypatch, choice, lever):
  c = PushCar(monkeypatch, choice=choice, mph=45, habits=ALL_HABITS[(choice * 5 + lever) % len(ALL_HABITS)])
  c.engage(60)
  c.push(lever, 1.2)
  c.step(CANCEL, 20)
  c.step(frames=60)
  assert not c.CS.cruiseState.enabled and c.CS.preapDriverMaxSpeed == 0 and c.earlier == 0
  c.clear()
  c.step(frames=300)
  assert not c.sent and c.cruise == STANDBY
  c.engage()
  assert round(c.maximum) == pytest.approx(min(c.speed, 35 if c.CS.preapStalkPush.calm else 99), abs=2.2)


@pytest.mark.parametrize("choice", EXPERIMENTAL)
def test_a_down_push_never_speeds_up_and_no_step_goes_past_the_maximum(monkeypatch, choice):
  for lever in (DOWN5, UP5):
    c = PushCar(monkeypatch, choice=choice, mph=45, habits=SIMPLE)
    c.engage()
    before = c.speed
    c.push(lever, 1.5)
    c.accel = 0.6 if lever == DOWN5 else None           # the planner would love to go
    c.step(frames=600)
    assert max(speeds(c)) < before + (1.0 if lever == DOWN5 else 8.0)
    assert c.set_speed <= round(c.maximum) and c.speed < c.maximum + 1.2


@pytest.mark.parametrize("choice", EXPERIMENTAL)
def test_a_lost_lever_frame_ends_a_held_action(monkeypatch, choice):
  gone = [False]
  c = PushCar(monkeypatch, choice=choice, mph=50, habits=SIMPLE, lose=lambda: gone[0])
  c.engage(60)
  c.push(DOWN5, 1.5)
  gone[0] = True
  c.step(DOWN5, 60)
  push = c.CI.CS.engagement.push
  assert not push.slowing and push.gesture.over
  counted = push.gesture.count
  gone[0] = False
  c.step(DOWN5, 100)
  assert not push.slowing and push.gesture.count == counted   # not before the lever has been idle
  c.step(frames=300)
  assert c.cruise == ENABLED


@pytest.mark.parametrize("choice", EXPERIMENTAL)
def test_small_clicks_are_the_same_with_every_choice(monkeypatch, choice):
  for lever, step in ((UP, 1), (DOWN, -1)):
    c = PushCar(monkeypatch, choice=choice, mph=40)
    c.engage()
    c.push(lever, 0.2)
    c.step(frames=250)
    assert round(c.maximum) == 40 + step and abs(c.set_speed - 40 - step) <= 1
    c.push(lever, 1.8)
    assert round(c.maximum) in ((40 + 6, 40 + 7) if step > 0 else (40 - 6, 40 - 7))


@pytest.mark.parametrize("choice", EXPERIMENTAL)
def test_no_speeding_up_while_following_wants_to_slow(monkeypatch, choice):
  c = PushCar(monkeypatch, choice=choice, mph=45, habits=SIMPLE)
  c.engage(60)
  c.accel = -0.8                                        # a slower car ahead
  c.push(UP5, 2.5)                                      # held on, whatever the choice
  c.step(frames=200)
  assert UP not in [x for _, x in c.sent]
  assert c.speed < 45.5 and max(speeds(c)) < 48


def clock(seed):
  """We look at the same frames a little earlier or later than the panda."""
  rng = random.Random(seed)
  return lambda: rng.uniform(-0.004, 0.004)


@pytest.mark.parametrize("lever", [UP, DOWN])
@pytest.mark.parametrize("seconds", [0.5, 0.6, 0.8, 0.9])
def test_let_go_just_when_a_click_counts_on(monkeypatch, lever, seconds):
  """The panda counts the same clicks, however often."""
  c = PushCar(monkeypatch, choice=1, mph=40, late=clock(1))
  c.engage(50)
  c.accel = 0.0
  for _ in range(6):
    c.push(lever, seconds)
    c.step(frames=40)
  assert c.panda.get_tesla_preap_driver_max_set() == c.CI.CS.engagement.driver_max_units


@pytest.mark.parametrize("choice", EXPERIMENTAL)
@pytest.mark.parametrize("seconds", [0.7, 0.8])
def test_let_go_just_when_a_held_push_begins(monkeypatch, choice, seconds):
  """Whether it was held long enough: the panda never holds the maximum lower than we do."""
  for seed in range(4):
    c = PushCar(monkeypatch, choice=choice, mph=45, late=clock(seed))
    c.engage(60)                                        # behind a slower car
    c.accel = 0.0
    for lever in (DOWN5, UP5, DOWN5):
      c.push(lever, seconds)
      for _ in range(150):
        c.step()
        assert c.panda.get_tesla_preap_driver_max_set() >= c.CI.CS.engagement.driver_max_units - 1.01


@pytest.mark.parametrize("choice", EXPERIMENTAL)
@pytest.mark.parametrize("seed", range(int(os.environ.get("SEEDS", 3))))
def test_random_drives(monkeypatch, choice, seed):
  """Pushes, holds, feet and lost stalk frames at random, against the real panda code."""
  rng = random.Random(seed * 100 + choice)
  loss = rng.choice((0, 0.1, 0.3))
  lossy = [False]
  c = PushCar(monkeypatch, choice=choice, mph=rng.uniform(25, 60), habits=rng.choice(ALL_HABITS), lose=lambda: lossy[0] and rng.random() < loss,
              late=clock(seed))
  c.engage()
  lossy[0] = True
  most, plan = c.maximum, []
  for _ in range(2500):
    if not plan:
      short, long = rng.randint(5, 60), rng.randint(70, 300)
      small, full = rng.choice(((UP, UP5), (DOWN, DOWN5)))
      plan = rng.choice(([(IDLE, long)], [(small, rng.choice((short, long))), (IDLE, short)],
                         [(small, rng.randint(1, 15)), (full, rng.choice((short, long))), (small, rng.randint(1, 15)), (IDLE, long)],
                         [(small, rng.randint(1, 15)), (full, rng.choice((short, long))), (small, rng.randint(1, 15)), (IDLE, long)],
                         [("brake", short), (IDLE, long)], [("gas", long), (IDLE, long)]))
      c.accel = rng.choice((None, None, None, -0.3, 0.4, -1.2))
    what, left = plan[0]
    plan[0:1] = [(what, left - 1)] if left > 1 else []
    c.brake, c.pedal = what == "brake", 20.0 if what == "gas" else 0.0
    before, cruise, sent, refused = c.set_speed, c.cruise, len(c.sent), len(c.refused)
    c.step(what if isinstance(what, int) else IDLE)
    engagement = c.CI.CS.engagement
    slowing = engagement.push.slowing
    for _, x in c.sent[sent:]:
      assert x == CANCEL or not c.brake
      assert x != UP or not slowing
      if x == UP and cruise == ENABLED:
        assert c.set_speed <= max(c.maximum + 0.01, before)
    if engagement.driver_max_units is not None and engagement.enableLongControl:
      panda = c.panda.get_tesla_preap_driver_max_set()
      assert panda >= engagement.driver_max_units - 1.01
      # most: the driver's own maximum so far, and one more for each click since
      most = max(most, engagement.driver_max_units, engagement.push.return_max or 0.0)
      if engagement.push.gesture is not None and engagement.push.gesture.job is None:
        most += max(0.0, engagement.push.moved)
      if choice in WIDER or c.h.repeat_s:                # the car may count a held click faster than the panda
        assert panda <= most + 2.01                     # after a held push down the host holds less
      else:
        assert panda <= engagement.driver_max_units + 2.01
    # what the panda refuses is at most a step to a cruise that had just gone off, or that it has not seen move
    assert all(x in (UP, DOWN, DOWN5) for _, x in c.refused[refused:])
  assert len(c.refused) <= 5


WIDER = (
  # slow and go
  # by speed
  # calm traffic: the panda does not know that ceiling
  # pass
)


# --- slow and go ---


# --- by speed ---


# --- match traffic ---


# --- calm traffic ---


# --- gap ---


# --- ramp ---


# --- pass and return ---
