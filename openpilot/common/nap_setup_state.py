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
# Known non-Park gears block EPAS service. Unknown gear (0 INVALID, 7 SNA,
# or DI_torque2 not heard) does not: xnor tesla-unity, proven flashing real
# pre-AP cars, has no gear interlock at all (only "press the brake" text).
# Our gate stays stronger than Unity via stationary + brake + drive-rail +
# voltage + fresh-message direct-CAN preflight below.
DI_GEAR_NOT_PARK = (2, 3, 4)  # R, N, D
BRAKE_PRESSED = 2
EPAS_REQUIRED_MESSAGES = ("DI_torque2", "ESP_B", "BrakeMessage", "GTW_status", "EPAS_sysStatus")
EPAS_OPTIONAL_MESSAGES = ("DI_torque2",)  # gear unknown must not dead-end; see above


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
  follow_choice: str = ""  # '', 'follow', 'hold' (no-pedal cars only)
  camera_calibration: str = "unknown"
  safety_pages_seen: int = 0
  # Explicit persistent opt-in (NAPForcePreAP, audit S1-1). Default False:
  # guided setup must ask the driver to confirm this is a pre-AP car and
  # only then write it. Never default-on, or a wrong car gets pre-AP TX.
  force_preap_opt_in: bool = False
  # Session-only, never persisted: user confirmed Park on screen because the
  # comma can't read the gear. UI resets it on exit/re-entry, known non-Park
  # gear, movement, or gas, so it must be re-confirmed for each setup run.
  park_confirmed: bool = False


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
    and snapshot.gear not in ("drive", "reverse", "neutral")
    and (snapshot.gear == "park" or snapshot.park_confirmed)
    and _stationary(snapshot)
    and snapshot.gas_pressed is not True
    and snapshot.voltage_mv is not None and MIN_EPAS_VOLTAGE_MV <= snapshot.voltage_mv <= MAX_EPAS_VOLTAGE_MV
  )


def epas_preflight_errors(fresh_messages, gear, speed_kph, brake_status, drive_rail_requested, voltage_mv) -> list[str]:
  """Return every failed authoritative, direct-CAN EPAS precondition."""
  errors = []
  missing = [name for name in EPAS_REQUIRED_MESSAGES if name not in fresh_messages and name not in EPAS_OPTIONAL_MESSAGES]
  if missing:
    errors.append("the comma can't hear everything it needs from the car (missing: " + ", ".join(missing) + ")")
  if gear in DI_GEAR_NOT_PARK:
    errors.append(f"the car is not in Park (details: DI_gear={gear!r})")
  if speed_kph is None or not math.isfinite(speed_kph) or abs(speed_kph) > MAX_STATIONARY_KPH:
    errors.append(f"the car is moving, or its speed is unknown (details: ESP speed={speed_kph!r} kph)")
  if brake_status != BRAKE_PRESSED:
    errors.append(f"your foot is not on the brake (details: driverBrakeStatus={brake_status!r})")
  if drive_rail_requested is not True:
    errors.append("the car is not fully on; wake it with the key fob inside and your foot on the brake")
  if voltage_mv is None or not MIN_EPAS_VOLTAGE_MV <= voltage_mv <= MAX_EPAS_VOLTAGE_MV:
    errors.append(f"the small 12-volt battery is outside the safe range ({voltage_mv!r} mV; needs {MIN_EPAS_VOLTAGE_MV}-{MAX_EPAS_VOLTAGE_MV} mV)")
  return errors


