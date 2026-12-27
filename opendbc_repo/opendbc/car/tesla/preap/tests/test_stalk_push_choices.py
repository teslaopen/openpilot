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
  nap_params.STALK_PUSH_HELD,
  # by speed
  nap_params.STALK_PUSH_FAST,
  # calm traffic: the panda does not know that ceiling
  nap_params.STALK_PUSH_CALM,
  # pass
  nap_params.STALK_PUSH_PASS,
)


# --- slow and go ---


@SOME_HABITS
def test_held_push_down_slows_and_then_holds(monkeypatch, habits):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=45, habits=habits)
  c.engage(60)
  c.push(DOWN5, 2.5)
  released, fastest_brake = c.speed, min(r[4] - q[4] for q, r in zip(c.log, c.log[1:], strict=False)) * 44.7
  assert released < 44
  assert c.says == "slowing"
  if habits.needs_idle:
    assert fastest_brake < -1.0 and c.cruise == STANDBY
  c.clear()
  c.accel = 0.6                                       # the planner would love to go back to 60
  c.step(frames=20)
  assert c.says == "holding"
  c.step(frames=1500)
  assert c.cruise == ENABLED and c.CS.cruiseState.enabled
  assert max(speeds(c)) < released + 0.6
  assert max(r[3] for r in c.log[300:]) <= round(released)
  assert round(c.maximum) <= round(released) and round(c.earlier) == 60
  # and back
  c.accel = None
  c.clear()
  c.push(UP5, 1.0)
  assert round(c.maximum) == 60 and c.earlier == 0 and c.says == "toMax"
  c.step(frames=3500)
  assert c.speed == pytest.approx(60, abs=1.5) and max(r[3] for r in c.log) <= 60


def test_the_car_that_sets_cruise_again_is_remembered(monkeypatch):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=50, habits=Habits(needs_idle=False))
  c.engage()
  c.push(DOWN5, 3)
  c.step(frames=300)
  assert c.CI.CC.stalk_acc.push_follow.fight
  c.clear()
  c.push(DOWN5, 3)
  assert CANCEL not in [x for _, x in c.sent]
  assert min(r[3] for r in c.log) <= 40 or STANDBY in [r[2] for r in c.log]
  released = c.speed
  c.step(frames=1000)
  assert c.cruise == ENABLED and c.speed < released + 0.6


def test_lever_still_down_after_the_brake_does_not_bring_cruise_back(monkeypatch):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=50, habits=SIMPLE)
  c.engage()
  c.push(DOWN5, 1.5)
  c.brake = True
  c.step(DOWN5, 50)
  c.brake = False
  c.clear()
  c.step(DOWN5, 100)
  c.step(frames=500)
  assert not c.sent and c.cruise == STANDBY


def test_released_too_slow_for_cruise(monkeypatch):
  for units, speed in (("MPH", 24), ("KPH", 38)):
    c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=speed, units=units, habits=SIMPLE)
    c.engage()
    c.push(DOWN5, 3.5)
    assert c.speed < c.lowest and c.says == "tooSlow"
    c.accel = 0.5
    c.clear()
    c.step(frames=300)
    assert c.cruise == STANDBY and UP not in [x for _, x in c.sent] and c.says == "tooSlow"
    assert speeds(c)[-1] < speeds(c)[0]                 # it does not speed up
    c.accel = None                                      # the driver's foot takes it on, cruise takes over there
    c.pedal = 20.0
    while c.speed < speed - 2:
      c.step()
    c.pedal = 0.0
    c.step(frames=500)
    assert c.cruise == ENABLED and c.speed == pytest.approx(speed - 2, abs=1.5) and c.says == "none"


def test_the_foot_takes_the_held_speed_with_it(monkeypatch):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=45, habits=SIMPLE)
  c.engage(60)
  c.push(DOWN5, 2.5)
  c.step(frames=200)
  for speed, expected, back in ((50, 50, 60), (66, 60, 0)):
    c.pedal = 20.0
    while c.speed < speed:
      c.step()
    c.pedal = 0.0
    c.step(frames=300)
    assert round(c.maximum) == pytest.approx(expected, abs=1) and round(c.earlier) == back
    assert c.cruise == ENABLED


def test_weak_regen_is_said_and_the_brake_alarm_still_comes(monkeypatch):
  weak = Habits(needs_idle=True, same_counter=True, regen=0.1)
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=50, habits=weak)
  c.engage()
  c.push(DOWN5, 1.5)
  assert c.says == "slowing"
  c.step(DOWN5, 100)
  assert c.says == "weak" and not c.CS.preapBrakeNow
  c.accel = -2.5                                        # now something is ahead
  c.step(DOWN5, 100)
  assert c.CS.preapBrakeNow
  c.step(frames=300)
  assert c.CS.preapBrakeNow and c.cruise == STANDBY     # released: no cruise while more slowing is wanted


