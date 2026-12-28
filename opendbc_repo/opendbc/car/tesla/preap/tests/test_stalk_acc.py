"""Simulated stalk-ACC: lead approach/follow/clear/resume, caps, overrides."""
import math

import pytest

from opendbc.car.tesla.preap.cruise_tune import TUNE_LIMITS, CruiseTune
from opendbc.car.tesla.preap.stalk_acc import DECEL_5, DECEL_SET, RES_ACCEL, StalkACC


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


def test_holding_the_gap_sets_its_speed():
  def ends(follow_speed, set_speed=65.0, accel=0.0, frames=1500, v_ego=65.0, **kw):
    return run(StalkACC(), frames, accel=accel, v_ego=v_ego, set_speed=set_speed, follow_speed=follow_speed, **kw)
  assert ends(67.2, max_speed=75.0)[1] == 67.0
  assert ends(63.0)[1] == 63.0
  assert ends(65.7)[0] == ends(64.3)[0] == []       # a car between two whole mph: no step for every shake
  assert ends(90.0, max_speed=90.0)[1] <= 68.0      # never far ahead of the car
  assert ends(67.0, max_speed=66.0)[1] == 66.0      # nor over the driver's maximum
  assert ends(66.0, accel=-0.8)[1] < 64.0           # slowing that the planner wants always counts
  assert ends(float("nan"))[0] == ends(0.0)[0] == []
  steps = ends(60.0)[0]
  assert all(b - a >= 50 for (a, _), (b, _) in zip(steps, steps[1:]))


def test_one_step_back_only_after_a_while():
  acc = StalkACC()
  up, set_speed = run(acc, 10, accel=0.0, v_ego=65.0, set_speed=65.0, max_speed=75.0, follow_speed=66.0)
  back, _ = run(acc, 200, accel=0.0, v_ego=65.0, set_speed=set_speed, max_speed=75.0, start=10, follow_speed=65.0)
  assert len(up) == len(back) == 1 and back[0][0] - up[0][0] >= 80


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


def hard(acc, frames, *, accel=-2.0, a_ego=0.0, v_ego=60.0, set_speed=60.0, cruise="ENABLED", start=1000, units="MPH", **kw):
  """Steady inputs. Returns the frames that asked for a cancel and those that sent a step."""
  kw = {"gas_pressed": False, "brake_pressed": False, **kw}
  cancels, steps = [], []
  for i in range(start, start + frames):
    btn = acc.update(frame=i, active=True, accel=accel, v_ego_units=v_ego, set_speed_units=set_speed, max_speed_units=70.0,
                     speed_units=units, di_cruise_state=cruise, a_ego=a_ego, **kw)
    if acc.cancel_request:
      cancels.append(i)
      assert btn is None
    if btn is not None:
      steps.append(i)
  return cancels, steps


def test_hard_slowdown_cancels_cruise_once_and_stops_stepping():
  acc = StalkACC()
  cancels, _ = hard(acc, 60)
  assert cancels == [1029] and acc.regen_drop  # 0.3 s of it
  # cruise is off: no step may follow, it could switch cruise back on
  assert hard(acc, 1000, cruise="STANDBY", start=1060, a_ego=-1.5) == ([], [])
  assert acc.regen_drop


def test_spikes_and_ordinary_slowing_keep_cruise():
  acc = StalkACC()
  for k in range(20):  # one bad planner frame (50 ms) every half second
    assert hard(acc, 5, accel=-3.5, start=1000 + 50 * k)[0] == []
    assert hard(acc, 45, accel=-0.2, a_ego=-0.2, start=1005 + 50 * k)[0] == []
  assert hard(StalkACC(), 60, accel=-1.4)[0] == []                 # a car cutting in at the same speed
  assert hard(StalkACC(), 60, accel=-1.5, a_ego=-1.3)[0] == []     # steps already deliver it


def test_slowing_at_the_cruise_minimum_cancels():
  # Rolling up to a light: cruise holds 18 mph and cannot be set lower.
  acc = StalkACC()
  assert hard(acc, 60, accel=-0.7, v_ego=18.5, set_speed=18.0)[0] == [1049]
  assert hard(StalkACC(), 300, accel=-0.3, v_ego=18.5, set_speed=18.0)[0] == []  # following slow traffic
  assert hard(StalkACC(), 60, accel=-0.7, v_ego=29.5, set_speed=29.0, units="KPH")[0] == [1049]


