"""Lane changes: signal and a push on the wheel everywhere, and the signal alone as an extra on the Maverick."""
import random

from opendbc.car.car_helpers import interfaces
from opendbc.car.structs import car
from opendbc.car.ford.values import CAR as FORD
from openpilot.cereal import log
from openpilot.common.options import DEFAULTS, OptionKeys, clamp_lane_change_delay
from openpilot.common.params import Params
from openpilot.common.realtime import DT_MDL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.desire_helper import DesireHelper, EdgeWatch, has_signal_start
from openpilot.selfdrive.selfdrived.events import ET, EVENTS, EventName

State, Direction, Desire = log.LaneChangeState, log.LaneChangeDirection, log.Desire
MPH = 0.44704
CHANGE_TIME = 4.0  # the pretend model needs this long for one change


class Drive:
  def __init__(self, on=True, delay=1.5, maverick=True):
    self.dh = DesireHelper(signal_start=maverick)
    self.dh.start_on_signal, self.dh.start_delay = on, delay
    self.t, self.starts, self.changing_since = 0.0, [], None

  def run(self, seconds, left=False, right=False, mph=60, active=True, torque=0.0, lane=True, **cs):
    """left / right: on, off, or a function of the time since this call. lane: the model goes along."""
    t0 = self.t
    while self.t - t0 < seconds - DT_MDL / 2:
      on = [s(self.t - t0) if callable(s) else s for s in (left, right)]
      CS = car.CarState.new_message(vEgo=mph * MPH, leftBlinker=on[0], rightBlinker=on[1],
                                    steeringTorque=torque, steeringPressed=abs(torque) > 1, **cs)
      changing = lane and self.changing_since is not None and self.t - self.changing_since < CHANGE_TIME
      before = self.dh.desire
      self.dh.update(CS, active, 0.9 if changing else 0.0)
      self.t += DT_MDL
      if self.dh.desire not in (before, Desire.none):  # modeld sends the model one pulse per rising edge
        self.starts.append((round(self.t - t0, 2), "left" if self.dh.desire == Desire.laneChangeLeft else "right"))
        self.changing_since = self.t
    return self

  @property
  def state(self):
    return self.dh.lane_change_state


def flashing(until=1e9, on=0.35, period=0.7):
  return lambda t: t < until and t % period < on


def road(left=8.0, right=8.0, std=0.1, far_right=None):
  """Edges in m from the car. far_right: the right one moves out from 25 m ahead on, as at an exit."""
  m = log.ModelDataV2.new_message()
  m.roadEdgeStds = [std, std]
  xs = [float(x) for x in range(0, 200, 5)]
  edges = m.init('roadEdges', 2)
  edges[0].x = edges[1].x = xs
  edges[0].y = [-left] * len(xs)
  edges[1].y = [right if far_right is None or x < 25 else far_right for x in xs]
  return m


class TestRoadEdge(OpenpilotTestCase):
  def drive(self, model, **kwargs):
    d = Drive(**kwargs).run(1)
    for _ in range(20):
      d.dh.edges.update(model, 60 * MPH)
    return d

  def test_no_lane_on_that_side_waits_for_a_push(self):
    for side, model in (("left", road(left=3.0)), ("right", road(right=3.8))):
      d = self.drive(model).run(6, **{side: True})
      assert d.state == State.preLaneChange and not d.starts and not d.dh.starts_by_itself
      d.run(1, torque=1.5 if side == "left" else -1.5, **{side: True})
      assert [s for _, s in d.starts] == [side]  # the driver decides
      other = "right" if side == "left" else "left"
      assert [s for _, s in self.drive(model).run(3, **{other: True}).starts] == [other]

  def test_a_lane_that_opens_later_does_not_start_it(self):
    d = self.drive(road(right=3.0)).run(1, right=True)
    for _ in range(20):
      d.dh.edges.update(road(), 60 * MPH)
    assert not d.run(5, right=True).starts

  def test_when_it_does_not_count(self):
    for model in (road(), road(right=5.2), road(right=3.0, std=0.8), road(right=3.5, far_right=8.0), log.ModelDataV2.new_message()):
      assert self.drive(model).run(3, right=True).starts, model
    watch = EdgeWatch()
    for i in range(100):  # seen now and then only
      watch.update(road(right=3.0) if i % 5 else road(), 27.0)
      assert not watch.no_lane(Direction.right)
    assert not watch.no_lane(Direction.none)


