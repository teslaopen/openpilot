from openpilot.selfdrive.ui.layouts.ap1_setup_state import CAR_STEP, FIRST_BODY, FIRST_BUTTON, FIRST_TITLE, STEPS, GuideState, Snapshot
from openpilot.selfdrive.ui.layouts.ap1_setup_state import last_seen_text, should_close, speed_control_text, step_body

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
  # two wheel tiers in this tree, neither sold as the off switch: a light
  # hold is an override that can come back, a hard hands-on level disables
  assert "only pauses steering" in text
  assert "a firm takeover turns it off until cruise restarts" in text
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
  assert len(FIRST_BODY) <= 320
