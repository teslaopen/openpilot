#!/usr/bin/env python3
"""Tests for Pre-AP engagement FSM, specifically the brake paths.

The panda safety layer hardcodes brake_pressed=false for Pre-AP (tesla_preap.h:340).
Brake behaviour is handled here in the Python layer via the PreAPEngagement FSM.
"Steering stays on" is on by default: brake drops speed control and steering
stays, subject to the keep / pause-below-speed / off brake behaviour setting.
Switched off, brake turns steering and speed control off.
"""
import unittest

from opendbc.car.tesla.preap.engagement import PreAPEngagement
from opendbc.car.tesla.preap.nap_params import BRAKE_KEEP_STEERING, DEFAULTS, NAPParamKeys


class TestPreAPBrakeDisengage(unittest.TestCase):
  """Brake behaviour with "Steering stays on" on (default) and off."""

  def _make_engagement(self, double_pull=False):
    return PreAPEngagement(double_pull_enabled=double_pull, double_pull_window_ms=750)

  def _engage_single_pull(self, eng, use_pedal=True):
    self._engage(eng, 1000, use_pedal)

  def _engage(self, eng, t, use_pedal):
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,  # MAIN rising edge
      curr_time_ms=t, v_ego=10.0, speed_units="KPH",
      use_pedal=use_pedal, pedal_long_allowed=use_pedal,
      long_control_allowed=True, real_brake_pressed=False)

  def _brake(self, eng, t=2000, v_ego=10.0, use_pedal=True, pressed=True, **kw):
    eng.process_buttons(
      cruise_buttons=0, prev_cruise_buttons=0,
      curr_time_ms=t, v_ego=v_ego, speed_units="KPH",
      use_pedal=use_pedal, pedal_long_allowed=use_pedal,
      long_control_allowed=True, real_brake_pressed=pressed, **kw)

  def test_default_is_steering_stays_on(self):
    assert DEFAULTS[NAPParamKeys.STEERING_STAYS_ON] is True
    assert DEFAULTS[NAPParamKeys.STEERING_BRAKE_BEHAVIOR] == BRAKE_KEEP_STEERING
    for use_pedal in (True, False):
      eng = self._make_engagement()
      self._engage_single_pull(eng, use_pedal=use_pedal)
      self._brake(eng, use_pedal=use_pedal)
      self.assertTrue(eng.cruiseEnabled)

  def test_switched_off_brake_turns_everything_off_pedal(self):
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=True)
    self._brake(eng, steering_stays_on=False)
    self.assertFalse(eng.cruiseEnabled)
    self.assertFalse(eng.enableLongControl)
    self.assertFalse(eng.enableJustCC)

  def test_switched_off_brake_turns_everything_off_no_pedal(self):
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=False)
    self.assertTrue(eng.cruiseEnabled)
    self._brake(eng, use_pedal=False, steering_stays_on=False)
    self.assertFalse(eng.cruiseEnabled)
    self.assertFalse(eng.enableLongControl)

  def test_keep_drops_the_pedal_only(self):
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=True)
    self._brake(eng, use_pedal=True, steering_stays_on=True, brake_behavior=0)
    self.assertTrue(eng.cruiseEnabled)
    self.assertFalse(eng.enableLongControl, "Speed control drops on brake")
    self.assertTrue(eng.enableJustCC)

  def test_keep_without_a_pedal_box_leaves_stalk_following_armed(self):
    # The car's own cruise goes off with the brake. Following brings it back after
    # a stop at a light, and only if this state is left alone (test_stop_return.py).
    states = []
    for pressed in (True, False):
      eng = self._make_engagement(double_pull=True)
      for t in (1000, 1300):
        self._engage(eng, t, use_pedal=False)
      self.assertTrue(eng.cruiseEnabled and eng.enableLongControl)
      self._brake(eng, use_pedal=False, pressed=pressed, steering_stays_on=True, brake_behavior=0)
      states.append({k: v for k, v in vars(eng).items() if k not in ("preap_brake_pressed_prev", "kept_max_units", "kept_max_until_ms")})
      self.assertEqual(eng.kept_max_units, eng.driver_max_units if pressed else None)  # for a pull after the brake
    self.assertEqual(*states)

  def test_steering_stays_on_brake_behavior_off(self):
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=True)
    self._brake(eng, steering_stays_on=True, brake_behavior=2)
    self.assertFalse(eng.cruiseEnabled)
    self.assertFalse(eng.enableLongControl)

  def test_steering_stays_on_pause_below_speed(self):
    # Brake at 20 m/s with a 7 m/s pause speed: steering stays while the
    # brake is held, then ends once speed falls to the pause speed.
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=False)
    self._brake(eng, v_ego=20.0, use_pedal=False, steering_stays_on=True,
                brake_behavior=1, steering_pause_speed_ms=7.0)
    self.assertTrue(eng.cruiseEnabled)
    self._brake(eng, t=3000, v_ego=10.0, use_pedal=False, steering_stays_on=True,
                brake_behavior=1, steering_pause_speed_ms=7.0)
    self.assertTrue(eng.cruiseEnabled, "Still above pause speed, brake held: steering stays")
    self._brake(eng, t=4000, v_ego=7.0, use_pedal=False, steering_stays_on=True,
                brake_behavior=1, steering_pause_speed_ms=7.0)
    self.assertFalse(eng.cruiseEnabled, "Brake held at pause speed: steering off")

  def test_steering_stays_on_pause_brake_at_low_speed_turns_off(self):
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=False)
    self._brake(eng, v_ego=5.0, use_pedal=False, steering_stays_on=True,
                brake_behavior=1, steering_pause_speed_ms=7.0)
    self.assertFalse(eng.cruiseEnabled)

  def test_pause_releasing_brake_disarms(self):
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=False)
    self._brake(eng, v_ego=20.0, use_pedal=False, steering_stays_on=True,
                brake_behavior=1, steering_pause_speed_ms=7.0)
    self._brake(eng, t=3000, v_ego=20.0, use_pedal=False, pressed=False,
                steering_stays_on=True, brake_behavior=1, steering_pause_speed_ms=7.0)
    # Rolling down through the pause speed with the brake released keeps steering.
    self._brake(eng, t=4000, v_ego=5.0, use_pedal=False, pressed=False,
                steering_stays_on=True, brake_behavior=1, steering_pause_speed_ms=7.0)
    self.assertTrue(eng.cruiseEnabled)

  def test_brake_only_on_rising_edge(self):
    # Holding brake should not repeatedly disengage — only rising edge matters.
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=True)
    eng.preap_brake_pressed_prev = True
    self._brake(eng)
    self.assertTrue(eng.cruiseEnabled)
    self.assertTrue(eng.enableLongControl)

  def test_brake_disengage_then_reengage(self):
    eng = self._make_engagement()
    self._engage_single_pull(eng, use_pedal=True)
    self._brake(eng, steering_stays_on=False)
    self.assertFalse(eng.cruiseEnabled)
    self._brake(eng, t=3000, pressed=False)
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=4000, v_ego=10.0, speed_units="KPH",
      use_pedal=True, pedal_long_allowed=True,
      long_control_allowed=True, real_brake_pressed=False)
    self.assertTrue(eng.cruiseEnabled)
    self.assertTrue(eng.enableLongControl)

  def test_brake_while_not_engaged_does_nothing(self):
    eng = self._make_engagement()
    self._brake(eng)
    self.assertFalse(eng.cruiseEnabled)
    self.assertFalse(eng.enableLongControl)


