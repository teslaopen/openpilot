"""A car that keeps a speed a little under its set speed: its speedometer and the wheels do not read the same, or cruise
lets some speed go on a climb. It must still reach the speed that is asked for, and slowing down must not get softer."""
import pytest

from opendbc.car.tesla.preap.stalk_acc import DECEL_5, DECEL_SET, RES_ACCEL, StalkACC

MPH = 0.44704


def cruise(under, *, v, goal=55.0, maximum=75.0, seconds=70, stiffness=0.3, units="MPH", acc=None, request=None, learns=True):
  """The car keeps its speed `under` below its set speed. The planner asks for less the closer the car is to the goal.
  Returns speeds and set speeds, all in display units."""
  k = 1.0 if units == "MPH" else 0.621371
  under = under if callable(under) else lambda t, x=under: x
  acc, set_speed, a, speeds, sets = acc or StalkACC(), float(round(v + under(0.0))), 0.0, [], []
  acting, accel = [set_speed] * 25, 0.0
  for i in range(int(seconds * 100)):
    if request:
      accel = request(i / 100, v)
    else:  # as the planner does for a speed limit
      wanted = min(2.0, max(-0.5, (goal - v) * k * MPH - 1.5 * a))
      accel += min(0.01, max(-0.01, wanted - accel))
    button = acc.update(frame=i, active=True, accel=accel, v_ego_units=v, set_speed_units=set_speed, max_speed_units=maximum,
                        speed_units=units, di_cruise_state="ENABLED", gas_pressed=False, brake_pressed=False, a_ego=a)
    if not learns:
      acc.keeps_under = 0.0
    if button is not None:
      set_speed += {RES_ACCEL: 1, DECEL_SET: -1, DECEL_5: -5}[button]
    acting = [*acting[1:], set_speed]
    a += (min(0.65, max(-1.0, stiffness * (acting[0] - under(i / 100) - v) * k)) - a) * 0.01 / 0.7
    v += a * 0.01 / MPH / k
    speeds.append(v)
    sets.append(set_speed)
  return speeds, sets


@pytest.mark.parametrize("stiffness", [0.2, 0.3, 0.5])
@pytest.mark.parametrize("under", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("start", [30, 45, 60])
def test_reaches_the_speed_that_is_asked_for(start, under, stiffness):
  # it used to stay at 53, or run down to the lowest speed cruise has
  speeds, sets = cruise(under, v=start, stiffness=stiffness, seconds=120)
  assert min(speeds) > min(start, 53.5) - 1.0
  assert all(53.4 < v < 56.6 for v in speeds[-1500:])
  assert max(sets) <= 75


@pytest.mark.parametrize("under", [1, 3, 5])
def test_reaches_it_in_kph_too(under):
  speeds, _ = cruise(under, v=70, goal=90, maximum=120, units="KPH")
  assert min(speeds) > 69 and all(87.5 < v < 92.5 for v in speeds[-1500:])


@pytest.mark.parametrize("under", [2, 3, 4])
def test_never_past_the_drivers_maximum(under):
  speeds, sets = cruise(under, v=45, goal=70, maximum=55)
  assert max(sets) == 55 and speeds[-1] == pytest.approx(55 - under, abs=0.3)


def test_after_the_top_of_a_climb():
  speeds, sets = cruise(lambda t: 3.0 if t < 60 else 0.0, v=50, seconds=110)
  assert max(speeds) < 57.5  # sets come down as soon as the car picks up speed
  assert speeds[-1] < 56.6 and max(sets) <= 59


@pytest.mark.parametrize("under", [-3, 0, 3])
@pytest.mark.parametrize("hard", [-0.3, -0.6, -1.0])
def test_slowing_down_is_never_softer(under, hard):
  request = lambda t, v: 0.0 if t < 20 else hard
  known, sets = cruise(under, v=60, seconds=28, request=request)
  before, sets_before = cruise(under, v=60, seconds=28, request=request, learns=False)
  assert all(a <= b + 0.05 for a, b in zip(known, before, strict=True))
  assert all(a <= b for a, b in zip(sets, sets_before, strict=True))


def test_no_step_the_wrong_way():
  # climbing, and the car does not pick up speed yet: the first seconds, before the gap is known
  _, sets = cruise(3, v=45, seconds=5)
  assert min(sets) == 48


@pytest.mark.parametrize("under", [-3, -1, 0, 0.4])
def test_other_cars_drive_as_before(under):
  # also one that reports its set speed one lower than it is
  assert cruise(under, v=45) == cruise(under, v=45, learns=False)


def test_forgotten_when_cruise_goes_off():
  acc = StalkACC()
  cruise(3, v=55, acc=acc, seconds=20)
  assert acc.keeps_under > 2.5
  acc.update(frame=2000, active=True, accel=0.0, v_ego_units=55.0, set_speed_units=58.0, max_speed_units=75.0, speed_units="MPH",
             di_cruise_state="STANDBY", gas_pressed=False, brake_pressed=False, a_ego=0.0)
  assert acc.keeps_under == 0.0