class TestBlindspot(OpenpilotTestCase):
  def test_holds_a_change_back_until_a_push(self):
    for side, spot, push in (("left", "leftBlindspot", 1.5), ("right", "rightBlindspot", -1.5)):
      for on in (True, False):
        d = Drive(on=on).run(1).run(4, **{side: True, spot: True})
        d.run(1, torque=push, **{side: True, spot: True})
        assert d.state == State.preLaneChange and not d.starts
        d.run(5, **{side: True})  # that car is gone: still the driver's move
        assert not d.starts and not d.dh.starts_by_itself
        assert [s for _, s in d.run(1, torque=push, **{side: True}).starts] == [side]

  def test_the_other_side_does_not_matter(self):
    assert [s for _, s in Drive().run(1).run(3, left=True, rightBlindspot=True).starts] == ["left"]


class TestSignalOnly(OpenpilotTestCase):
  def test_starts_after_the_delay_without_the_wheel(self):
    for side in ("left", "right"):
      d = Drive().run(1)
      d.run(1.45, **{side: True})
      assert d.state == State.preLaneChange and not d.starts
      d.run(0.3, **{side: True})
      assert d.state == State.laneChangeStarting and len(d.starts) == 1 and d.starts[0][1] == side

  def test_exact_delay(self):
    d = Drive().run(1).run(3, left=True)
    assert abs(d.starts[0][0] - 1.5) <= 2 * DT_MDL, d.starts

  def test_every_delay(self):
    for tenths in range(51):
      d = Drive(delay=tenths / 10).run(1).run(8, left=True)
      assert len(d.starts) == 1 and 0 <= d.starts[0][0] - tenths / 10 <= 2 * DT_MDL + 1e-6, (tenths, d.starts)

  def test_push_toward_the_lane_starts_it_sooner(self):
    d = Drive(delay=5.0).run(1).run(0.5, left=True).run(0.1, left=True, torque=2)
    assert len(d.starts) == 1
    d.run(60, left=True)
    assert len(d.starts) == 1  # and the pull is used up

  def test_light_tap_with_a_longer_wait_does_nothing(self):
    for signal in (lambda t: t < 2.1, flashing(until=2.1)):
      assert not Drive(delay=3.0).run(1).run(10, left=signal).starts

  def test_one_pull_is_one_change(self):
    d = Drive().run(1).run(60, left=True)  # lever left on for a minute
    assert len(d.starts) == 1 and d.state == State.preLaneChange and not d.dh.starts_by_itself
    d.run(1).run(60, left=True)            # off, then a new pull
    assert len(d.starts) == 2

  def test_no_second_try_when_the_model_does_not_go(self):
    d = Drive().run(1).run(60, left=True, lane=False)
    assert len(d.starts) == 1

  def test_status_that_goes_dark_between_flashes(self):
    for on, period in ((0.35, 0.7), (0.5, 1.0), (0.25, 0.5)):
      d = Drive().run(1).run(60, left=flashing(on=on, period=period))
      assert len(d.starts) == 1, (on, period, d.starts)
      assert 1.5 <= d.starts[0][0] <= 2.1, (on, period, d.starts)

  def test_light_tap_of_three_flashes(self):
    steady = Drive().run(1).run(10, left=lambda t: t < 2.1)
    dark_gaps = Drive().run(1).run(10, left=flashing(until=2.1))
    assert len(steady.starts) == len(dark_gaps.starts) == 1
    # The signal ends by itself during the change, so that cannot stop it
    assert Drive().run(1).run(3, left=lambda t: t < 2.1).state == State.laneChangeStarting

  def test_signal_off_in_time_cancels(self):
    for off in (0.1, 0.5, 1.0, 1.3, 1.45):
      for signal in (lambda t, off=off: t < off, flashing(until=off)):
        d = Drive().run(1).run(10, right=signal)
        assert not d.starts and d.state == State.off, off

  def test_wheel_against_the_signal_cancels(self):
    for side, torque in (("left", -2), ("right", 2)):
      d = Drive().run(1).run(1, **{side: True}).run(0.3, torque=torque, **{side: True})
      assert not d.dh.starts_by_itself
      d.run(30, **{side: True})  # still on: stays cancelled
      assert not d.starts
      assert len(d.run(0.3, torque=-torque, **{side: True}).starts) == 1  # a push toward the lane still works

  def test_steering_off_stops_it_before_and_during(self):
    before = Drive().run(1).run(1, left=True).run(0.1, left=True, active=False)
    assert before.state == State.off and before.dh.desire == Desire.none
    during = Drive().run(1).run(3, left=True).run(0.1, left=True, active=False)
    assert during.state == State.off and during.dh.desire == Desire.none
    for d, n in ((before, 0), (during, 1)):  # steering back on with the lever still on
      d.run(30, left=True)
      assert len(d.starts) == n

  def test_signal_already_on_when_steering_starts(self):
    d = Drive().run(5, left=True, active=False).run(30, left=True)
    assert not d.starts
    d = Drive().run(5, left=flashing(), active=False).run(30, left=flashing())
    assert not d.starts

  def test_other_side_starts_the_wait_again(self):
    d = Drive().run(1).run(1.2, left=True).run(3, right=True)
    assert len(d.starts) == 1 and d.starts[0][1] == "right" and d.starts[0][0] >= 1.45

  def test_pulls_during_a_change_do_not_queue(self):
    d = Drive().run(1).run(2, left=True).run(1).run(30, left=True)
    assert len(d.starts) == 1
    d = Drive().run(1).run(2, left=True).run(1).run(30, right=True)
    assert len(d.starts) == 1

  def test_hazard_lights(self):
    assert not Drive().run(1).run(30, left=True, right=True).starts
    assert not Drive().run(1).run(30, left=flashing(), right=flashing()).starts
    assert not Drive().run(1).run(1, left=True).run(5, left=True, right=True).run(30, left=True).starts
    assert not Drive().run(1).run(5, left=True, right=True).run(0.1, right=True).run(10).starts

  def test_blind_spot_still_blocks_where_a_car_reports_one(self):
    d = Drive().run(1).run(10, left=True, leftBlindspot=True)
    assert not d.starts and d.state == State.preLaneChange
    assert Drive().run(1).run(10, left=True, rightBlindspot=True).starts

  def test_gives_up_after_ten_seconds(self):
    d = Drive().run(1).run(2, left=True)
    d.changing_since = 1e9  # the model never reports the end
    d.run(9, left=True)
    assert d.state == State.laneChangeStarting
    d.run(1, left=True)
    assert d.state == State.off


