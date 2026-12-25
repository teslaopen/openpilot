"""A pull of the stalk that gives steering alone, or nothing, says why (the NAPPullAnswer option)."""
import pytest

from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.tests.test_regen_drop import ENABLED, IDLE, MAIN, STANDBY, Car

CANCEL = 1


@pytest.fixture
def make(monkeypatch):
  def car(on=True, **kw):
    monkeypatch.setattr(NAPConf, "pull_answer", property(lambda self: on))
    c = Car(monkeypatch, **kw)
    c.step(frames=20)
    return c
  return car


def pull(c, gap=10, times=2):
  """Pulls, and everything said until a second after the last one."""
  said = []
  for i in range(times):
    for lever, frames in ((MAIN, 10), (IDLE, gap if i < times - 1 else 100)):
      for _ in range(frames):
        said.append(str(c.step(lever=lever).preapPullAnswer))
  return [x for i, x in enumerate(said) if i == 0 or x != said[i - 1]]


def test_nothing_to_say_when_it_works(make):
  c = make()
  assert pull(c) == ["none"]
  assert c.cruise == ENABLED and c.CS.preapStockCruiseOn


def test_one_pull_is_steering_on_purpose(make):
  c = make()
  assert pull(c, times=1) == ["none"] and c.CS.cruiseState.enabled and not c.CS.preapStockCruiseOn


@pytest.mark.parametrize("gap, answer", [(25, "none"), (45, "tooLate"), (120, "tooLate"), (200, "none")])
def test_second_pull_too_late(make, gap, answer):
  c = make()
  assert pull(c, gap=gap)[-1] == answer
  assert (c.cruise == ENABLED) == (gap == 25)
  assert str(c.step(frames=250).preapPullAnswer) == "none"  # 3 s are enough


def test_the_next_good_pull_ends_it(make):
  c = make()
  assert pull(c, gap=60)[-1] == "tooLate"
  assert pull(c)[-1] == "none" and c.cruise == ENABLED


def test_a_push_away_ends_it(make):
  c = make()
  pull(c, gap=60)
  assert str(c.step(lever=CANCEL, frames=5).preapPullAnswer) == "none"
  assert not c.CS.cruiseState.enabled


def test_too_slow(make):
  c = make(mph=10)
  assert pull(c)[-1] == "tooSlow"
  assert c.cruise == STANDBY and c.CS.cruiseState.enabled


def test_braking_is_known(make):
  c = make(mph=10)
  c.brake = True
  assert pull(c) == ["none"]


def test_not_in_drive(make):
  c = make(mph=0)
  c.gear = 3
  assert pull(c)[-1] == "notInDrive"
  assert c.CS.cruiseState.enabled and c.cruise == STANDBY


def test_gear_unknown(make):
  c = make()
  c.gear = 7
  c.step(frames=100)
  assert pull(c, times=1)[-1] == "gearUnknown"
  assert not c.CS.cruiseState.enabled


def test_off_says_nothing(make):
  for kw, gear in (({}, 4), ({"mph": 10}, 4), ({"mph": 0}, 3)):
    c = make(on=False, **kw)
    c.gear = gear
    assert pull(c, gap=60 if gear == 4 and not kw else 10) == ["none"]