class TestNoPedalCCEngage(unittest.TestCase):
  """Tests for no-pedal stock CC engage: DI state gating, double-pull behavior."""

  def _make_engagement(self):
    return PreAPEngagement(double_pull_enabled=True, double_pull_window_ms=750)

  def _double_pull(self, eng, t1=1000, t2=1400, di_cruise_state="OFF"):
    """Simulate a double-pull in no-pedal mode."""
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=t1, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state=di_cruise_state)
    eng.process_buttons(
      cruise_buttons=0, prev_cruise_buttons=2,
      curr_time_ms=t1 + 50, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state=di_cruise_state)
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=t2, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state=di_cruise_state)
    return eng

  def test_double_pull_di_off_engage_needed_set_anyway(self):
    """Double-pull with DI OFF still sets engage_needed. SET_ACCEL spoofs to
    an unarmed DI are ignored — the spoofer's 500ms ENGAGING timeout exits
    cleanly, and teslaCCNotArmed surfaces the unarmed state to the user.
    Broader gate (was STANDBY-only) avoids missing the engage when DI is
    transitioning through PRE_FAULT/STANDSTILL/etc at the second-pull frame."""
    eng = self._make_engagement()
    self._double_pull(eng, di_cruise_state="OFF")
    self.assertTrue(eng.cruiseEnabled, "Lateral should be enabled")
    self.assertTrue(eng.preap_cc_engage_needed,
                    "engage_needed fires on any non-ENABLED DI state")

  def test_double_pull_di_standby_sets_engage(self):
    """Double-pull with DI STANDBY should set engage_needed for SET_ACCEL spoof."""
    eng = self._make_engagement()
    self._double_pull(eng, di_cruise_state="STANDBY")
    self.assertTrue(eng.cruiseEnabled)
    self.assertTrue(eng.preap_cc_engage_needed, "Should engage when DI is STANDBY")

  def test_single_pull_cc_running_cancels_immediately(self):
    """Single pull with DI ENABLED: cancel fires on the same frame for safety —
    no scheduled-window delay. The spoofer's CANCEL_DELAY_FRAMES (100ms) and
    frame-slot alignment still apply downstream."""
    eng = self._make_engagement()
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=1000, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="ENABLED")
    self.assertTrue(eng.preap_cc_cancel_needed,
                    "Cancel must fire immediately on first pull, not after window")

  def test_double_pull_cc_running_cancel_then_reengage(self):
    """Double-pull with DI ENABLED: first pull fires cancel immediately
    (visible briefly on the bus), second pull re-engages. The cancel-then-
    engage flicker is the accepted tradeoff for instant single-pull cancel."""
    eng = self._make_engagement()
    self._double_pull(eng, t1=1000, t2=1400, di_cruise_state="ENABLED")
    # After the double-pull, engage_needed is the live event from the second
    # pull (single-frame semantics — the first pull's cancel_needed was on
    # an earlier frame, already consumed by the spoofer).
    self.assertTrue(
      eng.preap_cc_engage_needed,
      "Second pull within window must set engage_needed even if first pull already canceled",
    )

  def test_single_pull_cc_standby_cancels_immediately(self):
    """Single pull with DI STANDBY: cancel must fire on the same frame so any
    DI auto-engage from the driver's physical MAIN pull is killed within ~100ms.
    Was previously gated on a 750/400ms window expiry; that left CC briefly
    engaged in normal driving — see drive d0cdc986 follow-up."""
    eng = self._make_engagement()
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=1000, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="STANDBY")
    self.assertTrue(eng.preap_cc_cancel_needed,
                    "Cancel must fire on the same frame regardless of DI state")
    self.assertTrue(eng.cruiseEnabled)
    self.assertFalse(eng.enableLongControl)

  def test_happy_path_armed_double_pull_engages(self):
    """Regression: user arms CC (STANDBY), double-pulls → engage fires, no cancel."""
    eng = self._make_engagement()
    self._double_pull(eng, di_cruise_state="STANDBY")
    self.assertTrue(eng.cruiseEnabled)
    self.assertTrue(eng.preap_cc_engage_needed)
    self.assertFalse(eng.preap_cc_cancel_needed, "Must not cancel the user's armed CC")

  def test_double_pull_di_off_then_arm_and_repull(self):
    """User double-pulls with DI OFF (lateral on, engage_needed fires futilely),
    later arms cruise, pulls again."""
    eng = self._make_engagement()
    self._double_pull(eng, t1=1000, t2=1400, di_cruise_state="OFF")
    self.assertTrue(eng.preap_cc_engage_needed,
                    "Broader gate fires engage_needed on OFF too; spoofer times out")
    self.assertTrue(eng.cruiseEnabled)

    # User presses end-stalk (MAIN) to arm — seen as a first pull (>750ms later)
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=3000, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="STANDBY")
    self.assertTrue(eng.pending_enable)

    # Second pull within window — double-pull with DI now STANDBY
    eng.process_buttons(
      cruise_buttons=0, prev_cruise_buttons=2,
      curr_time_ms=3050, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="STANDBY")
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=3500, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="STANDBY")
    self.assertTrue(eng.preap_cc_engage_needed, "Should engage after arming + re-pull")


