from openpilot.selfdrive.ui.layouts.ap1_setup_state import CAR_STEP, FIRST_BODY, FIRST_BUTTON, FIRST_TITLE, STEPS, GuideState, Snapshot
from openpilot.selfdrive.ui.layouts.ap1_setup_state import last_seen_text, should_close, speed_control_text, step_body
from openpilot.selfdrive.ui.layouts.ap1_setup_state import alpha_long_toggle_enabled, alpha_long_toggle_visible, can_turn_off_speed_control
from openpilot.selfdrive.ui.layouts.ap1_setup_state import show_ap1_setup_entry

JARGON = ("CAN", "longitudinal", "lateral", "PCM", "LKAS", "DAS", "EPS", "HW1", "TACC", "actuator", "capnp", "param")
ADVANCED = ("experimental", "developer", "fingerprint", "calibration", "radar", "autospeed")


def all_beginner_text():
  return " ".join([FIRST_TITLE, FIRST_BODY, FIRST_BUTTON] + [f"{s.title} {s.body} {s.button}" for s in STEPS])


def test_first_scene_one_decision_no_advanced_labels():
  text = f"{FIRST_TITLE} {FIRST_BODY} {FIRST_BUTTON}".lower()
  assert FIRST_BUTTON == "Set up my Tesla"
  for word in ADVANCED:
    assert word not in text
  # AP1 is defined where it first appears
  assert "first Autopilot hardware" in FIRST_BODY


def test_no_jargon_anywhere_in_guide():
  text = all_beginner_text()
  for word in JARGON:
    assert word not in text, word


def test_terms_defined_on_first_use():
  text = all_beginner_text()
  assert "electronic ID (called a fingerprint)" in text
  assert "front sensor (the radar" in text
  assert "Autosteer is Tesla's own steering" in text
  assert "Calibration means" in text
  assert "cruise lever (the stalk)" in text


def test_exact_on_off_matches_code():
  text = all_beginner_text()
  assert "DOWN twice" in text and "normal way" in text
  assert "cancel first" in text
  assert "press the brake, or cancel cruise" in text
  # issue 002: a light hold does NOT pause steering (controlsd keeps latActive,
  # carcontroller stops only at hands-on level 3). Never sell the wheel as a pause or an off switch.
  assert "pause" not in text.replace("does not pause", "")
  assert "Holding the wheel does not pause openpilot" in text
  assert "Use the brake or cancel instead" in text
  assert "steer firmly to turn" not in text.lower()


def test_exact_screen_text_and_no_false_radar_promise():
  text = all_beginner_text()
  # exact alert names where a step already covers the fault, no table dump
  for exact in ('"Car Unrecognized"', '"Dashcam Mode"', '"Communication Issue Between Processes"', '"Calibration Invalid"'):
    assert exact in text, exact
  # a dirty radar is silent in the default mode; never promise a warning
  assert "a dirty one may show no warning at all" in text
  assert "front-sensor warning" not in text


def test_safest_default_and_first_drive():
  text = all_beginner_text()
  assert "Tesla's cruise control controls your speed and openpilot only steers" in text
  # default comma mode keeps stock lead-following up to the driver's set speed
  assert "still slows for the car ahead, then speeds back up to the speed you set" in text
  assert "not proven" in text
  for phrase in ("Empty, straight road", "Daylight, dry, and slow", "No passengers, no kids"):
    assert phrase in text


def test_guide_closes_when_started_or_engaged():
  assert not should_close(Snapshot())
  assert should_close(Snapshot(started=True))
  assert should_close(Snapshot(engaged=True))
  assert should_close(Snapshot(started=True, engaged=True))


def test_state_bounded_one_step_at_a_time():
  state = GuideState()
  assert state.on_first_scene
  state.back()
  assert state.on_first_scene
  for expected in range(len(STEPS)):
    assert state.next()
    assert state.index == expected
  assert state.is_last_step
  assert not state.next()  # finished: widget closes
  state.back()
  assert state.index == len(STEPS) - 2


def test_last_seen_text():
  assert "has not seen a car yet" in last_seen_text(Snapshot())
  assert "did not recognize" in last_seen_text(Snapshot(unrecognized=True))
  assert "Tesla Model S with AP1" in last_seen_text(Snapshot(car_id="TESLA_MODEL_S_HW1", brand="tesla"))
  assert "Tesla Model X with AP1" in last_seen_text(Snapshot(car_id="TESLA_MODEL_X_HW1", brand="tesla"))
  # unrecognized wins over a stale car, so the guide never claims both
  assert "did not recognize" in last_seen_text(Snapshot(car_id="TESLA_MODEL_S_HW1", unrecognized=True))


