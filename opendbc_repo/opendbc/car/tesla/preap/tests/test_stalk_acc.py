"""Simulated stalk-ACC: lead approach/follow/clear/resume, caps, overrides."""
from opendbc.car.tesla.preap.stalk_acc import StalkACC, DECEL_SET, RES_ACCEL


def run(acc, frames, *, accel, v_ego, set_speed, max_speed=65.0, start=0, **kw):
  """Step the controller; stock cruise obeys each step (readback moves)."""
  steps = []
  for i in range(frames):
    btn = acc.update(frame=start + i, active=True, accel=accel,
                     v_ego_units=v_ego, set_speed_units=set_speed,
                     max_speed_units=max_speed, speed_units="MPH",
                     di_cruise_state="ENABLED", gas_pressed=False,
                     brake_pressed=False, **kw)
    if btn is not None:
      steps.append((start + i, btn))
      set_speed += -1 if btn == DECEL_SET else 1
  return steps, set_speed


def test_lead_approach_steps_down():
  steps, set_speed = run(StalkACC(), 300, accel=-0.8, v_ego=65.0, set_speed=65.0)
  assert steps and all(b == DECEL_SET for _, b in steps)
  assert set_speed < 65.0
  # rate limited: no two steps closer than 50 frames at this decel
  assert all(b - a >= 50 for (a, _), (b, _) in zip(steps, steps[1:]))


def test_follow_steady_holds():
  steps, set_speed = run(StalkACC(), 500, accel=0.0, v_ego=45.0, set_speed=45.0)
  assert steps == [] and set_speed == 45.0


def test_clear_resumes_toward_max_never_above():
  # ego tracks set speed as stock cruise accelerates the car
  acc, set_speed, steps = StalkACC(), 45.0, []
  for i in range(3000):
    btn = acc.update(frame=i, active=True, accel=0.8, v_ego_units=set_speed,
                     set_speed_units=set_speed, max_speed_units=65.0,
                     speed_units="MPH", di_cruise_state="ENABLED",
                     gas_pressed=False, brake_pressed=False)
    if btn is not None:
      steps.append((i, btn)); set_speed += 1
  assert steps and all(b == RES_ACCEL for _, b in steps)
  assert set_speed == 65.0  # capped exactly at driver max


def test_never_steps_below_cruise_minimum():
  acc, set_speed = StalkACC(), 30.0
  for i in range(3000):
    btn = acc.update(frame=i, active=True, accel=-1.5, v_ego_units=set_speed,
                     set_speed_units=set_speed, max_speed_units=65.0,
                     speed_units="MPH", di_cruise_state="ENABLED",
                     gas_pressed=False, brake_pressed=False)
    if btn is not None:
      set_speed -= 1
  assert set_speed == 18.0  # MPH stock-cruise floor; driver must brake below


def test_unanswered_steps_pause():
  acc = StalkACC()
  steps = []
  for i in range(2000):  # readback never moves: cruise not listening
    btn = acc.update(frame=i, active=True, accel=-0.8, v_ego_units=65.0,
                     set_speed_units=65.0, max_speed_units=65.0,
                     speed_units="MPH", di_cruise_state="ENABLED",
                     gas_pressed=False, brake_pressed=False)
    if btn is not None:
      steps.append(i)
  # 4 steps, 5 s pause, then it may retry -- never a runaway stream
  assert steps[:4] == [0, 50, 100, 150]
  assert steps[4] - steps[3] >= 500  # pause, then bounded retry


def test_overrides_stop_stepping():
  for kw in ({"gas_pressed": True}, {"brake_pressed": True}):
    acc = StalkACC()
    btn = acc.update(frame=1000, active=True, accel=-1.0, v_ego_units=65.0,
                     set_speed_units=65.0, max_speed_units=65.0,
                     speed_units="MPH", di_cruise_state="ENABLED",
                     **{"gas_pressed": False, "brake_pressed": False, **kw})
    assert btn is None
  acc = StalkACC()
  assert acc.update(frame=1000, active=True, accel=-1.0, v_ego_units=65.0,
                    set_speed_units=65.0, max_speed_units=65.0,
                    speed_units="MPH", di_cruise_state="STANDBY",
                    gas_pressed=False, brake_pressed=False) is None
  assert acc.update(frame=1000, active=False, accel=-1.0, v_ego_units=65.0,
                    set_speed_units=65.0, max_speed_units=65.0,
                    speed_units="MPH", di_cruise_state="ENABLED",
                    gas_pressed=False, brake_pressed=False) is None


