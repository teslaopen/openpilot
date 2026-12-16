"""Pure state machine for pre-AP guided setup and EPAS service interlocks.

This module deliberately imports nothing from the UI, cereal, Params, panda,
or the filesystem.  Adapters build a :class:`SetupSnapshot`; this module
decides the one thing the user should do next.  The EPAS script uses
:func:`epas_preflight_errors` with signals it read directly from CAN, so the
UI check is never the final authorization for a firmware operation.
"""
import math
from dataclasses import dataclass

PREAP_FINGERPRINT = "TESLA_MODEL_S_PREAP"
MAX_STATIONARY_MPS = 0.1
MAX_STATIONARY_KPH = 0.5
MIN_EPAS_VOLTAGE_MV = 11500
MAX_EPAS_VOLTAGE_MV = 16000

EPAS_UNKNOWN = "unknown"
EPAS_BACKUP_VERIFIED = "backup_verified"
EPAS_FLASHED = "flashed"
EPAS_RECOVERY_REQUIRED = "recovery_required"
EPAS_WRITE_IN_PROGRESS = "write_in_progress"

PEDAL_NONE = "none"
PEDAL_INSTALLED = "pedal"

# DI_torque2.DI_gear and BrakeMessage.driverBrakeStatus values from
# opendbc/dbc/tesla_preap.dbc.
DI_GEAR_PARK = 1
BRAKE_PRESSED = 2
EPAS_REQUIRED_MESSAGES = ("DI_torque2", "ESP_B", "BrakeMessage", "GTW_status", "EPAS_sysStatus")


@dataclass(frozen=True)
class SetupSnapshot:
  panda_connected: bool = False
  ignition_line: bool | None = None
  ignition_can: bool | None = None
  voltage_mv: int | None = None
  car_state_fresh: bool = False
  fingerprint: str | None = None
  gear: str | None = None
  speed_mps: float | None = None
  gas_pressed: bool | None = None
  engaged: bool = False
  started: bool = False
  can_valid: bool | None = None
  epas_state: str = EPAS_UNKNOWN
  last_error: str = ""
  pedal_choice: str = ""
  pedal_calibrated: bool = False
  camera_calibration: str = "unknown"


@dataclass(frozen=True)
class SetupStep:
  step_id: str
  title: str
  body: str
  progress: int
  primary_label: str = ""
  primary_action: str = ""
  secondary_label: str = ""
  secondary_action: str = ""
  total: int = 5


def _stationary(snapshot: SetupSnapshot) -> bool:
  return snapshot.speed_mps is not None and math.isfinite(snapshot.speed_mps) and abs(snapshot.speed_mps) <= MAX_STATIONARY_MPS


def epas_ui_ready(snapshot: SetupSnapshot) -> bool:
  """Preliminary UI gate only; flash_epas.py rechecks direct CAN."""
  return (
    snapshot.panda_connected
    and (snapshot.ignition_line or snapshot.ignition_can)
    and snapshot.car_state_fresh
    and snapshot.fingerprint in (None, PREAP_FINGERPRINT)
    and not snapshot.engaged
    and snapshot.gear == "park"
    and _stationary(snapshot)
    and snapshot.gas_pressed is not True
    and snapshot.voltage_mv is not None and MIN_EPAS_VOLTAGE_MV <= snapshot.voltage_mv <= MAX_EPAS_VOLTAGE_MV
  )


def epas_preflight_errors(fresh_messages, gear, speed_kph, brake_status, drive_rail_requested, voltage_mv) -> list[str]:
  """Return every failed authoritative, direct-CAN EPAS precondition."""
  errors = []
  missing = [name for name in EPAS_REQUIRED_MESSAGES if name not in fresh_messages]
  if missing:
    errors.append("missing fresh CAN: " + ", ".join(missing))
  if gear != DI_GEAR_PARK:
    errors.append(f"gear is not Park (DI_gear={gear!r})")
  if speed_kph is None or not math.isfinite(speed_kph) or abs(speed_kph) > MAX_STATIONARY_KPH:
    errors.append(f"vehicle is not stationary (ESP speed={speed_kph!r} kph)")
  if brake_status != BRAKE_PRESSED:
    errors.append(f"brake pedal is not pressed (driverBrakeStatus={brake_status!r})")
  if drive_rail_requested is not True:
    errors.append("gateway drive rail is not requested; power the car on")
  if voltage_mv is None or not MIN_EPAS_VOLTAGE_MV <= voltage_mv <= MAX_EPAS_VOLTAGE_MV:
    errors.append(f"12 V supply is outside {MIN_EPAS_VOLTAGE_MV}-{MAX_EPAS_VOLTAGE_MV} mV ({voltage_mv!r} mV)")
  return errors


