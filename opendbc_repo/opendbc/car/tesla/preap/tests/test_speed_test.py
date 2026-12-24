"""Open road speed tests: the sequence (speed_test.py) and what is read from it (speed_test_fit.py).

FakeCar is an invented stock cruise, only good for checking the code. The real
numbers come from the road.
"""
import math
from dataclasses import replace

import numpy as np
import pytest

from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap import speed_test_fit as fit

MPS = 0.44704
PER_NM = 0.008   # m/s^2 per Nm, about what a logged drive showed
DRAG = 0.25      # m/s^2


class FakeCar:
  def __init__(self, set_speed=60, gain_up=0.25, gain_down=0.35, delay=0.35, lag=0.6, max_up=0.65, max_down=0.65,
               takes=lambda n: True, five=lambda s: s - 5, hill=0.0, noise=0.02, seed=1, slope=None, trims=False):
    """slope: seconds -> grade in percent. trims: cruise works a slope away instead of settling off its set speed."""
    self.p = (gain_up, gain_down, delay, lag, max_up, max_down)
    self.set_speed = self.shown = set_speed
    self.v, self.a, self.t = float(set_speed), 0.0, 0.0
    self.pull = 0.0  # the part of the acceleration that comes from the motor
    self.takes, self.five, self.hill, self.noise = takes, five, hill, noise
    self.rng, self.torque_rng = np.random.default_rng(seed), np.random.default_rng(seed + 1000)
    self.queue, self.show, self.n = [], [], 0
    self.slope = slope or (lambda t: 0.0)
    self.trims, self.trim = trims, 0.0981 * self.slope(0.0) if trims else 0.0
    if slope and not trims:  # cruise has settled on the slope it is on
      self.v -= 0.0981 * slope(0.0) / (gain_down if slope(0.0) < 0 else gain_up)

  def button(self, b):
    self.n += 1
    if b is None or not self.takes(self.n):
      return
    self.set_speed = {16: self.set_speed + 1, 32: self.set_speed - 1, 8: self.five(self.set_speed)}[b]
    self.queue.append((self.t + self.p[2], self.set_speed))
    self.show.append((self.t + 0.15, self.set_speed))

  target = None

  @property
  def torque(self):
    """Nm at the motor, in the steps of the real signal."""
    return round(((self.pull + DRAG) / PER_NM + self.torque_rng.normal(0, 0.5)) * 4) / 4

  @property
  def pitch(self):
    """What the comma measures, rad: the slope, a mounting error, the car's own squat, noise."""
    return math.atan(self.slope(self.t) / 100) + 0.004 + 0.004 * self.a + self.torque_rng.normal(0, 0.002)

  def step(self):
    gain_up, gain_down, _, lag, max_up, max_down = self.p
    self.target = self.set_speed if self.target is None else self.target
    while self.queue and self.queue[0][0] <= self.t:
      self.target = self.queue.pop(0)[1]
    while self.show and self.show[0][0] <= self.t:
      self.shown = self.show.pop(0)[1]
    error = self.target - self.v
    want = min(max(error * (gain_up if error > 0 else gain_down) + self.trim, -max_down), max_up)
    if self.trims:
      self.trim += (0.0981 * self.slope(self.t) - self.trim) * 0.01 / 3
    self.pull += (want - self.pull) * 0.01 / (lag + 0.01)
    self.a = self.pull + self.hill * math.sin(self.t / 9) - 0.0981 * self.slope(self.t)
    self.v += self.a / MPS * 0.01
    self.t += 0.01


