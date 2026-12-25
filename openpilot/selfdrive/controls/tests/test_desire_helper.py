"""Lane changes: signal and a push on the wheel everywhere, and the signal alone as an extra on pre-AP."""
import math
import random
from unittest import mock

from opendbc.can import CANPacker
from opendbc.car import gen_empty_fingerprint
from opendbc.car.car_helpers import interfaces
from opendbc.car.structs import car
from opendbc.car.tesla.preap.nap_params import DEFAULTS, NAPParamKeys, clamp_lane_change_delay
from opendbc.car.tesla.values import CAR as TESLA, CruiseButtons
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.realtime import DT_MDL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.desire_helper import DesireHelper, EdgeWatch, has_signal_start
from openpilot.selfdrive.selfdrived.events import ET, EVENTS, EventName

State, Direction, Desire = log.LaneChangeState, log.LaneChangeDirection, log.Desire
MPH = 0.44704
CHANGE_TIME = 4.0  # the pretend model needs this long for one change


class Drive:
  def __init__(self, on=True, delay=1.5, pre_ap=True):
    self.dh = DesireHelper(signal_start=pre_ap)
    self.dh.start_on_signal, self.dh.start_delay = on, delay
    self.t, self.starts, self.changing_since = 0.0, [], None

  def run(self, seconds, left=False, right=False, mph=60, active=True, torque=0.0, lane=True, curvature=0.0, **cs):
    """left / right: on, off, or a function of the time since this call. lane: the model goes along."""
    t0 = self.t
    while self.t - t0 < seconds - DT_MDL / 2:
      on = [s(self.t - t0) if callable(s) else s for s in (left, right)]
      CS = car.CarState.new_message(vEgo=mph * MPH, leftBlinker=on[0], rightBlinker=on[1],
                                    steeringTorque=torque, steeringPressed=abs(torque) > 1, **cs)
      changing = lane and self.changing_since is not None and self.t - self.changing_since < CHANGE_TIME
      before = self.dh.desire
      self.dh.update(CS, active, 0.9 if changing else 0.0, curvature)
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
      pre_ap, stock = Drive(on=False), Drive(on=False, pre_ap=False)
      for _ in range(15):
        side = rng.choice(("left", "right", None, None))
        step = {"seconds": rng.uniform(0.7, 4), "torque": rng.choice((0, 0, 2, -2)), "mph": rng.choice((60, 25)),
                "active": rng.random() > 0.15, **({side: True} if side else {})}
        for d in (pre_ap, stock):
          d.run(0.7, mph=step["mph"], active=step["active"]).run(**step)
        assert (pre_ap.starts, pre_ap.state) == (stock.starts, stock.state), step