class TestNoPedalUpDownPassthrough(unittest.TestCase):
  """In no-pedal mode, up/down stalk presses must not mutate NAP's FSM. Stock CC
  speed adjust is handled by the DI reading the driver's direct stalk messages;
  NAP has nothing to contribute. See the stalk-fsm-single-pull-cancel thread."""

  def _engage_lateral_only(self, eng):
    eng.process_buttons(
      cruise_buttons=2, prev_cruise_buttons=0,
      curr_time_ms=1000, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="STANDBY")

  def test_accel_press_leaves_enable_long_false(self):
    eng = PreAPEngagement(double_pull_enabled=True, double_pull_window_ms=750)
    self._engage_lateral_only(eng)
    self.assertFalse(eng.enableLongControl)
    self.assertEqual(eng.pedal_speed_kph, 0.0)

    # Driver presses stalk up (RES_ACCEL = 16)
    eng.process_buttons(
      cruise_buttons=16, prev_cruise_buttons=0,
      curr_time_ms=2000, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="ENABLED")

    self.assertFalse(eng.enableLongControl,
                     "Up press in no-pedal must not auto-promote enableLongControl")
    self.assertEqual(eng.pedal_speed_kph, 0.0,
                     "Up press in no-pedal must not mutate pedal_speed_kph")

  def test_decel_press_leaves_enable_long_false(self):
    eng = PreAPEngagement(double_pull_enabled=True, double_pull_window_ms=750)
    self._engage_lateral_only(eng)

    eng.process_buttons(
      cruise_buttons=32, prev_cruise_buttons=0,  # DECEL_SET
      curr_time_ms=2000, v_ego=15.0, speed_units="KPH",
      use_pedal=False, pedal_long_allowed=False,
      long_control_allowed=True, real_brake_pressed=False,
      di_cruise_state="ENABLED")

    self.assertFalse(eng.enableLongControl)
    self.assertEqual(eng.pedal_speed_kph, 0.0)


