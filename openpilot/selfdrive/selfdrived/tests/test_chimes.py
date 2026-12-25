import unittest

from openpilot.selfdrive.selfdrived.chimes import ChimeDetector

DT = 0.01
CAR, NO_CAR = (6.0, 0.0), None
WAIT, GO = 0.0, 9.0  # fastest planned speed


class TestChimes(unittest.TestCase):
  def setUp(self):
    self.chimes = ChimeDetector()

  def run_for(self, seconds, lead=NO_CAR, plan: float | None = WAIT, v_ego=0.0):
    out = set()
    for _ in range(round(seconds / DT)):
      car_moved, check_light = self.chimes.update(DT, v_ego, lead, plan)
      out |= {name for name, on in (("car", car_moved), ("light", check_light)) if on}
      if car_moved or check_light:
        self.chimes.done = True  # as selfdrived does
    return out

  def drives_off(self, seconds=3.0, start=6.0):
    out, dist, v = set(), start, 0.0
    for _ in range(round(seconds / 0.05)):
      v += 1.5 * 0.05
      dist += v * 0.05
      out |= self.run_for(0.05, (dist, v), WAIT)
    return out

  def test_car_ahead_drives_off(self):
    assert not self.run_for(5, CAR)
    assert self.drives_off() == {"car"}
    assert not self.run_for(5, CAR) and not self.drives_off()  # once per stop
    self.run_for(3, NO_CAR, GO, v_ego=8.0)
    assert not self.run_for(5, CAR)
    assert self.drives_off() == {"car"}

  def test_not_the_car_we_stood_behind(self):
    self.run_for(5, CAR)
    assert not self.run_for(3, NO_CAR)  # lost, or it turned
    self.run_for(3, CAR)
    assert not self.run_for(3, (25.0, 6.0))  # another car, already driving
    self.run_for(3, CAR)
    assert not self.run_for(0.2, (6.0, 3.0)) and not self.run_for(1, CAR)  # a flicker

  def test_check_the_light(self):
    assert not self.run_for(5)
    assert not self.run_for(0.4, plan=GO)
    assert self.run_for(0.5, plan=GO) == {"light"}
    assert not self.run_for(5) and not self.run_for(5, plan=GO)

  def test_light_needs_a_wait_first(self):
    assert not self.run_for(10, plan=GO)  # parked at the side, free road
    self.run_for(3)
    assert not self.run_for(3, plan=None) and not self.run_for(3, plan=GO)  # the model was away in between
    self.run_for(3)
    for _ in range(20):
      assert not self.run_for(0.3, plan=GO) and not self.run_for(0.1)

  def test_behind_a_standing_car_the_light_does_not_matter(self):
    self.run_for(3, CAR)
    assert not self.run_for(5, CAR, GO)

  def test_a_short_stop_is_silent(self):
    assert not self.run_for(1, CAR)
    assert not self.run_for(0.9, (7.0, 3.0), GO)

  def test_creeping_and_driving_are_silent(self):
    for v in (1.0, 5.0):
      self.run_for(3, CAR)
      assert not self.run_for(3, (8.0, 3.0), GO, v_ego=v)


if __name__ == "__main__":
  unittest.main()