def test_a_car_ahead_keeps_cruise_off_or_low_after_the_push(monkeypatch):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=50, habits=SIMPLE)
  c.engage()
  c.push(DOWN5, 1.5)
  c.accel = -0.9
  c.step(frames=200)
  assert c.cruise == STANDBY and UP not in [x for _, x in c.sent]
  c.accel = 0.0
  c.step(frames=200)
  assert c.cruise == ENABLED
  c.clear()
  c.push(UP5, 1.0)                                      # back to the maximum, but the planner says no
  c.accel = -0.4
  c.step(frames=300)
  assert UP not in [x for _, x in c.sent] and round(c.maximum) == 50


def test_a_short_push_is_one_mph(monkeypatch):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_HELD, mph=43)
  c.engage()
  c.push(DOWN5, 0.4)
  c.step(frames=300)
  assert round(c.maximum) == 42 and abs(c.set_speed - 42) <= 1 and c.earlier == 0


# --- by speed ---


@pytest.mark.parametrize("units, slow, fast", [("MPH", 30, 45), ("KPH", 50, 72)])
def test_by_speed(monkeypatch, units, slow, fast):
  for speed, goes in ((slow, False), (fast, True)):
    c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_FAST, mph=speed, units=units, habits=SIMPLE)
    c.engage()
    speed = round(c.maximum)
    c.push(DOWN5, 0.3)
    assert (c.says == "slowing") == goes                # at once
    c.step(DOWN5, 100)
    assert (STANDBY in [r[2] for r in c.log]) == goes
    c.step(frames=300)
    assert c.cruise == ENABLED and (c.earlier > 0) == goes
    assert goes or round(c.maximum) == speed - 1
    held = c.speed
    c.push(UP5, 0.3)
    c.step(frames=100)
    assert round(c.maximum) == speed
    assert not goes or held < speed - 2


# --- match traffic ---


@SOME_HABITS
def test_match_traffic(monkeypatch, habits):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_MATCH, mph=33, habits=habits)
  c.engage(60)
  c.accel = 0.0                                         # behind traffic at 33
  c.push(DOWN5, 0.3)
  now = c.speed
  assert c.says == "matched" and round(c.earlier) == 60 and round(c.maximum) == pytest.approx(now, abs=1.1)
  c.accel = 0.6                                         # traffic is gone
  c.step(frames=1200)
  assert c.speed < now + 1.2 and c.set_speed <= round(c.maximum) and c.speed > now - 1.5
  c.accel = None
  c.push(UP5, 0.3)
  assert c.says == "toMax" and round(c.maximum) == 60 and c.earlier == 0
  c.step(frames=3500)
  assert c.speed == pytest.approx(60, abs=1.5)


def test_match_traffic_twice_and_at_the_maximum(monkeypatch):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_MATCH, mph=40, habits=SIMPLE)
  c.engage(60)
  c.push(DOWN5, 0.3)
  c.step(frames=300)
  c.accel = -0.5
  c.step(frames=600)
  c.accel = 0.0
  now = c.speed
  c.push(DOWN5, 0.3)
  c.step(frames=300)
  assert now < 38 and round(c.maximum) == pytest.approx(now, abs=1.1) and c.speed < now and round(c.earlier) == 60


# --- calm traffic ---


@SOME_HABITS
def test_calm_traffic(monkeypatch, habits):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_CALM, mph=45, habits=habits)
  c.engage()
  c.push(DOWN5, 0.3)
  assert c.CS.preapStalkPush.calm and c.says == "calmOn" and round(c.maximum) == 35 and round(c.earlier) == 45
  c.step(frames=2000)
  assert c.speed == pytest.approx(35, abs=1.5) and c.cruise == ENABLED
  c.push(DOWN, 0.2)                                     # clicks go on from there
  assert round(c.maximum) == 34
  c.step(frames=200)
  c.push(UP5, 0.3)
  assert not c.CS.preapStalkPush.calm and c.says == "calmOff" and round(c.maximum) == 45 and c.earlier == 0
  c.step(frames=2500)
  assert c.speed == pytest.approx(45, abs=1.5)


def test_calm_traffic_outlasts_a_stop_and_ends_in_park_or_with_the_other_one(monkeypatch):
  from opendbc.car.tesla.preap.nap_conf import NAPConf
  other = [False]
  monkeypatch.setattr(NAPConf, "traffic", property(lambda s: other[0]))
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_CALM, mph=30, habits=SIMPLE)
  c.engage()
  c.push(DOWN5, 0.3)
  c.step(frames=100)
  tune = c.CI.CC.stalk_acc.tune_wanted
  assert tune.up_strength == 0.8 and tune.jerk_up == 0.2 and tune.up_soon == 0.7
  c.brake = True
  c.step(frames=300)
  c.brake = False
  c.step(CANCEL, 20)
  c.v = 25 * c.unit
  c.engage()
  assert c.CS.preapStalkPush.calm
  other[0] = True
  c.step(frames=120)
  assert not c.CS.preapStalkPush.calm and c.CI.CC.stalk_acc.tune_wanted.up_strength == 1.0
  c.push(DOWN5, 0.3)                                    # and the other way round it is on again, the screen switches TRAFFIC off
  c.step(frames=120)
  assert c.CS.preapStalkPush.calm
  c.gear = 1
  c.step(frames=10)
  assert not c.CS.preapStalkPush.calm


