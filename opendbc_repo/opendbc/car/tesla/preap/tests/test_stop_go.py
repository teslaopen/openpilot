"""Stop and go with a pedal box: when it goes, when it doesn't, and when it calls for the brake."""
import unittest

import numpy as np

from opendbc.car.tesla.preap.engagement import PreAPEngagement
from opendbc.car.tesla.preap.stop_go import ASKED_FRAMES, KEEP_FRAMES, StopGo

MAX = 48.0  # km/h


def car(gap, speed):
  return [(gap, speed, 0.0, 1.5)]


class Driver:
  """The state around StopGo: a go or a pull gives speed control, the brake takes it."""
  def __init__(self, on=True):
    self.s, self.on, self.long, self.target, self.v, self.brake, self.foot, self.went = StopGo(), on, True, MAX, 13.0, False, False, 0

  def step(self, secs, ahead=(), engaged=True, in_drive=True):
    for i in range(round(secs * 100)):
      if self.brake:
        self.long = self.long and self.pulling
      self.pulling = False
      self.s.update(on=self.on, engaged=engaged, long_on=self.long, target_kph=self.target if self.long else 0.0, in_drive=in_drive,
                    brake=self.brake, foot=self.foot, v_ego=self.v, a_ego=0.0, targets=ahead(i) if callable(ahead) else ahead)
      if self.s.hold_off:
        self.long = False
      if self.s.go:
        self.went += 1
        self.long, self.target = True, self.s.target_kph
    return self

  def pull(self):
    self.long, self.target, self.pulling = True, 0.0, True
    return self

  pulling = False

  def stop(self, ahead=()):
    self.step(1)
    self.brake = True
    self.step(3, ahead)
    self.v = 0.0
    return self.step(2, ahead)

  def let_go(self):
    self.brake = False
    return self


class TestStopGo(unittest.TestCase):
  def test_goes_after_the_car_ahead_only_with_the_foot_off_the_brake(self):
    d = Driver().stop(car(6, 0))
    d.step(3, lambda i: car(6 + i * .05, 5.0))
    assert d.went == 0
    d.let_go().step(1, car(22, 6.0))
    assert d.went == 1 and d.target == MAX

  def test_letting_go_of_the_brake_is_not_enough(self):
    for ahead in ((), car(6, 0), car(6, 0.9), car(60, 20)):
      d = Driver().stop(ahead).let_go().step(60, ahead)
      assert d.went == 0, ahead

  def test_a_car_that_was_not_waited_behind_does_not_count(self):
    assert Driver().stop().let_go().step(5, lambda i: car(6 + i * .05, 8.0)).went == 0  # passes in front
    assert Driver().stop(car(6, 0)).let_go().step(1).step(5, car(6, 0)).went == 0       # lost and seen again

  def test_lost_car_is_forgotten(self):
    d = Driver().stop(car(6, 0)).let_go()
    assert d.step(3).step(5, lambda i: car(10 + i * .05, 8.0)).went == 0

  def test_tap_on_the_accelerator(self):
    d = Driver().stop().let_go()
    d.foot = True
    assert d.step(.5).went == 0  # the driver has it
    d.foot = False
    assert d.step(.5).went == 1

  def test_tap_before_the_brake_does_not_count(self):
    d = Driver().stop().let_go()
    d.foot = True
    d.step(.2)
    d.foot, d.brake = False, True
    d.step(1).let_go()
    assert d.step(5).went == 0

  def test_pull(self):
    d = Driver().stop().let_go().step(1).pull().step(.1)
    assert d.went == 1 and d.target == MAX

  def test_pull_with_the_brake_on_waits_for_the_foot(self):
    d = Driver().stop().pull().step(1)
    assert d.went == 0 and not d.long
    assert d.let_go().step(.5).went == 1
    d = Driver().stop().pull().step(ASKED_FRAMES / 100 + 1).let_go().step(5)
    assert d.went == 0

  def test_ends(self):
    gone = lambda i: car(10 + i * .05, 8.0)  # noqa: E731
    for how in ({"engaged": False}, {"in_drive": False}):
      assert Driver().stop(car(6, 0)).step(.1, **how).let_go().step(5, gone).went == 0
    d = Driver().stop(car(6, 0))
    d.on = False
    d.step(.1)
    d.on = True
    assert d.let_go().step(5, gone).went == 0

  def test_kept_for_ten_minutes(self):
    d = Driver().stop()
    d.s.kept_frames = KEEP_FRAMES
    d.step(.1).let_go()
    d.foot = True
    d.step(.2)
    d.foot = False
    assert d.step(1).went == 0

  def test_braking_without_a_stop_needs_a_pull(self):
    d = Driver().step(1)
    d.brake, d.v = True, 6.0
    d.step(2).let_go().step(1)
    d.v = 0.0
    assert d.step(3, car(6, 0)).step(3, lambda i: car(8 + i * .05, 6.0)).went == 0

  def test_off_does_nothing(self):
    d = Driver(on=False).stop(car(6, 0)).let_go().step(5, lambda i: car(8 + i * .05, 6.0))
    assert d.went == 0 and not d.s.brake_now and not d.s.brake_soon

  def test_calls_for_the_brake(self):
    d = Driver().stop(car(6, 0)).let_go()
    assert not d.step(1, car(6, 0)).s.brake_now
    d.v = 0.6
    assert d.step(.2, car(5, 0)).s.brake_soon
    assert d.step(.2, car(3, 0)).s.brake_now
    d.v = 1.5  # creeps or rolls, and nobody has it
    assert d.step(.2).s.brake_now
    d.brake = True
    assert not d.step(.1).s.brake_now

  def test_shaky_camera_never_starts_the_car(self):
    rng = np.random.default_rng(1)
    for _ in range(60):
      gap, speed, out = 0.0, 0.0, []
      for _ in range(600):  # 30 s at 20 Hz. The distance wanders by 8 %, the speed by 0.3 m/s
        gap += -gap * .025 + rng.normal() * .08 * .22
        speed += -speed * .1 + rng.normal() * .3 * .44
        out.append(car(6 * (1 + gap), max(0.0, speed)))
      d = Driver().stop(car(6, 0)).let_go().step(30, lambda i, seen=out: seen[i // 5])
      assert d.went == 0

  def test_engagement(self):
    e = PreAPEngagement(True, 750)
    e.go_after_stop(MAX)
    assert not e.enableLongControl  # steering is off: nothing to come back to
    e.cruiseEnabled, e.preap_brake_pressed_prev = True, True
    e.go_after_stop(MAX)
    assert not e.enableLongControl  # the driver brakes
    e.preap_brake_pressed_prev = False
    e.go_after_stop(MAX)
    assert e.enableLongControl and e.pedal_speed_kph == MAX and not e.enableJustCC
    e.hold_off_for_brake()
    assert e.cruiseEnabled and not e.enableLongControl


if __name__ == "__main__":
  unittest.main()