def test_brake_now_survives_our_own_cancel():
  acc = StalkACC()
  hard(acc, 60)
  assert acc.brake_now
  for i in range(300):  # regen is not enough: no gap in the warning
    hard(acc, 1, cruise="STANDBY", accel=-3.0, a_ego=-1.5, start=1060 + i)
    assert acc.brake_now
  hard(acc, 40, cruise="STANDBY", accel=-1.4, a_ego=-1.5, start=1400)  # now it is
  assert not acc.brake_now and acc.regen_drop
  hard(acc, 1, cruise="STANDBY", accel=-1.4, a_ego=-1.5, v_ego=19.0, start=1500)  # regen fades here
  assert acc.brake_now


def test_driver_takes_over_from_a_hard_slowdown():
  for foot in ("gas_pressed", "brake_pressed"):
    for cruise in ("ENABLED", "STANDBY"):  # before and after cruise reacts to the cancel
      acc = StalkACC()
      hard(acc, 60)
      assert hard(acc, 200, cruise=cruise, start=1060, **{foot: True}) == ([], [])
      assert not acc.brake_now
      # with cruise off the accelerator only pauses the return of cruise
      assert acc.regen_drop == (foot == "gas_pressed" and cruise == "STANDBY")


def after_drop(accel, *, v_ego=55.0, frames=400, acc=None, start=1200, **kw):
  """Frames at which cruise is asked to come back after our own cancel."""
  if acc is None:
    acc = StalkACC()
    hard(acc, 60)
    hard(acc, 100, cruise="STANDBY", start=1060, a_ego=-1.5)
  frame_kw = dict(active=True, max_speed_units=70.0, speed_units="MPH", di_cruise_state="STANDBY",
                  gas_pressed=False, brake_pressed=False, a_ego=-1.0) | kw
  frames_on = []
  for i in range(start, start + frames):
    acc.update(frame=i, accel=accel, v_ego_units=v_ego, set_speed_units=50.0, **frame_kw)
    if acc.resume_request:
      frames_on.append(i - start)
  return frames_on, acc


def test_cruise_comes_back_once_no_slowing_is_wanted():
  frames_on, _ = after_drop(0.4)
  assert len(frames_on) >= 1 and 55 <= frames_on[0] <= 65  # after 0.6 s
  assert after_drop(-0.2)[0] == []                 # still slowing
  assert after_drop(0.4, v_ego=19.0)[0] == []      # too slow for cruise
  assert after_drop(0.4, max_speed_units=None)[0] == []
  assert after_drop(0.4, gas_pressed=True)[0] == []
  assert len(after_drop(0.4, frames=3000)[0]) == 3  # a cruise that ignores it is not asked forever


def test_cruise_does_not_come_back_after_brake_stalk_or_a_long_time():
  _, acc = after_drop(-1.0, frames=10, brake_pressed=True)
  assert after_drop(0.4, acc=acc, start=1300)[0] == []
  _, acc = after_drop(-1.0, frames=10)
  acc.note_driver_stalk(1210)
  assert after_drop(0.4, acc=acc, start=1300)[0] == []
  _, acc = after_drop(-1.0, frames=6200)
  assert after_drop(0.4, acc=acc, start=7500)[0] == []
  _, acc = after_drop(0.4, frames=300, gas_pressed=True)  # but it does after the accelerator
  assert after_drop(0.4, acc=acc, start=1600)[0]


def drive(accel, *, frames=2500, v=50.0, units="MPH", stiffness=0.3, lag=0.7, tune=None):
  """A car that answers the set speed. Returns tap frames, accelerations and the last speed."""
  k = 1.0 if units == "MPH" else 0.621371
  acc, set_speed, a, taps, accels = StalkACC(tune), v, 0.0, [], []
  for i in range(frames):
    btn = acc.update(frame=i, active=True, accel=accel(i) if callable(accel) else accel, v_ego_units=v,
                     set_speed_units=set_speed, max_speed_units=200.0, speed_units=units, di_cruise_state="ENABLED",
                     gas_pressed=False, brake_pressed=False, a_ego=a)
    if btn is not None:
      set_speed += {RES_ACCEL: 1, DECEL_SET: -1, DECEL_5: -5}[btn]
      taps.append(i)
    a += (min(0.65, max(-0.65, stiffness * (set_speed - v) * k)) - a) * 0.01 / lag
    v += a * 0.01 / 0.44704 / k
    accels.append(a)
  return taps, accels, v