def next_setup_step(s: SetupSnapshot) -> SetupStep:
  if s.epas_state in (EPAS_RECOVERY_REQUIRED, EPAS_WRITE_IN_PROGRESS):
    return SetupStep("recovery", "Steering needs recovery",
                     "A steering write may not have finished. Do not drive. Save logs and ask a maintainer. " + s.last_error, 2)
  if not s.panda_connected:
    return SetupStep("connect", "Connect the comma",
                     "Plug the comma into the Project Delta harness. This screen will update by itself.", 1)
  if not (s.ignition_line or s.ignition_can):
    return SetupStep("wake", "Power the car on",
                     "Key fob inside, foot on the brake, and leave the car in Park.", 1)
  if not s.car_state_fresh:
    return SetupStep("waiting_can", "Waiting for the car",
                     "The comma sees power but no fresh car data yet. Keep the car on in Park and check the harness CAN connection if this does not clear.", 1)
  if s.fingerprint not in (None, PREAP_FINGERPRINT):
    return SetupStep("wrong_car", "This is not a pre-AP Model S",
                     f"The car was recognized as {s.fingerprint}. Guided pre-AP setup has stopped; no steering operation is available.", 1)
  if s.engaged:
    return SetupStep("engaged", "Disengage first", "Cancel openpilot, stop, and shift to Park.", 1)
  if not _stationary(s):
    return SetupStep("moving", "Stop the car", "Setup and steering service are unavailable while the car is moving. Stop and shift to Park.", 1)
  if s.gas_pressed:
    return SetupStep("gas", "Release the accelerator", "Keep the car stopped in Park with your foot on the brake.", 1)

  # A failed read or a write that stopped before erase is shown once, with a
  # deliberate retry instead of silently returning to an unexplained button.
  if s.last_error:
    return SetupStep("failed", "That step did not finish",
                     s.last_error + " Nothing will be written until you choose to try again.", 2,
                     "Continue", "clear_error")

  if s.epas_state != EPAS_FLASHED:
    if s.gear != "park":
      return SetupStep("park", "Shift to Park", "Steering service requires Park, zero speed, and your foot on the brake.", 2)
    if s.voltage_mv is not None and not MIN_EPAS_VOLTAGE_MV <= s.voltage_mv <= MAX_EPAS_VOLTAGE_MV:
      return SetupStep("voltage", "Check 12 V power",
                       f"The comma sees {s.voltage_mv / 1000:.1f} V. Charge or repair the 12 V supply before steering service.", 2)
    can_missing = s.can_valid is False
    if s.epas_state == EPAS_BACKUP_VERIFIED:
      return SetupStep("flash", "Enable steering",
                       "Backup verified. Stay in Park, hold the brake, do not power off." +
                       (" Some messages missing; script re-reads EPAS and stops before writing if unreachable." if can_missing else ""), 2,
                       "Flash steering", "flash_epas")
    return SetupStep("backup", "Back up steering",
                     "Read-only: identifies EPAS and saves a verified backup. Stay in Park, hold the brake." +
                     (" Some messages missing; this verifies EPAS and stops if unreachable." if can_missing else ""), 2,
                     "Check steering", "backup_epas")

  if s.gear != "park" and (s.pedal_choice not in (PEDAL_NONE, PEDAL_INSTALLED) or (s.pedal_choice == PEDAL_INSTALLED and not s.pedal_calibrated)):
    return SetupStep("pedal_park", "Stop in Park", "Setup choices and pedal calibration start in Park.", 3)
  if s.pedal_choice not in (PEDAL_NONE, PEDAL_INSTALLED):
    return SetupStep("pedal_choice", "Comma pedal installed?",
                     "Most cars: No pedal, use Tesla cruise. Pedal only if interceptor is installed.", 3,
                     "No pedal", "choose_no_pedal", "I have a pedal", "choose_pedal")
  if s.pedal_choice == PEDAL_INSTALLED and not s.pedal_calibrated:
    if s.gear not in ("park", "neutral"):
      return SetupStep("pedal_park", "Stop in Park", "Pedal calibration starts from a stopped car; its instructions will tell you when to select Neutral.", 3)
    return SetupStep("pedal_calibration", "Calibrate the pedal",
                     "Follow the calibration screen exactly. Do not press the accelerator unless it asks you to.", 3,
                     "Calibrate pedal", "calibrate_pedal")
  if s.camera_calibration == "invalid":
    return SetupStep("camera_invalid", "Check the comma mount",
                     "Camera calibration is invalid. Straighten the mount, then reset calibration in Device settings.", 4)
  if s.camera_calibration != "calibrated":
    return SetupStep("camera", "Ready for calibration drive",
                     "Steering is set up. Drive straight on a clear road to calibrate. Do not engage until ready.", 4,
                     "Done", "exit")
  return SetupStep("ready", "Ready",
                   "Steering, longitudinal choice, and camera calibration are complete. Engage only when it is safe, and keep your hands on the wheel.", 5,
                   "Done", "exit")