if __name__ == "__main__":
  unittest.main()


class TestCancelTiming(unittest.TestCase):
  """Audit blocker: driver cancel <600 ms after engage was ignored."""

  def _engaged(self):
    eng = PreAPEngagement(double_pull_enabled=True, double_pull_window_ms=750)
    for t in (1000, 1300):  # double pull
      eng.process_buttons(cruise_buttons=2, prev_cruise_buttons=0, curr_time_ms=t,
                          v_ego=20.0, speed_units="MPH", use_pedal=False,
                          pedal_long_allowed=False, long_control_allowed=True,
                          real_brake_pressed=False, di_cruise_state="ENABLED")
      eng.process_buttons(cruise_buttons=0, prev_cruise_buttons=2, curr_time_ms=t + 50,
                          v_ego=20.0, speed_units="MPH", use_pedal=False,
                          pedal_long_allowed=False, long_control_allowed=True,
                          real_brake_pressed=False, di_cruise_state="ENABLED")
    assert eng.cruiseEnabled and eng.enableLongControl
    return eng

  def _cancel(self, eng, t, cancel_spoof_ms=0):
    return eng.process_buttons(cruise_buttons=1, prev_cruise_buttons=0, curr_time_ms=t,
                               v_ego=20.0, speed_units="MPH", use_pedal=False,
                               pedal_long_allowed=False, long_control_allowed=True,
                               real_brake_pressed=False, di_cruise_state="ENABLED",
                               cancel_spoof_ms=cancel_spoof_ms)

  def test_cancel_200ms_after_engage_honored(self):
    eng = self._engaged()
    events = self._cancel(eng, 1500)  # 200 ms after second pull
    self.assertFalse(eng.cruiseEnabled)
    self.assertFalse(eng.enableLongControl)
    self.assertEqual(events[0].type.raw, 5)  # ButtonType.cancel

  def test_own_spoofed_cancel_echo_ignored(self):
    eng = self._engaged()
    self._cancel(eng, 1500, cancel_spoof_ms=1400)  # echo of our TX
    self.assertTrue(eng.cruiseEnabled)

  def test_held_cancel_after_echo_window_honored(self):
    eng = self._engaged()
    self._cancel(eng, 1500, cancel_spoof_ms=1400)
    eng.process_buttons(cruise_buttons=0, prev_cruise_buttons=1, curr_time_ms=1600,
                        v_ego=20.0, speed_units="MPH", use_pedal=False,
                        pedal_long_allowed=False, long_control_allowed=True,
                        real_brake_pressed=False, di_cruise_state="ENABLED",
                        cancel_spoof_ms=1400)
    self._cancel(eng, 1750, cancel_spoof_ms=1400)  # >300 ms after TX
    self.assertFalse(eng.cruiseEnabled)