@pytest.mark.parametrize("units", ["MPH", "KPH"])
@pytest.mark.parametrize("stiffness, lag", [(0.3, 0.7), (0.5, 0.4)])
def test_next_tap_goes_out_while_the_last_one_still_pulls(units, stiffness, lag):
  # 0.45 m/s^2 for a while: with 1.6 s between taps the push of each one faded first
  taps, accels, _ = drive(0.45, units=units, stiffness=stiffness, lag=lag)
  assert max(b - a for a, b in zip(taps, taps[1:], strict=False)) <= 130
  between = accels[taps[3]:taps[-1]]
  assert min(between) > 0.2 and max(between) - min(between) < 0.36


def test_taps_follow_the_measured_speed():
  # a car that answers more softly gets its next tap later than a stiff one
  rate = lambda stiffness, lag: len(drive(0.3, stiffness=stiffness, lag=lag)[0])
  assert rate(0.5, 0.4) > rate(0.3, 0.7) >= rate(0.15, 1.2)


def test_speed_change_starts_gently_and_ends_without_overshoot():
  taps, accels, v = drive(lambda i: 0.4 if i < 900 else 0.0)
  jerk = [abs(b - a) / 0.1 for a, b in zip(accels[::10], accels[10::10], strict=False)]
  assert max(jerk) < 0.45  # what one tap does
  assert min(accels) > -0.02 and not [t for t in taps if t > 1000]


def test_steady_following_ignores_a_shaky_request():
  taps, _, _ = drive(lambda i: 0.16 * math.sin(i / 100), frames=6000)
  assert len(taps) == 0


def test_real_slowdowns_are_not_shaped():
  assert run(StalkACC(), 300, accel=-0.8, v_ego=65.0, set_speed=65.0, a_ego=0.0)[0][0][0] == 0
  assert len(run(StalkACC(), 300, accel=-0.8, v_ego=65.0, set_speed=65.0, a_ego=0.0)[0]) >= 4
  assert len(run(StalkACC(), 800, accel=-0.32, v_ego=65.0, set_speed=65.0, a_ego=0.0)[0]) >= 2


def test_five_mph_steps_only_when_asked_for():
  steps = lambda **kw: run(StalkACC(CruiseTune(**kw)), 40, accel=-1.4, v_ego=65.0, set_speed=65.0, a_ego=0.0)[0]
  assert {b for _, b in steps()} == {DECEL_SET}
  assert steps(five_down=1)[0][1] == DECEL_5
  taps, _, _ = drive(-1.4, frames=600, tune=CruiseTune(five_down=1))
  assert min(b - a for a, b in zip(taps, taps[1:], strict=False)) >= 60  # the panda wants 0.5 s
  # never under what cruise holds
  acc = StalkACC(CruiseTune(five_down=1))
  assert run(acc, 40, accel=-1.4, v_ego=22.0, set_speed=22.0, a_ego=0.0)[0][0][1] == DECEL_SET


def test_set_speed_far_below_the_car_comes_back_up_quickly():
  steps, set_speed = run(StalkACC(), 400, accel=0.3, v_ego=65.0, set_speed=56.0, a_ego=-0.5)
  assert set_speed >= 63.0 and all(b == RES_ACCEL for _, b in steps)


def test_no_steps_while_cruise_is_being_switched_on():
  assert run(StalkACC(), 300, accel=-1.0, v_ego=65.0, set_speed=65.0, hold_steps=True)[0] == []


def test_driver_switching_cruise_back_on_is_respected():
  acc = StalkACC()
  hard(acc, 60)
  hard(acc, 100, cruise="STANDBY", start=1060, a_ego=-1.5)
  cancels, steps = hard(acc, 500, accel=0.5, start=1160, set_speed=50.0, v_ego=50.0)
  assert cancels == [] and steps and not acc.regen_drop


def test_ignored_cancel_is_repeated_slowly():
  # The panda takes one of our cancels per second as our own echo. Any faster
  # and an echo would count as the driver's cancel and drop steering.
  acc = StalkACC()
  cancels, steps = hard(acc, 3000)
  assert len(cancels) == 5 and min(b - a for a, b in zip(cancels, cancels[1:], strict=False)) > 110
  assert not [s for s in steps if s > cancels[0]]
  assert acc.brake_now
  assert hard(StalkACC(), 200, cancel_allowed=False)[0] == []  # another cancel just went out