def test_dynamic_lines_only_where_they_belong():
  snap = Snapshot(car_id="TESLA_MODEL_S_HW1", speed_control_on=True)
  assert "is ON" in step_body(0, snap)
  # issue 011: the fixed text must not say "It is off" next to a live "is ON"
  assert "It is off" not in step_body(0, snap)
  assert "Tesla Model S with AP1" in step_body(CAR_STEP, snap)
  assert step_body(1, snap) == STEPS[1].body
  assert "is off. Good." in speed_control_text(Snapshot())


def test_working_tesla_cruise_before_plugging_in():
  titles = [s.title for s in STEPS]
  assert titles[1] == "First, does Tesla cruise work?"
  assert titles[2] == "Plug everything in"
  assert "slows for the car ahead" in STEPS[1].body
  assert "turned off later, stop here" in STEPS[1].body
  assert "no setting fixes that" in STEPS[1].body
  assert STEPS[CAR_STEP].title == "Does it know your car?"


def test_steps_fit_a_3x_screen():
  # 2160x1080, 165px margins, 48px body text: keep bodies short enough
  # that nothing needs scrolling or shrinking. Render-checked separately.
  for step in STEPS:
    assert len(step.title) <= 40, step.title
    assert len(step.body) <= 520, step.title
    assert step.body.count("\n\n") <= 2, step.title
  assert len(FIRST_BODY) <= 320


def test_stalk_timing_matches_panda():
  # tesla_legacy.h: TESLA_HW1_DOUBLE_DOWN_WINDOW_US 1 s, ARM 10 s, DECISION 1.5 s, downs counted while pending
  text = all_beginner_text()
  assert "DOWN twice within 1 second" in text
  assert "next 10 seconds, with no sign on screen" in text
  assert "neither system steers for about 1.5 seconds" in text
  assert "Do not touch the stalk in those first 2 seconds" in text
  assert "about two seconds" not in text  # old vague wording


def test_who_is_steering_cues_match_ui():
  # augmented_road_view.py BORDER_COLORS: green = ENGAGED; hud_renderer.py MAX turns ENGAGED green
  text = all_beginner_text()
  assert "green border and a green MAX on this screen mean openpilot steers" in text
  assert "openpilot's screen on means openpilot" not in text  # a lit screen is not engagement


def test_calibration_speed_floor_and_stale_calibration():
  # calibrationd.py MIN_SPEED_FILTER = 15 mph
  text = all_beginner_text()
  assert "above 15 mph" in text
  assert "Slow rolling" in text
  assert "reset calibration" in text


def test_mount_height_and_model_x():
  # AP1.md: Model S about 4-5 fingers down, higher can be mirror-blocked; Model X behind glovebox, untested
  text = all_beginner_text()
  assert "4 to 5 fingers down" in text
  assert "Mount the device high" not in text
  assert "behind the glovebox" in text
  assert "Do not drive a Model X" in text


def test_stuck_without_steering_is_an_immediate_stop():
  text = all_beginner_text()
  assert "nothing steers" in text and "right away" in text


def test_speed_control_one_tap_off_only_when_parked():
  assert can_turn_off_speed_control(Snapshot(speed_control_on=True))
  assert not can_turn_off_speed_control(Snapshot(speed_control_on=False))
  assert not can_turn_off_speed_control(Snapshot(speed_control_on=True, started=True))
  assert not can_turn_off_speed_control(Snapshot(speed_control_on=True, engaged=True))
  assert "STOP" in speed_control_text(Snapshot(speed_control_on=True))


def test_setup_entry_hidden_on_other_recognized_cars():
  assert show_ap1_setup_entry(None, None)
  assert show_ap1_setup_entry("MOCK", "mock")
  assert show_ap1_setup_entry("TESLA_MODEL_S_HW1", "tesla")
  assert show_ap1_setup_entry("TESLA_MODEL_X_HW1", "tesla")
  assert not show_ap1_setup_entry("TESLA_MODEL_3", "tesla")
  assert not show_ap1_setup_entry("TOYOTA_RAV4", "toyota")


def test_leftover_speed_control_stays_visible_to_turn_off():
  # issue 001: developer.py hid the toggle whenever CP was None, so a leftover ON could not be turned off
  assert alpha_long_toggle_visible(has_cp=False, alpha_available=False, is_release=False, currently_on=True)
  assert not alpha_long_toggle_visible(has_cp=False, alpha_available=False, is_release=False, currently_on=False)
  assert alpha_long_toggle_visible(has_cp=True, alpha_available=True, is_release=False, currently_on=False)
  assert not alpha_long_toggle_visible(has_cp=True, alpha_available=True, is_release=True, currently_on=True)
  # turning it on only parked; turning it off always
  assert alpha_long_toggle_enabled(is_offroad=True, turning_on=True)
  assert not alpha_long_toggle_enabled(is_offroad=False, turning_on=True)
  assert alpha_long_toggle_enabled(is_offroad=False, turning_on=False)