class Drive:
  """The test, a fake car and a driver, 100 times a second."""
  def __init__(self, five_down=True, car=None, max_speed=60, units="MPH"):
    self.test = st.SpeedTest(five_down=five_down)
    self.car = car or FakeCar(max_speed)
    self.max_speed, self.units = max_speed, units
    self.frame, self.request = 0, None
    self.sent, self.log, self.torque, self.pitch = [], [], [], []
    self.over = {}
    self.tick()

  def tick(self, n=1, **over):
    for _ in range(n):
      above = self.max_speed - self.car.v
      kw = dict(frame=self.frame, request=self.request, v=self.car.v, set_speed=self.car.shown, max_speed=self.max_speed, units=self.units,
                accel=min(0.6, 0.3 * above), a_ego=self.car.a, long_active=True, cruise_on=True, lead=False, gas=False, brake=False,
                steering_pressed=False, steering_override=False, turn_signal=False, driver_up=False, driver_stalk=False, following_busy=False)
      kw.update(self.over)
      kw.update(over)
      if kw["driver_up"]:
        kw["driver_stalk"] = True
      self.test.update(**kw)
      if self.test.button is not None:
        assert self.test.state == st.RUNNING
        self.sent.append((self.car.t, self.test.button))
        self.car.button(self.test.button)
      self.log.append((self.car.t, self.car.v + self.car.rng.normal(0, self.car.noise), self.car.shown, self.test.state, self.car.a))
      self.torque.append((self.car.t, self.car.torque))
      self.pitch.append((self.car.t, self.car.pitch))
      self.car.step()
      self.frame += 1

  def ask(self, text):
    self.request = f"{text}:{self.frame}"
    self.tick()

  def until(self, state, seconds):
    for _ in range(int(seconds * 100)):
      if self.test.state == state:
        return True
      self.tick()
    return self.test.state == state

  def start(self, *tests):
    self.ask("run:" + ",".join(str(i) for i in tests))
    assert self.until(st.READY, 5)
    self.tap_up()
    assert self.until(st.RUNNING, 10)

  def tap_up(self):
    # engagement.py raises the maximum in the frame of the press, the cluster follows later
    self.tick(driver_up=True, max_speed=self.max_speed + 1)

  def run(self):
    part = [r for r in self.log if r[3] == st.RUNNING]
    t0 = part[0][0]
    rows = np.array([(t - t0, v, s) for t, v, s, _, _ in part])
    torque = np.array([(t - t0, nm) for t, nm in self.torque if t >= t0 - 3])
    return fit.Run(self.test.test_id, rows[:, 0], rows[:, 1], rows[:, 2], [(t - t0, b) for t, b in self.sent if t >= t0], unit=st.MPH[self.units],
                   torque_t=torque[:, 0], torque=torque[:, 1],
                   road=fit.road_pull(*np.array([(t - t0, p) for t, p in self.pitch if t >= t0]).T))