class TestDriverMaxRatchet(unittest.TestCase):
  """Audit blocker: down-steps ratcheted driver max down; never sped back up."""

  def _press(self, eng, btn, t, di_set=65.0, acc_spoof_ms=0):
    eng.process_buttons(cruise_buttons=btn, prev_cruise_buttons=0, curr_time_ms=t,
                        v_ego=29.0, speed_units="MPH", use_pedal=False,
                        pedal_long_allowed=False, long_control_allowed=True,
                        real_brake_pressed=False, di_cruise_state="ENABLED",
                        acc_spoof_ms=acc_spoof_ms, di_cruise_set_units=di_set)
    eng.process_buttons(cruise_buttons=0, prev_cruise_buttons=btn, curr_time_ms=t + 50,
                        v_ego=29.0, speed_units="MPH", use_pedal=False,
                        pedal_long_allowed=False, long_control_allowed=True,
                        real_brake_pressed=False, di_cruise_state="ENABLED",
                        acc_spoof_ms=acc_spoof_ms, di_cruise_set_units=di_set)

  def _engaged(self, di_set=65.0):
    eng = PreAPEngagement(double_pull_enabled=True, double_pull_window_ms=750)
    self._press(eng, 2, 1000, di_set)
    self._press(eng, 2, 1300, di_set)
    assert eng.enableLongControl
    return eng

  def test_capture_from_cluster_set_at_engage(self):
    self.assertEqual(self._engaged(65.0).driver_max_units, 65.0)

  def test_spoofed_down_step_echo_does_not_lower_max(self):
    eng = self._engaged()
    # our DECEL_SET spoof echoing back (acc_spoof_ms recent), DI set now 64
    self._press(eng, 32, 5000, di_set=64.0, acc_spoof_ms=4900)
    self.assertEqual(eng.driver_max_units, 65.0)

  def test_driver_stalk_moves_max(self):
    eng = self._engaged()
    self._press(eng, 16, 5000)   # driver +1
    self.assertEqual(eng.driver_max_units, 66.0)
    self._press(eng, 8, 6000)    # driver -5
    self.assertEqual(eng.driver_max_units, 61.0)

  def test_cancel_clears_max(self):
    eng = self._engaged()
    self._press(eng, 1, 5000)
    self.assertIsNone(eng.driver_max_units)


