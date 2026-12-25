"""The set speed the car reports may come late, or be one lower than what it holds. On another car that made software with held
buttons count on up to 90, or add 1 or 5 after the accelerator (reports collected by Robot). Here nothing may do that."""
import pytest

from opendbc.car.tesla.preap.tests.push_rig import CANCEL, DOWN, ENABLED, IDLE, MAIN, UP, PushCar

LATE = [0, 5, 10]  # reports, 10 a second
LOW = [0, 1]


class Reported(list):
  """What the car says about its cruise, 10 times a second."""
  def __init__(self, late, low):
    super().__init__([(1, 0)] * (late + 8))
    self.late, self.low = late, low

  def __getitem__(self, i):
    assert i == -1
    state, set_speed = super().__getitem__(-1 - self.late)
    return state, max(0, set_speed - self.low)


def make(monkeypatch, late, low, mph=45.0, choice=0):
  c = PushCar(monkeypatch, mph=mph, choice=choice)
  c.shown = Reported(late, low)
  c.engage()
  return c


def settled(c, maximum, low, late=0, seconds=60):
  """It gets there, never passes it by more than what the report hides (and one step while it is a second late), and then leaves
  the lever alone."""
  c.clear()
  c.step(frames=seconds * 100)
  sets = [x[3] for x in c.log if x[2] == ENABLED]
  assert {round(x[5]) for x in c.log} == {maximum}
  assert max(sets) <= maximum + low + (late == 10) and sets[-1] >= maximum - 1
  taps = [x for x in c.sent if x[0] > c.n - 1500]
  assert not taps, "still tapping at the goal"
  signs = [1 if x == UP else -1 for _, x in c.sent if x in (UP, DOWN)]
  assert sum(a != b for a, b in zip(signs, signs[1:], strict=False)) <= 1 + (late == 10)  # one correction, not back and forth


@pytest.mark.parametrize("late", LATE)
@pytest.mark.parametrize("low", LOW)
class TestReadback:
  def test_climbs_back_after_a_slow_car(self, monkeypatch, late, low):
    c = make(monkeypatch, late, low)
    top = round(c.maximum)
    c.accel = -0.4
    while c.speed > 32:
      c.step()
    c.accel = None
    settled(c, top, low, late)

  def test_after_the_accelerator(self, monkeypatch, late, low):
    c = make(monkeypatch, late, low)
    top = round(c.maximum)
    c.pedal = 20.0
    c.step(frames=300)
    c.pedal = 0.0
    c.step(frames=1500)  # cruise takes over at the present speed, above the maximum, and comes down to it
    settled(c, top, low)

  def test_cancel_and_two_pulls(self, monkeypatch, late, low):
    c = make(monkeypatch, late, low)
    c.step(CANCEL, 30)
    c.step(IDLE, 200)
    for lever in (MAIN, IDLE, MAIN, IDLE):
      c.step(lever, 10)
    c.step(frames=300)
    settled(c, round(c.maximum), low)

  def test_quick_taps_by_the_driver(self, monkeypatch, late, low):
    c = make(monkeypatch, late, low)
    top = round(c.maximum)
    for _ in range(4):
      c.step(UP, 20)
      c.step(IDLE, 20)
    c.step(frames=400)
    assert top + 4 - low <= round(c.maximum) <= top + 4
    settled(c, round(c.maximum), low)