def next_setup_step(s: SetupSnapshot) -> SetupStep:
  # Common language on purpose: a new user should never need to know what
  # CAN, a panda, or flashing means. EPAS is defined where it first appears
  # in the normal flow (the save-a-copy step); technical detail only follows
  # a plain sentence, under "Details:".
  if s.epas_state in (EPAS_RECOVERY_REQUIRED, EPAS_WRITE_IN_PROGRESS):
    return SetupStep("recovery", "Steering needs help",
                     "The steering software update may not have finished. Do not drive. Ask the Project Delta team for help. Details: " + s.last_error, 2)
  if not s.panda_connected:
    return SetupStep("connect", "Connect the comma",
                     "Make sure the cables between the comma and the car are plugged in firmly. This screen will update by itself.", 1)
  if not (s.ignition_line or s.ignition_can):
    return SetupStep("wake", "Power the car on",
                     "Key fob inside, foot on the brake, and leave the car in Park.", 1)
  if not s.car_state_fresh:
    return SetupStep("waiting_can", "Waiting for the car",
                     "The comma has power but can\'t hear the car yet. Keep the car on in Park. If this stays, push each cable plug in firmly.", 1)
  if s.fingerprint not in (None, PREAP_FINGERPRINT):
    return SetupStep("wrong_car", "This car isn\'t supported",
                     f"This is only for an early Model S built before Autopilot (pre-AP). Nothing was changed. Details: {s.fingerprint}", 1)
  if not s.force_preap_opt_in:
    return SetupStep("confirm_preap", "Is this an early Model S?",
                     "This is only for a Model S built before Autopilot (2012-2014, no Autopilot). "
                     "If your car has Autopilot, exit setup and do not continue - nothing was changed. "
                     "Confirming turns on pre-AP steering for this car.", 1,
                     "Yes, pre-AP, no Autopilot", "confirm_preap", "No, exit setup", "exit")
  if s.engaged:
    return SetupStep("engaged", "Turn openpilot off first", "Cancel openpilot, stop, and shift to Park.", 1)
  if not _stationary(s):
    return SetupStep("moving", "Stop the car", "Setup does not run while the car is moving. Stop and shift to Park.", 1)
  if s.gas_pressed:
    return SetupStep("gas", "Foot off the gas", "Keep the car stopped in Park, with your foot on the brake.", 1)

  # A failed read or a write that stopped before erase is shown once, with a
  # deliberate retry instead of silently returning to an unexplained button.
  if s.last_error:
    return SetupStep("failed", "That step did not finish",
                     "Your steering was not changed. Nothing more will happen until you try again. Details: " + s.last_error, 2,
                     "Continue", "clear_error")

  if s.epas_state != EPAS_FLASHED:
    if s.gear in ("drive", "reverse", "neutral"):
      body = f"The car says it is in {s.gear.capitalize()}, not Park. Stop, shift to Park, and hold the brake. This screen will update by itself."
      return SetupStep("park", "Shift to Park", body, 2)
    if s.gear != "park" and not s.park_confirmed:
      # Gear signal missing (Jordan's car): don't dead-end, but make the
      # driver own the Park check before any steering software step.
      body = ("The comma can't tell what gear the car is in. Set Park and hold the brake "
              "before the steering software steps, or damage will occur. "
              "Check the car screen shows P, then confirm.")
      return SetupStep("confirm_park", "Put it in Park", body, 2,
                       "I confirm it's in Park", "confirm_park")
    if s.voltage_mv is not None and not MIN_EPAS_VOLTAGE_MV <= s.voltage_mv <= MAX_EPAS_VOLTAGE_MV:
      return SetupStep("voltage", "Check the 12-volt battery",
                       f"The comma sees {s.voltage_mv / 1000:.1f} volts. Get the small 12-volt battery checked before changing steering software.", 2)
    if s.epas_state == EPAS_BACKUP_VERIFIED:
      body = ("Saved copy ready, but the comma can\'t hear everything yet. It checks again and stops before changing anything if needed. Park, hold the brake."
              if s.can_valid is False else
              "Saved copy ready, so this can be undone. This changes steering software so openpilot can turn the wheel. Park, hold the brake, don\'t turn the car off.")
      return SetupStep("flash", "Let openpilot steer?", body, 2,
                       "Update steering software", "flash_epas")
    body = ("EPAS is your electric power steering. The comma can\'t hear everything yet. This only reads and saves a copy, or stops. Park, hold the brake."
            if s.can_valid is False else
            "EPAS is your car\'s electric power steering. This only reads its software and saves a copy. Stay in Park, hold the brake.")
    if s.gear != "park":
      body += " The comma can't confirm the gear, so check the car screen shows P. Details: gear=" + str(s.gear) + ", canValid=" + str(s.can_valid) + ", fingerprint=" + str(s.fingerprint)
    return SetupStep("backup", "Save a copy first", body, 2,
                     "Save a copy", "backup_epas")

  if s.gear != "park" and (s.pedal_choice not in (PEDAL_NONE, PEDAL_INSTALLED) or (s.pedal_choice == PEDAL_INSTALLED and not s.pedal_calibrated)):
    return SetupStep("pedal_park", "Stop in Park", "The next setup choices start with the car stopped in Park.", 3)
  if s.pedal_choice not in (PEDAL_NONE, PEDAL_INSTALLED):
    return SetupStep("pedal_choice", "Do you have a comma pedal?",
                     "Speed is separate from steering. Most people have no pedal box — comma adjusts Tesla cruise and slows with regen, no throttle control. A pedal box only works gas and regen, not brakes.", 3,
                     "No pedal", "choose_no_pedal", "I have a pedal", "choose_pedal")
  if s.pedal_choice == PEDAL_NONE and s.follow_choice not in ("follow", "hold"):
    return SetupStep("follow_choice", "Follow the car in front?",
                     "Comma can tap cruise down and up for you, slowing for the car ahead and speeding back up to the speed you set. "
                     "It cannot brake or stop for you, and it stops following below about 18 mph. You brake if traffic stops or slows a lot. "
                     "You can change this later in Settings, under Speed.", 3,
                     "Follow the car in front", "choose_follow", "No, hold my speed", "choose_hold")
  if s.pedal_choice == PEDAL_INSTALLED and not s.pedal_calibrated:
    if s.gear not in ("park", "neutral"):
      return SetupStep("pedal_park", "Stop in Park", "Start stopped in Park. The next screen will tell you when to shift to Neutral.", 3)
    return SetupStep("pedal_calibration", "Teach the pedal",
                     "This teaches the comma how far your gas pedal moves. Follow the next screen; don\'t press the gas unless it asks.", 3,
                     "Start pedal setup", "calibrate_pedal")
  # Before any first drive: where, then exactly how to turn it on and off.
  # Verified in docs-nap/engagement.md + engagement.py: double-pull is
  # always on, first pull is steering only, stalk cancel or firm steering
  # stops everything, and the brake alone can leave steering on.
  if s.safety_pages_seen < 1:
    return SetupStep("first_drive", "Your first drive",
                     "Empty, straight road, clear lane lines on both sides. Daylight, dry, slow. No kids or passengers, curves, or intersections. "
                     "There is no emergency braking — you brake. Near curbs or medians with only one line, steer yourself. You are still the driver.", 4,
                     "Got it", "safety_next")
  if s.safety_pages_seen < 2:
    if s.follow_choice == "follow" and s.pedal_choice == PEDAL_NONE:
      body = ("Pull the cruise stalk twice to turn steering and following on. Pull once for steering only. "
              "Stalk up/down sets your top speed. Cancel on the stalk or steer firmly to stop it; brake alone may not stop steering. "
              "The turn signal does not make it change lanes or turn — steer yourself.")
    else:
      body = ("Engage means turn it on: pull the cruise stalk once, steering only. It can steer wrong. Steer firmly or cancel on the stalk to stop it; brake alone may not. "
              "The turn signal does not make it change lanes or turn — steer yourself.")
    return SetupStep("controls", "Turning it on and off", body, 4,
                     "Got it", "safety_next")
  if s.camera_calibration == "invalid":
    return SetupStep("camera_invalid", "Check the comma mount",
                     "The camera view looks wrong. Straighten the comma, then reset calibration (camera learning) in Device settings.", 4)
  if s.camera_calibration != "calibrated":
    return SetupStep("camera", "Let the camera learn",
                     "Drive straight on a clear road so the camera can learn. Don't turn it on yet. If anything feels wrong later, turn it off and get help.", 4,
                     "Done", "exit")
  return SetupStep("ready", "Ready",
                   "Hands on the wheel. If it steers wrong, steer firmly yourself, turn it off, and get help before trying again.", 5,
                   "Done", "exit")