class TestPush(OpenpilotTestCase):
  """Signal, then a push on the wheel: the normal way, with the setting on or off."""
  def test_signal_then_push(self):
    for on in (False, True):
      for side, torque in (("left", 2), ("right", -2)):
        d = Drive(on=on, delay=5.0).run(1).run(1, **{side: True})
        assert not d.starts and d.state == State.preLaneChange
        d.run(0.3, torque=torque, **{side: True})
        assert [s[1] for s in d.starts] == [side], (on, side)

  def test_with_the_setting_off_the_signal_alone_does_nothing(self):
    for signal in (True, flashing()):
      d = Drive(on=False).run(1).run(60, left=signal)
      assert not d.starts and d.state == State.preLaneChange and not d.dh.starts_by_itself

  def test_push_without_a_signal_or_the_wrong_way(self):
    for on in (False, True):
      assert not Drive(on=on).run(1).run(5, torque=2).starts
      assert not Drive(on=on, delay=5.0).run(1).run(5, left=True, torque=-2).starts

  def test_push_after_the_signal_ended_does_nothing(self):
    for wait in (0.05, 0.3, 1.0):
      assert not Drive(on=False).run(1).run(1, left=True).run(wait).run(1, torque=2).starts, wait

  def test_push_with_a_signal_that_goes_dark_between_flashes(self):
    d = Drive(on=False).run(1).run(1, left=flashing())
    assert len(d.run(1, left=flashing(), torque=2).starts) == 1

  def test_signal_left_on_and_another_push(self):
    for on in (False, True):
      d = Drive(on=on, delay=5.0).run(1).run(1, left=True).run(0.3, left=True, torque=2).run(20, left=True)
      assert len(d.starts) == 1
      assert len(d.run(0.3, left=True, torque=2).starts) == 2

  def test_same_as_other_cars_with_the_setting_off(self):
    """A steady signal gives exactly the stock answers."""
    rng = random.Random(1)
    for _ in range(100):
      maverick, stock = Drive(on=False), Drive(on=False, maverick=False)
      for _ in range(15):
        side = rng.choice(("left", "right", None, None))
        step = {"seconds": rng.uniform(0.7, 4), "torque": rng.choice((0, 0, 2, -2)), "mph": rng.choice((60, 25)),
                "active": rng.random() > 0.15, **({side: True} if side else {})}
        for d in (maverick, stock):
          d.run(0.7, mph=step["mph"], active=step["active"]).run(**step)
        assert (maverick.starts, maverick.state) == (stock.starts, stock.state), step