class TestLowSpeed(OpenpilotTestCase):
  """No minimum speed on pre-AP. What tells a lane change from a turn below 20 mph."""
  SPEEDS = (3, 5, 10, 15, 19, 21, 40)

  def push(self, d, side="left", seconds=0.5, **kw):
    return d.run(seconds, torque=2 if side == "left" else -2, **{side: True}, **kw).run(0.1, **{side: True}, **kw)

  def test_both_ways_at_any_speed(self):
    for mph in self.SPEEDS:
      for side in ("left", "right"):
        d = Drive(delay=1.0).run(1, mph=mph).run(3, mph=mph, **{side: True})
        assert [s[1] for s in d.starts] == [side], (mph, side)
        d = Drive(on=False).run(1, mph=mph).run(1, mph=mph, **{side: True})
        assert not d.starts
        assert [s[1] for s in self.push(d, side, mph=mph).starts] == [side], (mph, side)

  def test_other_cars_keep_the_minimum(self):
    d = Drive(pre_ap=False).run(1, mph=15).run(1, left=True, mph=15)
    assert not self.push(d, mph=15).starts and d.state == State.off

  def test_speeding_up_or_slowing_through_20_mph(self):
    for mphs in ((15, 25), (25, 15)):
      d = Drive(on=False).run(1, mph=mphs[0]).run(1, left=True, mph=mphs[0]).run(1, left=True, mph=mphs[1])
      assert len(self.push(d, mph=mphs[1]).starts) == 1
      d = Drive(delay=1.5).run(1, mph=mphs[0]).run(1, left=True, mph=mphs[0]).run(2, left=True, mph=mphs[1])
      assert len(d.starts) == 1

  def test_stopped_at_a_light(self):
    for mph in (0, 2):
      d = Drive(delay=1.0).run(3, mph=mph).run(20, left=True, mph=mph).run(30, left=True, mph=10)
      assert not d.starts, mph                              # nothing by itself when pulling away
      assert len(self.push(d, mph=10).starts) == 1          # a push once rolling works
    d = Drive(delay=3.0).run(1, mph=10).run(2, left=True, mph=10).run(5, left=True, mph=0).run(30, left=True, mph=10)
    assert not d.starts                                     # signaled while rolling up to the light
    d = Drive(on=False).run(3, mph=0).run(2, left=True, mph=0)
    self.push(d, mph=0)
    assert not d.run(10, left=True, mph=10).starts          # a push in the stop
    d.run(1, left=True, mph=0, torque=2).run(0.5, left=True, mph=10, torque=2).run(5, left=True, mph=10)
    assert not d.starts                                     # a hand on the wheel while pulling away

  def test_steering_a_turn_is_not_a_push(self):
    for mph in (5, 10, 15):
      d = Drive(on=False).run(1, mph=mph).run(2, right=True, mph=mph)
      d.run(4, right=True, mph=mph, torque=-2, curvature=-0.1).run(20, mph=mph, right=True)
      assert not d.starts and d.state == State.off, mph
      assert not self.push(d, "right", mph=mph).starts     # the turn used the signal up
      d.run(1, mph=mph).run(1, right=True, mph=mph)
      assert len(self.push(d, "right", mph=mph).starts) == 1

  def test_a_turn_ends_a_lane_change(self):
    for curvature in (0.08, 0.04):  # tight, and a wide one that only shows in the heading
      d = Drive(delay=0.5).run(1, mph=12).run(1, left=True, mph=12)
      assert d.state == State.laneChangeStarting
      d.run(4.5, left=True, mph=12, curvature=curvature)
      assert d.state == State.off and d.dh.desire == Desire.none, curvature
      assert len(d.run(20, left=True, mph=12).starts) == 1

  def test_a_lane_change_is_not_a_turn(self):
    """3.5 m to the side as an S: in 6 s, or over 20 m where that would be shorter."""
    for mph in (5, 8, 12, 19):
      v = mph * MPH
      T = max(6.0, 20 / v)
      length = v * T
      d = Drive(delay=0.5).run(1, mph=mph).run(0.7, left=True, mph=mph)
      assert d.state == State.laneChangeStarting
      for k in range(round(T / DT_MDL)):
        x = k * DT_MDL * v
        d.changing_since = d.t  # the model says it is still going
        d.run(DT_MDL, left=True, mph=mph, curvature=2 * math.pi * 3.5 / length ** 2 * math.sin(2 * math.pi * x / length))
        assert d.state == State.laneChangeStarting, (mph, k)

  def test_slowing_down_means_a_turn_or_a_stop(self):
    d = Drive(delay=2.0).run(1, mph=15).run(1, right=True, mph=15).run(0.5, right=True, mph=14, aEgo=-1.5).run(20, right=True, mph=10)
    assert not d.starts
    assert len(self.push(d, "right", mph=10).starts) == 1
    assert Drive(delay=2.0).run(1).run(3, right=True, mph=50, aEgo=-1.5).starts  # not at speed

  def test_a_stop_ends_a_lane_change(self):
    d = Drive(delay=0.5).run(1, mph=10).run(1, left=True, mph=10).run(0.1, left=True, mph=0)
    assert d.dh.desire == Desire.none
    assert len(d.run(5, left=True, mph=0).run(20, left=True, mph=10).starts) == 1

  def test_low_speed_push_while_the_status_is_dark(self):
    for shift in range(14):
      def signal(t, s=shift):
        return (t + s * 0.05) % 0.7 < 0.35
      d = Drive(on=False).run(1, mph=10).run(2, left=signal, mph=10).run(0.5, left=signal, mph=10, torque=2).run(1, left=signal, mph=10)
      assert len(d.starts) == 1, shift


class TestSetting(OpenpilotTestCase):
  def test_off_by_default_and_the_delay(self):
    params = Params()
    assert not params.get_bool(NAPParamKeys.SIGNAL_LANE_CHANGE)
    assert params.get(NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY, return_default=True) == 15 == DEFAULTS[NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY]
    assert DEFAULTS[NAPParamKeys.SIGNAL_LANE_CHANGE] is False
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
    d = Drive(pre_ap=False).run(1).run(30, left=True)
    assert not d.starts and d.state == State.preLaneChange
    d.run(0.3, left=True, torque=2)
    assert len(d.starts) == 1

  def test_only_pre_ap(self):
    for fingerprint in interfaces:
      CP = car.CarParams.new_message(brand="tesla" if fingerprint in list(TESLA) else "other", carFingerprint=fingerprint)
      assert has_signal_start(CP) == (fingerprint == "TESLA_MODEL_S_PREAP"), fingerprint


