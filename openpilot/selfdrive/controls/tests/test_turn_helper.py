"""Turns steered by the car on a pre-AP Model S: off by default, on a push only, the driver wins at once."""
import random
from types import SimpleNamespace

import pytest

from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.realtime import DT_CTRL, DT_MDL
from openpilot.selfdrive.controls.lib.desire_helper import DesireHelper
from openpilot.selfdrive.controls.lib.turn_helper import RESUME_TIME, TURN_BEGIN_TIME, TurnHelper, TurnTakeover
from openpilot.selfdrive.controls.tests.test_preap_gears import SM, _controls

Desire, TurnState, LaneChangeState = log.Desire, log.TurnState, log.LaneChangeState
TURNS, LANE_CHANGES = {Desire.turnLeft, Desire.turnRight}, {Desire.laneChangeLeft, Desire.laneChangeRight}


class Car:
  """TurnHelper and DesireHelper wired as in modeld."""
  def __init__(self, enabled=True, on_signal=False):
    self.TH, self.DH = TurnHelper(), DesireHelper(signal_start=True)
    self.TH.enabled, self.DH.start_on_signal = enabled, on_signal
    self.desires, self.forgot = set(), 0

  def step(self, seconds=DT_MDL, mph=12, signal='', push='', brake=False, active=True, curvature=0.0, turn_prob=1.0, lane_prob=1.0):
    CS = SimpleNamespace(vEgo=mph * CV.MPH_TO_MS, aEgo=0.0, leftBlinker=signal in ('left', 'hazard'), rightBlinker=signal in ('right', 'hazard'),
                         steeringPressed=bool(push), steeringTorque={'left': 2.0, 'right': -2.0}.get(push, 0.0),
                         preapDriverBrake=brake, leftBlindspot=False, rightBlindspot=False)
    for _ in range(max(1, round(seconds / DT_MDL))):
      self.TH.update(CS, active, turn_prob, curvature, self.DH.lane_change_state == LaneChangeState.laneChangeStarting)
      self.forgot += self.TH.ended
      self.DH.update(CS, active, lane_prob, curvature, self.TH.owns_signal)
      self.desires.add(self.desire)
    return self

  @property
  def desire(self):
    return self.TH.desire if self.TH.state == TurnState.turning else self.DH.desire

  def nudge(self, side, **kw):
    return self.step(0.4, signal=side, push=side, **kw).step(0.1, signal=side, **kw)


def turning(side='right', **kw):
  c = Car(**kw).step(1, signal=side).nudge(side)
  assert c.desire == getattr(Desire, 'turnLeft' if side == 'left' else 'turnRight')
  return c


def test_off_is_the_same_as_without_it():
  rng = random.Random(0)
  for on_signal in (False, True):
    with_it, without = Car(enabled=False, on_signal=on_signal), DesireHelper(signal_start=True)
    without.start_on_signal = on_signal
    starts = 0
    for _ in range(4000):
      kw = {'mph': rng.choice((0, 3, 8, 14, 19, 22, 40)), 'signal': rng.choice(('', 'left', 'left', 'right')),
                'push': rng.choice(('', '', '', 'left', 'right')), 'active': rng.random() > 0.03,
                'curvature': rng.choice((0.0, 0.0, 0.1)), 'lane_prob': rng.choice((1.0, 1.0, 0.0))}
      CS = SimpleNamespace(vEgo=kw['mph'] * CV.MPH_TO_MS, aEgo=0.0, leftBlinker=kw['signal'] == 'left', rightBlinker=kw['signal'] == 'right',
                           steeringPressed=bool(kw['push']), steeringTorque={'left': 2.0, 'right': -2.0}.get(kw['push'], 0.0),
                           leftBlindspot=False, rightBlindspot=False)
      for _ in range(rng.randint(1, 20)):
        with_it.step(**kw)
        without.update(CS, kw['active'], kw['lane_prob'], kw['curvature'])
        assert with_it.TH.state == TurnState.off and not with_it.TH.ended
        assert (with_it.desire, with_it.DH.lane_change_state, with_it.DH.lane_change_direction, with_it.DH.starts_by_itself) == \
               (without.desire, without.lane_change_state, without.lane_change_direction, without.starts_by_itself)
        starts += without.desire != Desire.none
    assert starts > 100


@pytest.mark.parametrize("side", ("left", "right"))
def test_signal_then_push_asks_for_a_turn(side):
  c = turning(side)
  assert not c.desires & LANE_CHANGES


@pytest.mark.parametrize("on_signal", (False, True))
def test_never_without_a_push(on_signal):
  c = Car(on_signal=on_signal).step(20, signal='right')
  assert c.TH.state == TurnState.waiting and c.desires == {Desire.none}


def test_never_from_a_stop():
  c = Car().step(1, signal='right').step(3, mph=0, signal='right').nudge('right', mph=0)
  c.step(5, mph=0, signal='right').step(3, mph=10, signal='right')
  assert c.desires == {Desire.none}
  # a push that began in the stop does not count either, a new one once the car rolls does
  c.step(0.5, mph=0, signal='right', push='right').step(0.4, mph=6, signal='right', push='right').step(1, mph=6, signal='right')
  assert c.desires == {Desire.none}
  assert c.nudge('right', mph=6).desire == Desire.turnRight


def test_a_long_push_or_one_the_other_way_is_the_driver_steering():
  c = Car().step(1, signal='right').step(3, signal='right', push='right').step(1, signal='right')
  c.step(0.4, signal='right', push='left').step(1, signal='right')
  assert c.desires == {Desire.none}