def test_driver_stalk_wins():
  acc = StalkACC()
  acc.note_driver_stalk(frame=100)
  steps, _ = run(acc, 200, accel=-0.8, v_ego=65.0, set_speed=65.0, start=100)
  assert steps == []  # 3 s driver-wins pause covers the window


def test_kph_units():
  acc = StalkACC()
  btn = acc.update(frame=1000, active=True, accel=-0.8, v_ego_units=100.0,
                   set_speed_units=100.0, max_speed_units=100.0,
                   speed_units="KPH", di_cruise_state="ENABLED",
                   gas_pressed=False, brake_pressed=False)
  assert btn == DECEL_SET


def _upd(acc, frame, accel, set_speed, v_ego=30.0):
  return acc.update(frame=frame, active=True, accel=accel, v_ego_units=v_ego,
                    set_speed_units=set_speed, max_speed_units=65.0,
                    speed_units="MPH", di_cruise_state="ENABLED",
                    gas_pressed=False, brake_pressed=False)


def test_brake_now_at_floor_hard_decel():
  acc = StalkACC()
  _upd(acc, 0, accel=-1.5, set_speed=18.0)  # at 18 mph floor
  assert acc.brake_now
  _upd(acc, 1, accel=0.0, set_speed=18.0)   # demand gone: clears
  assert not acc.brake_now


def test_no_brake_now_when_steps_can_still_slow():
  acc = StalkACC()
  _upd(acc, 0, accel=-1.5, set_speed=45.0, v_ego=45.0)
  assert not acc.brake_now


def test_brake_now_readback_dead():
  acc = StalkACC()
  # steps go unanswered: readback never moves from 45
  for i in range(0, 2000, 10):
    _upd(acc, i, accel=-1.5, set_speed=45.0, v_ego=45.0)
  assert acc.brake_now


def test_brake_now_unknown_readback_hard_decel():
  acc = StalkACC()
  acc.update(frame=0, active=True, accel=-1.5, v_ego_units=45.0,
             set_speed_units=None, max_speed_units=65.0, speed_units="MPH",
             di_cruise_state="ENABLED", gas_pressed=False, brake_pressed=False)
  assert acc.brake_now


def test_brake_now_gap_sustained():
  acc = StalkACC()
  for i in range(60):
    acc.update(frame=i, active=True, accel=-1.5, v_ego_units=65.0,
               set_speed_units=65.0, max_speed_units=65.0, speed_units="MPH",
               di_cruise_state="ENABLED", gas_pressed=False, brake_pressed=False, a_ego=0.0)
  assert acc.brake_now


def test_no_brake_now_while_speeding_up():
  # Logged on the car: cruise had just come on and pulled harder than planned,
  # and the driver was told to brake although the planner wanted +0.8.
  acc = StalkACC()
  for i in range(200):
    acc.update(frame=i, active=True, accel=0.8, v_ego_units=21.0,
               set_speed_units=18.0, max_speed_units=42.0, speed_units="MPH",
               di_cruise_state="ENABLED", gas_pressed=False, brake_pressed=False, a_ego=1.8)
    assert not acc.brake_now


def test_hard_decel_steps_respect_panda_rate_limit():
  # TX happens on 100 ms slots; the panda refuses steps under 200 ms apart.
  acc = StalkACC()
  slots, set_speed = [], 60.0
  for i in range(1000, 1400):
    if _upd(acc, i, accel=-1.5, set_speed=set_speed, v_ego=60.0) is not None:
      slots.append(-(-i // 10) * 10)
      set_speed -= 1.0
  assert len(slots) > 5
  assert min(b - a for a, b in zip(slots, slots[1:], strict=False)) > 20


def _brake(acc, frame, a_ego, accel=-0.9):
  acc.update(frame=frame, active=True, accel=accel, v_ego_units=45.0,
             set_speed_units=45.0 - frame // 50, max_speed_units=65.0, speed_units="MPH",
             di_cruise_state="ENABLED", gas_pressed=False, brake_pressed=False, a_ego=a_ego)
  return acc.brake_now


def test_brake_now_stops_once_slowdown_is_delivered():
  acc = StalkACC()
  assert not any(_brake(acc, i, a_ego=0.0) for i in range(45))
  assert all([_brake(acc, i, a_ego=0.0) for i in range(45, 150)][10:])      # nothing delivered: stays on
  assert all(_brake(acc, i, a_ego=-0.4) for i in range(150, 250))    # not enough yet: stays on
  assert not [_brake(acc, i, a_ego=-0.8) for i in range(250, 300)][-1]  # delivered: off