# --- gap ---


def test_following_distance(monkeypatch):
  from opendbc.car.tesla.preap.nap_conf import NAPConf
  gap = [5]

  def step(self, by):
    gap[0] = nap_params.clamp_follow_gap(gap[0] + by)
    return gap[0]
  monkeypatch.setattr(NAPConf, "step_follow_gap", step)
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_GAP, mph=42)
  c.engage()
  for lever, seconds, expected, says in ((UP5, 0.3, 4, "gapCloser"), (UP5, 2, 3, "gapCloser"), (UP5, 0.3, 2, "gapCloser"), (UP5, 0.3, 1, "gapCloser"),
                                         (UP5, 0.3, 1, "gapCloser"), (DOWN5, 0.3, 2, "gapFarther")):
    c.push(lever, seconds)
    assert gap[0] == expected == c.CS.preapStalkPush.gap and c.says == (says if seconds < 1 else "aboveMax")
    c.step(frames=300)
    assert round(c.maximum) == 42 and abs(c.set_speed - 42) <= 1
  assert [nap_params.clamp_follow_gap(x) for x in (0, 1, 7, 8, None, "x", float("inf"))] == [1, 1, 7, 7, 5, 5, 5]


def test_a_push_goes_under_two_seconds_only_after_the_warning(monkeypatch):
  from opendbc.car.tesla.preap import nap_conf
  if not nap_conf._PARAMS_AVAILABLE:
    pytest.skip("needs openpilot's Params")
  params, conf, K = nap_conf._params, nap_conf.NAPConf(), nap_params.NAPParamKeys

  class AtOnce:  # the car code doesn't wait for a write
    get, get_bool = params.get, params.get_bool

    @staticmethod
    def put(key, value):
      params.put(key, value, block=True)
  monkeypatch.setattr(nap_conf, "_params", AtOnce)
  try:
    for accepted, steps in ((False, [1, 1, 2]), (True, [0, -1, 0])):
      params.put_bool(K.SHORT_GAP_ACCEPTED, accepted, block=True)
      params.put(K.FOLLOW_DISTANCE, 1, block=True)
      seen = []
      for way in (-1, -1, 1):
        seen.append(conf.step_follow_gap(way))
        assert params.get(K.FOLLOW_DISTANCE) == seen[-1] and conf.short_gap == (seen[-1] < 1)
      assert seen == steps
    params.put(K.FOLLOW_DISTANCE, -4, block=True)
    assert conf.step_follow_gap(-1) == -4 and conf.short_gap
    params.put_bool(K.SHORT_GAP_ACCEPTED, False, block=True)  # as from a copy of the settings
    assert not conf.short_gap and conf.step_follow_gap(1) == 2
  finally:
    for key in (K.FOLLOW_DISTANCE, K.SHORT_GAP_ACCEPTED):
      params.remove(key)


# --- ramp ---


@SOME_HABITS
def test_ramp(monkeypatch, habits):
  for lever, step in ((UP5, 1), (DOWN5, -1)):
    c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_RAMP, mph=45, habits=habits)
    c.engage()
    seen = []
    c.push(lever, 0.1)
    for _ in range(30):
      c.step(lever, 10)
      seen.append(round(c.maximum))
    steps = [abs(b - a) for a, b in zip(seen, seen[1:], strict=False)]
    assert max(steps) <= 1 and sum(steps[15:]) > sum(steps[:15]) + 1 and c.says in ("ramping", "aboveMax")
    end = round(c.maximum)
    assert 9 <= (end - 45) * step <= 13
    c.step(frames=1500)
    assert round(c.maximum) == end                      # not one more after the release
    assert abs(c.set_speed - end) <= 1 and c.speed == pytest.approx(end, abs=1.5)


# --- pass and return ---


@SOME_HABITS
def test_pass_and_return(monkeypatch, habits):
  c = PushCar(monkeypatch, choice=nap_params.STALK_PUSH_PASS, mph=43, habits=habits)
  c.engage()
  c.push(UP5, 2.5)
  assert c.says in ("passing", "aboveMax") and c.speed > 43.8 and round(c.maximum) == 43
  c.step(frames=20)
  assert c.says == "passOver"
  c.step(frames=900)
  assert abs(c.set_speed - 43) <= 1 and c.speed == pytest.approx(43, abs=1.3) and round(c.maximum) == 43
  c.push(DOWN5, 2)
  assert c.says == "slowing"
  held = c.speed
  c.step(frames=1000)
  assert c.cruise == ENABLED and c.speed < held + 0.6 and round(c.maximum) <= round(held) and c.earlier == 0
