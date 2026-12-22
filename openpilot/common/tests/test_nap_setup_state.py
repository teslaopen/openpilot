from dataclasses import replace

from openpilot.common.nap_setup_state import (
  EPAS_BACKUP_VERIFIED, EPAS_FLASHED, EPAS_RECOVERY_REQUIRED, EPAS_REQUIRED_MESSAGES, EPAS_UNKNOWN,
  PEDAL_INSTALLED, PEDAL_NONE, PREAP_FINGERPRINT, SetupSnapshot, epas_preflight_errors,
  epas_ui_ready, next_setup_step,
)


PARKED = SetupSnapshot(
  panda_connected=True, ignition_can=True, voltage_mv=13500, car_state_fresh=True,
  fingerprint=PREAP_FINGERPRINT, gear="park", speed_mps=0.0, gas_pressed=False,
  can_valid=True, force_preap_opt_in=True,
)


def test_one_step_at_a_time_happy_path():
  assert next_setup_step(SetupSnapshot()).step_id == "connect"
  assert next_setup_step(replace(PARKED, ignition_can=False)).step_id == "wake"
  assert next_setup_step(PARKED).primary_action == "backup_epas"
  assert next_setup_step(replace(PARKED, epas_state=EPAS_BACKUP_VERIFIED)).primary_action == "flash_epas"
  flashed = replace(PARKED, epas_state=EPAS_FLASHED)
  assert next_setup_step(flashed).step_id == "pedal_choice"
  assert next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE)).step_id == "follow_choice"
  assert next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE, follow_choice="follow")).step_id == "first_drive"
  assert next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE, follow_choice="hold", safety_pages_seen=1)).step_id == "controls"
  assert next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE, follow_choice="hold", safety_pages_seen=2)).step_id == "camera"
  assert next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE, follow_choice="hold", safety_pages_seen=2, camera_calibration="calibrated")).step_id == "ready"


def test_moving_and_gear_never_offer_epas():
  for snapshot in (
    replace(PARKED, speed_mps=2.0),
    replace(PARKED, gear="drive"),
    replace(PARKED, gear="reverse"),
    replace(PARKED, gear="neutral"),
    replace(PARKED, engaged=True),
    replace(PARKED, gas_pressed=True),
  ):
    assert not epas_ui_ready(snapshot)
    assert next_setup_step(snapshot).primary_action not in ("backup_epas", "flash_epas")


def test_missing_stale_or_wrong_car_fails_closed():
  assert next_setup_step(replace(PARKED, car_state_fresh=False)).step_id == "waiting_can"
  assert next_setup_step(replace(PARKED, fingerprint="TESLA_MODEL_S_HW1")).step_id == "wrong_car"
  assert not epas_ui_ready(replace(PARKED, speed_mps=None))
  assert not epas_ui_ready(replace(PARKED, voltage_mv=11000))


def test_backup_required_before_flash_and_can_error_is_explicit():
  step = next_setup_step(replace(PARKED, can_valid=False))
  assert step.primary_action == "backup_epas"
  assert "EPAS is your electric power steering" in step.body and "CAN" not in step.body


def test_failure_and_recovery():
  failed = next_setup_step(replace(PARKED, last_error="EPAS did not answer."))
  assert (failed.step_id, failed.primary_action) == ("failed", "clear_error")
  recovery = next_setup_step(replace(PARKED, epas_state=EPAS_RECOVERY_REQUIRED, last_error="write interrupted"))
  assert recovery.step_id == "recovery"
  assert recovery.primary_action == ""


def test_pedal_path():
  flashed = replace(PARKED, epas_state=EPAS_FLASHED, pedal_choice=PEDAL_INSTALLED)
  assert next_setup_step(flashed).primary_action == "calibrate_pedal"
  assert next_setup_step(replace(flashed, gear="drive")).step_id == "pedal_park"
  assert next_setup_step(replace(flashed, pedal_calibrated=True, camera_calibration="invalid", safety_pages_seen=2)).step_id == "camera_invalid"


def test_direct_can_preflight():
  good = (set(EPAS_REQUIRED_MESSAGES), 1, 0.0, 2, True, 13500)
  assert epas_preflight_errors(*good) == []
  cases = [
    (set(EPAS_REQUIRED_MESSAGES) - {"EPAS_sysStatus"}, 1, 0.0, 2, True, 13500),
    (set(EPAS_REQUIRED_MESSAGES), 4, 0.0, 2, True, 13500),
    (set(EPAS_REQUIRED_MESSAGES), 2, 0.0, 2, True, 13500),
    (set(EPAS_REQUIRED_MESSAGES), 1, 3.0, 2, True, 13500),
    (set(EPAS_REQUIRED_MESSAGES), 1, 0.0, 1, True, 13500),
    (set(EPAS_REQUIRED_MESSAGES), 1, 0.0, 2, False, 13500),
    (set(EPAS_REQUIRED_MESSAGES), 1, 0.0, 2, True, 11000),
  ]
  assert all(epas_preflight_errors(*case) for case in cases)