class TestSequence:
  @pytest.mark.parametrize("test_id", [t.id for t in st.TESTS])
  def test_every_test_finishes_and_comes_back(self, test_id):
    d = Drive()
    d.start(test_id)
    begin = d.car.t
    assert d.until(st.DONE, 90), d.test.reason
    took = d.car.t - begin
    assert abs(took - st.BY_ID[test_id].seconds) < 4 and took < 20, took
    assert d.run().halves >= st.BY_ID[test_id].halves
    sets = [r[2] for r in d.log]
    assert max(sets) == 60 and min(sets) >= 50 and sets[-1] == 60
    assert not d.test.active
    assert d.until(st.OFF, 5)

  def test_nothing_happens_without_the_drivers_tap(self):
    d = Drive()
    d.ask("run:1")
    d.tick(60 * 100)
    assert d.test.state == st.READY and not d.sent
    d.tick(20 * 60 * 100)
    assert d.test.state == st.OFF and d.test.reason == "timeout"

  def test_a_request_from_before_startup_is_ignored(self):
    d = Drive()
    d.test = st.SpeedTest(five_down=True)
    d.request = "run:1:5"
    d.tick(1000)
    assert d.test.state == st.OFF

  @pytest.mark.parametrize("request_text", ["", "start", "run:99:1", "run:x:1", "run::2", "run:1,:2", "run:1,9:2", "start:1:1", "boom:1:1",
                                            b"\xff\xfe", "run:5:1"])
  def test_bad_or_unavailable_requests(self, request_text):
    d = Drive(five_down=False)
    d.request = request_text
    d.tick(500)
    assert d.test.state == st.OFF

  @pytest.mark.parametrize("busy", [
    {"lead": True}, {"accel": -0.6}, {"accel": -0.1}, {"turn_signal": True}, {"steering_pressed": True}, {"steering_override": True},
    {"a_ego": 1.0}, {"max_speed": 66}, {"accel": float("nan")}, {},
  ])
  def test_the_road_never_holds_it_back(self, busy):
    d = Drive()
    d.over = busy
    d.ask("run:2")
    d.tick(2)
    assert d.test.state == st.READY
    d.tick(500)
    assert d.test.state == st.READY
    d.tick(driver_up=True)
    assert d.until(st.RUNNING, 6.1)
    assert d.until(st.DONE, 40), d.test.reason
    assert [b for _, b in d.sent] == [32] * 5 + [16] * 5

  def test_a_wiper_that_blinks_in_every_swipe(self):
    # one bad frame in each swipe used to restart a 2 s wait, so it never got ready
    d = Drive()
    d.ask("run:1,2,3,4,5,6,7")
    done = 0
    for i in range(30000):
      swipe = i % 120 < 8
      if d.test.state == st.READY:
        d.tick(driver_up=True, lead=swipe, accel=-1.0 if swipe else 0.3)
      else:
        d.tick(lead=swipe, accel=-1.0 if swipe else 0.3, a_ego=0.4 if swipe else 0.0, following_busy=swipe and d.test.state in (st.READY, st.STARTING))
      done += d.test.state == st.DONE and d.log[-2][3] != st.DONE
    assert done == 7

  @pytest.mark.parametrize("over,reason", [({"long_active": False}, "notEngaged"), ({"cruise_on": False}, "cruiseOff"), ({"set_speed": None}, "noSpeed")])
  def test_waits_only_for_what_it_needs(self, over, reason):
    d = Drive()
    d.over = over
    d.ask("run:2")
    d.tick(300)
    d.tap_up()
    d.tick(300)
    assert d.test.state == st.WAITING and d.test.reason == reason and st.REASON_TEXT[reason]
    d.over = {}
    d.tick(2)
    assert d.test.state == st.READY

  @pytest.mark.parametrize("max_speed", [22, 30, 39, 78, 85])
  def test_any_speed(self, max_speed):
    d = Drive(max_speed=max_speed)
    for test_id in (1, 7):
      d.start(test_id)
      assert d.until(st.DONE, 90)
      d.until(st.OFF, 10)
    assert min(r[2] for r in d.log) >= 18

  def test_at_the_lowest_speed_of_cruise(self):
    d = Drive(max_speed=18)
    d.start(2)
    assert d.until(st.ENDED, 5) and d.test.reason == "tooSlow" and not d.sent

  def test_a_second_tap_up_only_waits_again(self):
    d = Drive()
    d.ask("run:2")
    d.tick(5)
    d.tap_up()
    d.tick(200)
    d.tap_up()
    again = d.car.t
    assert d.until(st.DONE, 60)
    assert d.sent[0][0] - again > 3.2

  def test_no_step_in_the_first_seconds_after_the_drivers_tap(self):
    # engagement.py and the panda let the maximum follow the cluster for 3 s after a press
    d = Drive()
    d.ask("run:2")
    d.until(st.READY, 5)
    tapped = d.car.t
    d.tap_up()
    d.until(st.DONE, 60)
    assert d.sent[0][0] - tapped > 3.2

  @pytest.mark.parametrize("what,reason", [
    ({"brake": True}, "brake"), ({"gas": True}, "gas"), ({"driver_stalk": True}, "stalk"), ({"driver_up": True}, "stalk"),
    ({"long_active": False}, "notEngaged"),
  ])
  def test_the_driver_ends_it_in_one_frame_and_the_same_test_waits(self, what, reason):
    d = Drive()
    d.start(3, 4)
    d.tick(250)
    count = len(d.sent)
    d.tick(**what)
    assert d.test.state == st.ENDED and d.test.reason == reason and not d.test.active
    d.tick(6000, long_active=False, cruise_on=False)  # turning around
    assert d.test.state == st.WAITING and d.test.test_id == 3
    d.tick(6000)                                      # engaged again: ready, but only a tap up starts it
    assert d.test.state == st.READY and len(d.sent) == count
    d.tap_up()
    assert d.until(st.DONE, 40) and d.test.test_id == 3
    assert d.until(st.READY, 6) and d.test.test_id == 4

  def test_cut_at_the_very_end_is_not_repeated(self):
    d = Drive()
    d.start(2, 1)
    while len(d.sent) < 10:
      d.tick()
    d.tick(400)
    d.tick(brake=True)
    assert d.test.state == st.ENDED and d.test.reason == "brake"
    assert d.until(st.READY, 6) and d.test.test_id == 1
    d.tap_up()
    d.until(st.RUNNING, 6)
    d.tick(500)
    d.tick(brake=True)  # only the way down: this one again
    assert d.until(st.READY, 6) and d.test.test_id == 1

  @pytest.mark.parametrize("what,reason", [
    ({"following_busy": True}, "slowing"), ({"cruise_on": False}, "cruiseOff"), ({"v": float("nan")}, "noSpeed"), ({"set_speed": None}, "noSpeed"),
  ])
  def test_what_else_ends_it(self, what, reason):
    d = Drive()
    d.start(3)
    d.tick(450)
    d.tick(**what)
    assert d.test.state == st.ENDED and d.test.reason == reason

  @pytest.mark.parametrize("what,noisy", [
    ({"lead": True}, "carAhead"), ({"accel": -0.8}, "slowing"), ({"steering_pressed": True}, "steering"), ({"steering_override": True}, "steering"),
    ({"turn_signal": True}, "turnSignal"), ({"accel": -0.1}, "none"), ({"accel": float("nan")}, "none"),
  ])
  def test_the_road_only_marks_it_as_noisy(self, what, noisy):
    d = Drive()
    d.start(3)
    d.tick(450)
    d.tick(100, **what)
    assert d.until(st.DONE, 60) and d.test.noisy == noisy
    assert d.car.set_speed == 60
    assert noisy == "none" or st.REASON_TEXT[noisy]

  def test_an_unsteady_start_is_noisy(self):
    d = Drive()
    d.over = {"a_ego": 0.5}
    d.ask("run:2")
    d.tick(3)
    d.tap_up()
    assert not d.until(st.RUNNING, 4.5) and d.until(st.RUNNING, 1) and d.test.noisy == "notSteady"

  def test_after_a_hard_slowdown_it_needs_a_new_tap(self):
    d = Drive()
    d.start(1)
    d.tick(300)
    d.tick(50, following_busy=True)
    assert d.test.state == st.ENDED
    count = len(d.sent)
    d.car.button(16)
    assert d.until(st.READY, 30)
    d.tick(1000)
    assert len(d.sent) == count
    d.tap_up()
    assert d.until(st.DONE, 60)

  def test_stop_button(self):
    d = Drive()
    d.start(4)
    d.tick(300)
    d.ask("stop:0")
    assert d.test.state == st.ENDED and d.test.reason == "stopped"
    d.tick(1000)
    assert d.test.state == st.OFF
    d.ask("run:1")
    d.ask("stop:0")
    assert d.test.state == st.OFF

  @pytest.mark.parametrize("five,order,want", [(True, "6,2,7", [6, 2, 7]), (False, "6,2,7", [2, 7]), (True, "1,2,3,4,5,6,7", list(range(1, 8)))])
  def test_any_order_each_with_its_own_tap(self, five, order, want):
    d = Drive(five_down=five)
    d.ask(f"run:{order}")
    done = []
    while d.until(st.READY, 20):
      done.append(d.test.test_id)
      assert d.test.status()["series"] == (len(done) < len(want))
      d.tick(300)
      d.tap_up()
      assert d.until(st.DONE, 90)
    assert done == want and d.test.state == st.OFF

  def test_road_each_test_needs(self):
    for test in st.TESTS:
      assert 0.1 < st.road_miles(test, 60) <= 0.4

  def test_a_missed_step_is_sent_again_then_given_up(self):
    d = Drive(car=FakeCar(takes=lambda n: n != 3))
    d.start(2)
    assert d.until(st.DONE, 60) and d.test.resends == 1
    d = Drive(car=FakeCar(takes=lambda n: False))
    d.start(2)
    assert d.until(st.ENDED, 6) and d.test.reason == "noResponse"

  def test_never_above_the_maximum_or_below_the_floor(self):
    for max_speed in (40, 41, 60, 75):
      for test in st.TESTS:
        d = Drive(max_speed=max_speed)
        d.start(test.id)
        assert d.until(st.DONE, 90)
        sets = [r[2] for r in d.log]
        assert max(sets) <= max_speed and min(sets) >= max(30, max_speed - 10)

  def test_maximum_lowered_during_the_way_up(self):
    d = Drive()
    d.start(3)
    while min(r[2] for r in d.log) > 56:
      d.tick()
    d.max_speed = 57
    d.until(st.DONE, 40)
    d.until(st.OFF, 10)
    assert len(d.sent) == 5 and d.log[-1][2] == 57

  def test_five_detent_that_rounds_to_a_multiple_of_five(self):
    d = Drive(max_speed=63, car=FakeCar(63, five=lambda s: (math.ceil(s / 5) - 1) * 5))
    d.start(6)
    assert d.until(st.DONE, 90), d.test.reason
    sets = [r[2] for r in d.log]
    assert 60 in sets and 55 in sets and sets[-1] == 63

  def test_kilometres(self):
    car = FakeCar(100, gain_up=0.15, gain_down=0.2)
    d = Drive(max_speed=100, units="KPH", car=car)
    d.start(2)
    assert d.until(st.DONE, 60)

  def test_reasons_all_have_words(self):
    for reason in st.DRIVER_REASONS:
      assert st.REASON_TEXT[reason]