class TestClaudeAuditPythonGaps(unittest.TestCase):
  def _eng(self, double=False):
    return PreAPEngagement(double_pull_enabled=double, double_pull_window_ms=750)

  def test_single_pull_captures_driver_max(self):
    eng = self._eng()
    eng.process_buttons(cruise_buttons=2, prev_cruise_buttons=0, curr_time_ms=1000,
                        v_ego=15.0, speed_units="KPH", use_pedal=False,
                        pedal_long_allowed=False, long_control_allowed=True,
                        real_brake_pressed=False, di_cruise_state="ENABLED",
                        di_cruise_set_units=60)
    self.assertEqual(eng.driver_max_units, 60.0)

  def test_held_cancel_inside_echo_window_honored_after(self):
    eng = self._eng()
    eng.cruiseEnabled = True
    eng.enableLongControl = True
    # driver cancel at 1100, our cancel spoof TX at 1000 -> echo window
    eng.process_buttons(cruise_buttons=1, prev_cruise_buttons=0, curr_time_ms=1100,
                        v_ego=15.0, speed_units="KPH", use_pedal=False,
                        pedal_long_allowed=False, long_control_allowed=True,
                        real_brake_pressed=False, cancel_spoof_ms=1000)
    self.assertTrue(eng.cruiseEnabled)
    # still held after window
    eng.process_buttons(cruise_buttons=1, prev_cruise_buttons=1, curr_time_ms=1400,
                        v_ego=15.0, speed_units="KPH", use_pedal=False,
                        pedal_long_allowed=False, long_control_allowed=True,
                        real_brake_pressed=False, cancel_spoof_ms=1000)
    self.assertFalse(eng.cruiseEnabled)

  def _tap(self, eng, lever, prev, t, di_set, state="ENABLED", spoof=0, cap=None):
    eng.process_buttons(cruise_buttons=lever, prev_cruise_buttons=prev, curr_time_ms=t,
                        v_ego=15.0, speed_units="MPH", use_pedal=False,
                        pedal_long_allowed=False, long_control_allowed=True,
                        real_brake_pressed=False, di_cruise_state=state,
                        di_cruise_set_units=di_set, acc_spoof_ms=spoof, max_cap_units=cap)
    return eng.driver_max_units

  def _following(self, driver_max, cluster):
    eng = self._eng()
    eng.cruiseEnabled = eng.enableLongControl = True
    eng.driver_max_units = driver_max
    self._tap(eng, 0, 0, 900, cluster)
    return eng

  def test_held_down_lowers_max_as_much_as_the_car_did(self):
    eng = self._following(65.0, 65)
    self._tap(eng, 32, 0, 1000, 65)
    for t in range(1100, 1600, 100):
      self._tap(eng, 32, 32, t, 60)
    self.assertEqual(self._tap(eng, 0, 32, 1600, 55), 55.0)
    self.assertEqual(self._tap(eng, 0, 0, 1700, 70), 55.0)  # up on its own: what was held counts
    self.assertEqual(self._tap(eng, 0, 0, 5000, 40), 55.0)  # over 3 s later: not the driver

  def test_a_tap_down_counts_no_more_than_it_is(self):
    eng = self._following(55.0, 55)
    self._tap(eng, 32, 0, 1000, 55)
    self.assertEqual(self._tap(eng, 0, 32, 1100, 54), 54.0)
    self.assertEqual(self._tap(eng, 0, 0, 1500, 30), 54.0)  # something else moved it

  def test_one_tap_down_behind_a_slow_car_lowers_max_by_one(self):
    # highway video, 2026-12-23: MAX fell from 75 to 68, the tapped-down set speed
    eng = self._following(75.0, 68)
    self.assertEqual(self._tap(eng, 32, 0, 1000, 68), 74.0)
    self.assertEqual(self._tap(eng, 0, 32, 1200, 67), 74.0)
    self.assertEqual(self._tap(eng, 0, 0, 2000, 67), 74.0)

  def test_push_past_the_first_detent_counts_what_the_car_did(self):
    # 1 + 5 presses, but the car went from 38 to 43
    eng = self._following(38.0, 38)
    self._tap(eng, 16, 0, 1000, 38)
    self.assertEqual(self._tap(eng, 4, 16, 1050, 38), 44.0)
    self.assertEqual(self._tap(eng, 4, 4, 1200, 43), 43.0)
    self.assertEqual(self._tap(eng, 0, 4, 1300, 43), 43.0)

  def test_down_starts_from_the_top_speed_setting(self):
    self.assertEqual(self._tap(self._following(85.0, 75), 32, 0, 1000, 75, cap=75), 74.0)

  def test_press_right_after_our_own_step_still_counts(self):
    eng = self._following(60.0, 55)
    self.assertEqual(self._tap(eng, 16, 0, 1100, 55, spoof=1000), 60.0)  # may be our echo
    self.assertEqual(self._tap(eng, 16, 16, 1350, 56, spoof=1000), 61.0)  # still held: the driver
    self.assertEqual(self._tap(eng, 16, 16, 1450, 56, spoof=1000), 61.0)
    eng = self._following(60.0, 55)
    self._tap(eng, 16, 0, 1100, 55, spoof=1000)
    self.assertEqual(self._tap(eng, 0, 16, 1200, 55, spoof=1000), 60.0)
    self.assertEqual(self._tap(eng, 0, 0, 1400, 55, spoof=1000), 60.0)