def test_round2_hardening():
  from openpilot.common.nap_setup_state import EPAS_WRITE_IN_PROGRESS
  assert epas_preflight_errors(set(EPAS_REQUIRED_MESSAGES), 1, float("nan"), 2, True, 13500)
  assert not epas_ui_ready(replace(PARKED, ignition_can=False, ignition_line=False))
  assert not epas_ui_ready(replace(PARKED, voltage_mv=0))
  assert next_setup_step(replace(PARKED, epas_state=EPAS_WRITE_IN_PROGRESS)).step_id == "recovery"
  assert "only reads" not in next_setup_step(replace(PARKED, epas_state=EPAS_BACKUP_VERIFIED, can_valid=False)).body

def test_guided_language_is_common():
  steps = [next_setup_step(SetupSnapshot()), next_setup_step(PARKED),
           next_setup_step(replace(PARKED, gear="unknown")),
           next_setup_step(replace(PARKED, car_state_fresh=False)),
           next_setup_step(replace(PARKED, epas_state=EPAS_BACKUP_VERIFIED)),
           next_setup_step(replace(PARKED, epas_state=EPAS_FLASHED))]
  # EPAS is defined the first time the normal flow shows it, and the update
  # button says what happens instead of "flash".
  assert "EPAS is your car's electric power steering" in steps[1].body
  assert steps[4].primary_label == "Update steering software"
  for step in steps:
    text = f"{step.title} {step.body} {step.primary_label} {step.secondary_label}".lower()
    assert not any(w in text for w in ("can connection", "panda", "flash", "uds", "ecu", "fingerprint", "interceptor", "longitudinal"))

def test_first_drive_safety_and_pedal_truth():
  flashed = replace(PARKED, epas_state=EPAS_FLASHED)
  assert "not brakes" in next_setup_step(flashed).body  # pedal = gas/regen only
  follow = next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE))
  assert "tap cruise" in follow.body and "cannot brake" in follow.body
  first = next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE, follow_choice="follow"))
  controls = next_setup_step(replace(flashed, pedal_choice=PEDAL_NONE, follow_choice="hold", safety_pages_seen=1))
  assert "No kids" in first.body and "still the driver" in first.body
  assert "Engage means turn it on" in controls.body and "brake alone may not" in controls.body


def test_park_step_says_what_car_reports():
  drive = next_setup_step(replace(PARKED, gear="drive"))
  assert "car says it is in Drive" in drive.body and drive.primary_action == ""
  for gear in (0, 7, None):
    assert epas_preflight_errors(set(EPAS_REQUIRED_MESSAGES), gear, 0.0, 2, True, 13500) == []
  assert epas_preflight_errors(set(EPAS_REQUIRED_MESSAGES), 3, 0.0, 2, True, 13500)


def test_unknown_gear_needs_park_confirm():
  # Jordan: ignore the missing Park signal, but warn "set Park or damage
  # will occur" behind an explicit I-confirm button, per setup session.
  for gear in (None, "unknown"):
    for epas_state in (EPAS_UNKNOWN, EPAS_BACKUP_VERIFIED):
      step = next_setup_step(replace(PARKED, gear=gear, epas_state=epas_state))
      assert step.step_id == "confirm_park"
      assert step.primary_label == "I confirm it's in Park" and step.primary_action == "confirm_park"
      assert "damage will occur" in step.body and "shows P" in step.body
      assert not epas_ui_ready(replace(PARKED, gear=gear, epas_state=epas_state))
      confirmed = replace(PARKED, gear=gear, epas_state=epas_state, park_confirmed=True)
      assert next_setup_step(confirmed).primary_action == ("backup_epas" if epas_state == EPAS_UNKNOWN else "flash_epas")
      assert epas_ui_ready(confirmed)
  # Known Park needs no extra confirm; known non-Park blocks even if confirmed.
  assert next_setup_step(PARKED).primary_action == "backup_epas"
  for gear in ("drive", "reverse", "neutral"):
    step = next_setup_step(replace(PARKED, gear=gear, park_confirmed=True))
    assert step.step_id == "park" and step.primary_action == ""
    assert not epas_ui_ready(replace(PARKED, gear=gear, park_confirmed=True))


def test_preap_opt_in_required_before_setup():
  # Audit S1-1: without explicit driver confirmation, guided setup stops
  # at the confirm step and offers no EPAS/pedal actions.
  step = next_setup_step(replace(PARKED, force_preap_opt_in=False))
  assert step.step_id == "confirm_preap"
  assert step.primary_action == "confirm_preap"
  assert step.secondary_action == "exit"