class TestMinimumSpeed(OpenpilotTestCase):
  """20 mph, as on other cars."""
  def test_below_it_nothing_starts(self):
    for maverick in (True, False):
      d = Drive(maverick=maverick).run(1, mph=15).run(5, left=True, mph=15).run(1, left=True, mph=15, torque=2)
      assert not d.starts and d.state == State.off

  def test_a_signal_from_below_it_starts_nothing_when_faster(self):
    d = Drive().run(1, mph=15).run(1, left=True, mph=15).run(30, left=True, mph=30)
    assert not d.starts
    assert len(d.run(1, mph=30).run(3, left=True, mph=30).starts) == 1

  def test_slowing_below_it_cancels(self):
    d = Drive().run(1, mph=25).run(1, left=True, mph=25).run(1, left=True, mph=15).run(30, left=True, mph=25)
    assert not d.starts


class TestSetting(OpenpilotTestCase):
  def test_off_by_default_and_the_delay(self):
    params = Params()
    assert not params.get_bool(OptionKeys.SIGNAL_LANE_CHANGE)
    assert params.get(OptionKeys.SIGNAL_LANE_CHANGE_DELAY, return_default=True) == 15 == DEFAULTS[OptionKeys.SIGNAL_LANE_CHANGE_DELAY]
    assert DEFAULTS[OptionKeys.SIGNAL_LANE_CHANGE] is False
    for value, clamped in ((None, 15), ("x", 15), (float("nan"), 15), (-3, 0), (0, 0), (7, 7), (50, 50), (900, 50)):
      assert clamp_lane_change_delay(value) == clamped, value

  def test_a_signal_from_before_it_was_accepted_does_not_count(self):
    d = Drive(on=False).run(1).run(1, left=True)
    d.dh.start_on_signal = True
    assert not d.run(30, left=True).starts
    assert len(d.run(1).run(30, left=True).starts) == 1

  def test_switching_off_cancels_a_waiting_start_only(self):
    waiting, moving = Drive().run(1).run(1, left=True), Drive().run(1).run(2, left=True)
    for d in (waiting, moving):
      d.dh.start_on_signal = False
      d.run(0.1, left=True)
    assert not waiting.dh.starts_by_itself
    assert moving.state == State.laneChangeStarting
    assert not waiting.run(30, left=True).starts and len(moving.run(30, left=True).starts) == 1


class TestStock(OpenpilotTestCase):
  def test_other_cars_still_need_the_wheel(self):
    d = Drive(maverick=False).run(1).run(30, left=True)
    assert not d.starts and d.state == State.preLaneChange
    d.run(0.3, left=True, torque=2)
    assert len(d.starts) == 1

  def test_only_maverick(self):
    for fingerprint in interfaces:
      CP = car.CarParams.new_message(brand="ford" if fingerprint in list(FORD) else "other", carFingerprint=fingerprint)
      assert has_signal_start(CP) == (fingerprint == "FORD_MAVERICK_MK1_5"), fingerprint


class TestAlerts(OpenpilotTestCase):
  def test_told_to_steer_only_when_it_waits_for_a_push(self):
    for event, side in ((EventName.preLaneChangeLeft, "Left"), (EventName.preLaneChangeRight, "Right")):
      for by_itself in (False, True):
        model = log.ModelDataV2.new_message()
        model.meta.laneChangeStartsByItself = by_itself
        alert = EVENTS[event][ET.WARNING](None, None, {"modelV2": model}, False, 1, None)
        text = f"{alert.alert_text_1} {alert.alert_text_2}"
        assert side in text and ("Steer" in text) != by_itself and ("Blind Spot" in text) == by_itself, text