def _settled_set(accel, *, a_ego, v_ego=60.0, set_speed=60.0, units="MPH", max_speed=200.0, frames=3000):
  """Where the set speed ends up when the car keeps this speed and acceleration."""
  acc = StalkACC()
  for i in range(frames):
    btn = acc.update(frame=i, active=True, accel=accel, v_ego_units=v_ego, set_speed_units=set_speed,
                     max_speed_units=max_speed, speed_units=units, di_cruise_state="ENABLED",
                     gas_pressed=False, brake_pressed=False, a_ego=a_ego)
    if btn is not None:
      set_speed += -1 if btn == DECEL_SET else 1
  return set_speed


def test_speeding_up_asks_cruise_for_what_was_planned():
  # stock cruise gives about 0.3 m/s^2 per mph: 0.6 needs 2 mph, not 5
  assert _settled_set(0.6, a_ego=0.6) - 60 <= 2
  assert _settled_set(2.0, a_ego=0.0, frames=450) - 60 <= 3
  # not one mph faster for seconds on end: the car keeps less than its set speed (test_keeps_speed.py)
  assert _settled_set(2.0, a_ego=0.0) - 60 <= 6
  # a car measured to be twice as stiff needs half as much
  _, soft, _ = drive(0.8, stiffness=0.5)
  _, known, _ = drive(0.8, stiffness=0.5, tune=CruiseTune(gain_up=0.5))
  assert sum(known[1000:]) < sum(soft[1000:])


def test_slowdowns_aim_at_least_three_seconds_ahead():
  for accel in (-0.3, -0.5, -0.8, -1.2):
    assert _settled_set(accel, a_ego=accel) - 60 <= round(accel * 3 * 2.23694) + 1


def test_small_requests_do_not_move_the_set_speed():
  for accel in (-0.08, -0.05, 0.05, 0.09):
    assert _settled_set(accel, a_ego=0.0) == 60


def test_reaches_the_drivers_own_speed():
  assert _settled_set(0.25, a_ego=0.0, v_ego=69.5, set_speed=69.0, max_speed=70.0) == 70


def test_speeding_up_is_limited():
  # as before about 1 mph per second on the highway, a little more at town speeds
  for units, k in (("MPH", 1.0), ("KPH", 0.621371)):
    fast, slow = drive(0.8, v=60.0 / k, units=units), drive(0.8, v=30.0 / k, units=units, frames=1200)
    assert 0.35 < sum(fast[1][1000:]) / 1500 < 0.56
    assert max(slow[1]) < 0.66


def test_cancels_when_cruise_holds_regen_back():
  # told to slow by 5 mph or more, giving 0.65 m/s^2 when 1.0 is wanted: lifting off gives more
  assert hard(StalkACC(), 200, accel=-1.0, a_ego=-0.65, set_speed=54.0)[0] == [1149]  # 1.5 s of it
  assert hard(StalkACC(), 200, accel=-1.0, a_ego=-0.65, v_ego=100.0, set_speed=90.0, units="KPH")[0] == [1149]


def test_cruise_stays_on_when_a_cancel_gains_nothing():
  kw = {"accel": -1.0, "a_ego": -0.65, "set_speed": 54.0}
  assert hard(StalkACC(), 140, **kw)[0] == []                            # not long enough
  assert hard(StalkACC(), 300, **{**kw, "accel": -0.75})[0] == []        # ordinary slowing
  assert hard(StalkACC(), 300, **{**kw, "a_ego": -0.75})[0] == []        # it delivers
  for a_ego, request in (
    (-1.0, lambda i: -1.4),                                                      # as much regen as there is at 60 mph
    (-0.65, lambda i: -1.45 if i < 100 else min(-1.45 + 0.004 * (i - 100), 0)),  # a car cut in at our speed: eases by itself
  ):
    acc, set_speed = StalkACC(), 54.0
    for i in range(300):  # cruise answers each step
      cancels, steps = hard(acc, 1, accel=request(i), a_ego=a_ego, set_speed=set_speed, start=1000 + i)
      assert cancels == []
      set_speed -= len(steps)


def test_saved_tune_is_checked():
  assert CruiseTune.from_json(None) == CruiseTune.from_json("") == CruiseTune.from_json("[1]") == CruiseTune()
  tune = CruiseTune.from_json('{"gain_down": 0.34, "lag_s": 99, "delay_s": "x", "max_up": NaN, "jerk_up": true, "other": 1}')
  assert tune == CruiseTune(gain_down=0.34, lag_s=TUNE_LIMITS["lag_s"][1])
  assert CruiseTune.from_json({"five_down": 1}).five_down == 1
  assert all(lo <= getattr(CruiseTune(), name) <= hi for name, (lo, hi) in TUNE_LIMITS.items())