def test_one_signal_never_starts_both():
  # a turn first: no lane change on the same signal, also not above 20 mph
  c = turning('right', on_signal=True).step(1, signal='right', turn_prob=0.0)
  assert c.TH.state == TurnState.off
  c.step(10, mph=30, signal='right').nudge('right', mph=30)
  assert not c.desires & LANE_CHANGES
  # a new pull is a new signal
  assert c.step(1, mph=30).step(1, mph=30, signal='right').step(0.4, mph=30, signal='right', push='right').desire == Desire.laneChangeRight
  # a lane change first: slowing down with the signal still on starts no turn
  c = Car().step(1, mph=30, signal='left').step(0.4, mph=30, signal='left', push='left')
  assert c.desire == Desire.laneChangeLeft
  c.step(2, mph=18, signal='left').step(2, mph=12, signal='left', lane_prob=0.0).nudge('left')
  assert not c.desires & TURNS
  assert c.step(1).step(1, signal='left').nudge('left').desire == Desire.turnLeft


def test_above_20_mph_a_signal_is_a_lane_change():
  c = Car().step(1, mph=30, signal='left').step(0.4, mph=30, signal='left', push='left')
  assert c.desire == Desire.laneChangeLeft and not c.desires & TURNS
  # speeding up with the signal on: the push then starts a lane change again
  c = Car().step(1, mph=15, signal='left').step(1, mph=30, signal='left').step(0.4, mph=30, signal='left', push='left')
  assert c.desire == Desire.laneChangeLeft


@pytest.mark.parametrize("how", ({'push': 'left'}, {'push': 'right'}, {'brake': True}, {'active': False}, {'mph': 0}))
def test_driver_ends_the_turn_in_one_step(how):
  c = turning('right')
  c.step(signal='right', **how)
  assert c.TH.state == TurnState.off and c.forgot == 1
  c.step(5, signal='right').nudge('right')  # and it does not come back on that signal
  assert c.desire == Desire.none


def test_signal_off_calls_off_a_turn_that_has_not_begun():
  c = turning('right').step(0.7)
  assert c.TH.state == TurnState.off and c.forgot == 1
  assert turning('right').step(0.7, signal='left').forgot == 1


def test_a_turn_ends_by_itself():
  # the model is done
  assert turning().step(1, signal='right', turn_prob=0.0).forgot == 1
  # the model never began
  c = turning().step(TURN_BEGIN_TIME - 0.5, signal='right')
  assert c.TH.state == TurnState.turning and c.step(1, signal='right').forgot == 1
  # around the corner and straight again. The lever has sprung back by then.
  c = turning().step(3, signal='right', curvature=0.08)
  assert c.TH.state == TurnState.turning
  assert c.step(1.0, curvature=0.08).TH.state == TurnState.turning and c.step(0.1).forgot == 1
  # it never goes round in circles
  assert turning().step(8, signal='right', curvature=0.08).forgot == 1


def test_hazard_lights_ask_for_nothing():
  assert Car().step(1, signal='hazard').step(0.4, signal='hazard', push='right').step(2, signal='hazard').desires == {Desire.none}


def test_takeover_pauses_at_once_and_resumes_only_when_let_go_and_straight():
  CS = lambda pressed=False, brake=False: SimpleNamespace(steeringPressed=pressed, preapDriverBrake=brake)  # noqa: E731
  for kw in ({'pressed': True}, {'brake': True}):
    t = TurnTakeover()
    assert not t.update(True, True, CS(), 0.1)
    assert t.update(True, True, CS(**kw), 0.1)
    assert all(t.update(True, False, CS(), 0.1) for _ in range(1000))       # let go in the corner
    assert all(t.update(True, False, CS(**kw), 0.0) for _ in range(1000))   # straight, still holding
    n = round(RESUME_TIME / DT_CTRL)
    states = [t.update(True, False, CS(), 0.0) for _ in range(n + 1)]
    assert all(states[:n - 1]) and not states[-1]
  # outside a turn a push or the brake never pauses steering
  t = TurnTakeover()
  assert not any(t.update(True, False, CS(pressed=True, brake=True), 0.1) for _ in range(100))


def test_controlsd_lets_go_in_the_same_cycle():
  from opendbc.car.structs import car
  controls = _controls()
  controls.sm = SM(list(controls.sm.data) if hasattr(controls.sm, 'data') else list(controls.sm))
  sm = controls.sm
  sm['selfdriveState'] = log.SelfdriveState.new_message(enabled=True, active=True)
  sm['vehicleParameters'] = log.VehicleParameters.new_message(stiffnessFactor=1.0, steerRatio=15.0)

  def step(state, wheel=90.0, **kw):
    sm['carState'] = car.CarState.new_message(gearShifter='drive', vEgo=5.0, steeringAngleDeg=wheel, **kw)
    sm['modelV2'] = log.ModelDataV2.new_message()
    sm['modelV2'].meta.turnState = state
    sm['modelV2'].action.desiredCurvature = -0.1
    return controls.state_control()[0]

  for driver in ({'steeringPressed': True}, {'preapDriverBrake': True}):
    assert step('off', **driver).latActive  # not in a turn: as always
    assert step('turning').latActive
    CC = step('turning', **driver)
    assert not CC.latActive and CC.preapTurnPaused
    assert abs(step('off').actuators.steeringAngleDeg - 90.0) < 1.0  # follows the wheel meanwhile
    for _ in range(round(RESUME_TIME / DT_CTRL) + 2):
      CC = step('off', wheel=0.0)
    assert CC.latActive and not CC.preapTurnPaused