def drive_all(car_kw, tests=(1, 2, 3, 4, 5, 6, 7)):
  runs = []
  for i, test_id in enumerate(tests):
    d = Drive(car=FakeCar(seed=i, **car_kw))
    d.start(test_id)
    assert d.until(st.DONE, 120)
    runs.append(d.run())
  return runs


class TestFit:
  @pytest.mark.parametrize("car", [
    dict(gain_up=0.25, gain_down=0.35, delay=0.35, lag=0.6, max_up=0.65, max_down=0.65),
    dict(gain_up=0.15, gain_down=0.15, delay=0.8, lag=1.2, max_up=0.5, max_down=0.9),
    dict(gain_up=0.45, gain_down=0.40, delay=0.15, lag=0.4, max_up=0.8, max_down=0.7),
  ])
  def test_finds_the_car_it_was_given(self, car):
    result = fit.fit(drive_all(dict(car, hill=0.02)))
    assert result.ok, result.why
    for name, key, tolerance in (("gain_up", "gain_up", 0.2), ("gain_down", "gain_down", 0.2)):
      assert result.values[name] == pytest.approx(car[key], rel=tolerance)
    assert result.values["delay_s"] == pytest.approx(car["delay"], abs=0.2)
    assert result.values["lag_s"] == pytest.approx(car["lag"], abs=0.35)

  def test_torque_makes_the_answer_surer(self):
    runs = drive_all(dict(hill=0.02), tests=(1, 2, 3, 4, 7))
    both = fit.fit(runs)
    alone = fit.fit([replace(r, torque=None, torque_t=None) for r in runs])
    assert both.ok and both.used_torque and alone.ok and not alone.used_torque
    assert both.accel_per_nm == pytest.approx(PER_NM, rel=0.1) and alone.accel_per_nm is None
    assert both.spread["delay_s"] + both.spread["lag_s"] < alone.spread["delay_s"] + alone.spread["lag_s"]
    assert both.values["delay_s"] == pytest.approx(0.35, abs=0.1)
    assert both.values["lag_s"] == pytest.approx(0.6, abs=0.12)

  @pytest.mark.parametrize("wrong", [
    lambda nm: np.zeros_like(nm), lambda nm: -nm, lambda nm: np.random.default_rng(3).normal(0, 50, len(nm)), lambda nm: np.full_like(nm, 40.0),
  ])
  def test_a_torque_that_does_not_go_with_the_speed_is_left_out(self, wrong):
    runs = drive_all({}, tests=(1, 2, 3))
    alone = fit.fit([replace(r, torque=None, torque_t=None) for r in runs])
    result = fit.fit([replace(r, torque=wrong(r.torque)) for r in runs])
    assert result.accel_per_nm is None and not result.used_torque
    assert result.values == alone.values

  def test_torque_with_a_hole_is_left_out(self):
    run = drive_all({}, tests=(3,))[0]
    keep = (run.torque_t < 5) | (run.torque_t > 8)
    r = fit.response(replace(run, torque=run.torque[keep], torque_t=run.torque_t[keep]))
    assert r.torque_jump is None and r.peak_accel > 0

  def test_torque_shows_which_steps_jerk(self):
    fast, slow = (fit.response(r) for r in drive_all({}, tests=(2, 4)))
    assert fast.torque_rate > slow.torque_rate
    assert slow.torque_uneven > 5
    assert fast.torque_jump > fast.torque_idle > 0
    assert fast.torque_low < 0 < fast.torque_high
    # one sudden change is seen for what it is
    run = drive_all({}, tests=(2,))[0]
    kick = replace(run, torque=run.torque + 40.0 * (run.torque_t > 10))
    assert fit.response(kick).torque_jump == pytest.approx(40, abs=8)

  @pytest.mark.parametrize("trims", [False, True])
  @pytest.mark.parametrize("slope", [lambda t: 2.0, lambda t: -2.0, lambda t: min(2.0, max(0.0, (t - 8) / 6)), lambda t: 1.5 * math.sin(t / 7)])
  def test_a_slope_is_worked_out(self, slope, trims):
    car = dict(gain_up=0.25, gain_down=0.35, delay=0.35, lag=0.6, max_up=0.65, max_down=0.65)
    result = fit.fit(drive_all(dict(car, slope=slope, trims=trims)))
    assert result.ok, result.why
    for name, key in (("gain_up", "gain_up"), ("gain_down", "gain_down"), ("max_up", "max_up"), ("max_down", "max_down")):
      assert result.values[name] == pytest.approx(car[key], rel=0.2), name
    assert result.values["delay_s"] == pytest.approx(0.35, abs=0.12) and result.values["lag_s"] == pytest.approx(0.6, abs=0.15)

  def test_two_tests_can_be_enough(self):
    result = fit.fit(drive_all({}, tests=(2, 4)))
    assert result.ok and result.values["gain_down"] == pytest.approx(0.35, rel=0.1)

  def test_a_run_cut_short_counts(self):
    runs = []
    for i, test_id in enumerate((2, 3, 4)):
      d = Drive(car=FakeCar(seed=i))
      d.start(test_id)
      while d.test.last_button != st.UP_1:
        d.tick()
      d.tick(330)
      d.tick(brake=True)
      runs.append(replace(d.run(), reason="brake"))
    assert [r.halves for r in runs] == [1, 1, 1]
    assert all(r.usable().t[-1] <= r.t[-1] - 0.49 for r in runs)
    result = fit.fit(runs)
    assert result.ok, result.why
    assert result.values["gain_down"] == pytest.approx(0.35, rel=0.15)

  def test_too_short_to_use(self):
    d = Drive()
    d.start(3)
    d.tick(150)
    d.tick(brake=True)
    run = replace(d.run(), reason="brake")
    assert run.usable() is None and run.halves == 0

  def test_pitch(self):
    t = np.arange(0, 12, 0.01)
    assert fit.road_pull(t, np.full_like(t, math.atan(0.02))) == pytest.approx((-0.196, 0), abs=0.002)
    assert fit.road_pull(t, np.zeros_like(t)) is None and fit.road_pull(t[:50], t[:50]) is None and fit.road_pull(t, t * np.nan) is None

  def test_limits_are_only_reported_when_reached(self):
    gentle = fit.fit(drive_all(dict(max_up=0.65, max_down=0.65), tests=(1, 1, 1)))
    assert "max_up" not in gentle.values and "max_down" not in gentle.values
    hard = fit.fit(drive_all(dict(max_up=0.65, max_down=0.5, gain_down=0.35)))
    assert hard.values["max_down"] == pytest.approx(0.5, abs=0.1)

  def test_refuses_a_bad_road_and_too_little_data(self):
    assert not fit.fit([]).ok
    hilly = fit.fit(drive_all(dict(hill=0.5), tests=(1, 2)))  # bumps the pitch does not show
    assert not hilly.ok and hilly.why

  def test_response_of_one_step(self):
    d = Drive(car=FakeCar(delay=0.5, lag=0.5, gain_down=0.35))
    d.start(5)
    d.until(st.DONE, 60)
    r = fit.response(d.run())
    assert r.readback_s == pytest.approx(0.15, abs=0.05)
    assert 0.6 < r.delay_s < 1.8 and 1.0 < r.rise_s < 6.0
    assert 0.3 < r.peak_accel < 1.0 and r.peak_jerk > 0.2

  def test_wider_taps_are_less_even(self):
    fast, slow = (fit.response(r) for r in drive_all({}, tests=(3, 4)))
    assert slow.ripple > fast.ripple

  def test_bang_bang(self):
    b = fit.bang_bang(drive_all({}, tests=(7,))[0])
    assert 3 < b["period_s"] < 20 and b["kp"] > 0

  def test_timing(self):
    quick = fit.step_timing(dict(gain_up=0.3, gain_down=0.3, delay_s=0.3, lag_s=0.3, max_down=0.65))
    lazy = fit.step_timing(dict(gain_up=0.15, gain_down=0.15, delay_s=0.3, lag_s=1.5))
    assert quick["tap_gap_s"] < lazy["tap_gap_s"]
    assert 0.5 <= quick["five_near_mph"] <= 5 and "five_near_mph" not in lazy