class TestAlerts(OpenpilotTestCase):
  def test_told_to_steer_only_when_it_waits_for_a_push(self):
    for event, side in ((EventName.preLaneChangeLeft, "Left"), (EventName.preLaneChangeRight, "Right")):
      for by_itself in (False, True):
        model = log.ModelDataV2.new_message()
        model.meta.laneChangeStartsByItself = by_itself
        alert = EVENTS[event][ET.WARNING](None, None, {"modelV2": model}, False, 1, None)
        text = f"{alert.alert_text_1} {alert.alert_text_2}"
        assert side in text and ("Steer" in text) != by_itself and ("Blind Spot" in text) == by_itself, text


class TestPreAPCar(OpenpilotTestCase):
  """From the car's own messages: signal, cruise stalk and hands-on level."""
  def engage(self):
    CarInterface = interfaces["TESLA_MODEL_S_PREAP"]
    self.CI = CarInterface(CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False))
    self.dh = DesireHelper(signal_start=has_signal_start(self.CI.CP))
    self.dh.start_on_signal = True
    self.packer, self.t, self.changes = CANPacker("tesla_preap"), 0, 0
    self.run_car(0.5)
    self.run_car(0.2, stalk=CruiseButtons.MAIN)  # one pull: steering on
    self.run_car(0.5)
    assert self.active

  def run_car(self, seconds, left=0, right=0, stalk=CruiseButtons.IDLE, hands_on=0, brake=1):
    for _ in range(round(seconds / DT_MDL)):
      for _ in range(5):
        self.t += int(1e7)
        msgs = [self.packer.make_can_msg(name, 0, values) for name, values in (
          ("ESP_B", {"ESP_vehicleSpeed": 60 * 1.609}),
          ("GTW_carState", {"BC_indicatorLStatus": left, "BC_indicatorRStatus": right}),
          ("STW_ACTN_RQ", {"SpdCtrlLvr_Stat": stalk, "DTR_Dist_Rq": 255}),
          ("EPAS_sysStatus", {"EPAS_handsOnLevel": hands_on, "EPAS_eacStatus": 1}),
          ("BrakeMessage", {"driverBrakeStatus": brake}),
          ("DI_torque2", {"DI_gear": 4}),
        )]
        CS = self.CI.update([(self.t, msgs)])
      self.active = CS.cruiseState.enabled and not CS.steeringDisengage
      before = self.dh.desire
      self.dh.update(CS, self.active, 0.9 if self.dh.desire != Desire.none else 0.0)
      self.changes += self.dh.desire not in (before, Desire.none)
      assert not CS.leftBlindspot and not CS.rightBlindspot

  def test_signal_changes_lanes(self):
    self.engage()
    self.run_car(1.4, left=1)
    assert self.changes == 0
    self.run_car(0.3, left=1)
    assert self.changes == 1 and self.dh.desire == Desire.laneChangeLeft

  def test_stalk_and_firm_wheel_stop_it_and_the_brake_does_not(self):
    for wait in (0.5, 2.5):  # before and after the change starts
      for stop, stops in ({"stalk": CruiseButtons.CANCEL}, True), ({"hands_on": 3}, True), ({"brake": 2}, False):
        self.engage()
        self.run_car(wait, right=1)
        self.run_car(0.2, right=1, **stop)
        assert self.active != stops and (self.dh.lane_change_state == State.off) == stops, (wait, stop)

  def test_brake_keeps_steering_unless_switched_off(self):
    """Never stored counts as on. Off, chosen by the driver, stays off."""
    params, key = Params(), NAPParamKeys.STEERING_STAYS_ON
    assert params.get(key) is None and params.get_default_value(key) is True and DEFAULTS[key] is True
    with mock.patch("opendbc.car.tesla.preap.nap_conf._params", params):
      for stored, stays in ((None, True), (True, True), (False, False)):
        params.remove(key) if stored is None else params.put_bool(key, stored, block=True)
        self.engage()
        self.run_car(0.2, brake=2)
        assert self.active == stays, stored
        self.run_car(2, brake=2)
        self.run_car(1)
        assert self.active == stays, stored

  def test_driver_can_always_end_steering_while_braking(self):
    params = Params()
    with mock.patch("opendbc.car.tesla.preap.nap_conf._params", params):
      for stop in ({"stalk": CruiseButtons.CANCEL}, {"hands_on": 3}):
        self.engage()
        self.run_car(1, brake=2)
        assert self.active
        self.run_car(0.1, brake=2, **stop)
        assert not self.active, stop
        self.run_car(1, brake=2)
        self.run_car(1)
        assert not self.active, stop  # and it does not come back by itself
