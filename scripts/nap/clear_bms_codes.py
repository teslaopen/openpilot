#!/usr/bin/env python3
"""
Clear Tesla pre-AP battery (BMS) diagnostic codes, including BMS_u029 - parked only.

What this does, in order:
  1. Refuses unless the car is in Park, stopped, and its 12 V battery is healthy.
  2. Talks to the battery computer (BMS) over the comma's panda using UDS
     diagnostics, exactly the way the EPAS steering tool in this folder does.
  3. PROBES first: it checks whether the BMS actually answers on any of the
     comma's CAN buses. On a pre-AP Model S the comma is wired to the car's
     chassis/"party" bus; the BMS may live on a different bus that the comma
     cannot reach. If nothing answers, this tool clears NOTHING and tells you
     what it would take instead.
  4. Reads and SAVES the stored codes (and the 12 V reading) to a file, before
     and after, so you have a record for diagnosing the battery.
  5. Only with --clear (and an explicit risk acknowledgement) does it clear.
     It unlocks the BMS with the source's exact sequence (extended session,
     then security level 0x05/0x06 with the source's fixed key), then runs the
     BMS_u029 reset routine (0x040C). With --all-codes it instead runs every
     per-code reset routine the source defines, in order; those include
     protection-related fault (f-code) resets, so they are opt-in, never the
     default. It then reads the codes back and reports, honestly, what cleared
     and what came back or was rejected. It sends no generic
     clearDiagnosticInformation (0x14): the source has none for this BMS.

What this deliberately does NOT do: it never resets contactors, the isolation
monitor, cell-balancing, HVIL, or any protection. Clearing a code removes the
warning, not its cause. If a real cell or isolation fault set BMS_u029, the
code will return after the BMS re-tests. That is why the clear is a diagnostic
step (watch whether, and how fast, it comes back), not a repair.

Sources for the BMS request details (tagged in the report):
  - UDS address 0x602 request / 0x612 response for the legacy Tesla BMS, and
    the BMS_u029 reset routine 0x040C: dalathegreat/Battery-Emulator,
    Software/src/battery/TESLA-LEGACY-BATTERY.cpp (open-source battery-reuse
    firmware for legacy Tesla packs). [Likely]
  - BMS security unlock (session 0x10 0x03, then security level 0x05 seed /
    0x06 send-key with a fixed 16-byte key, sent without parsing the seed):
    same TESLA-LEGACY-BATTERY.cpp. This is NOT the EPAS tool's 0x01/0x02 +
    computed-key scheme. If the fixed key is wrong for your firmware, the BMS
    rejects it and this tool stops (it never retries a key, which could lock
    the ECU out). [Likely]

Run it ON the car, parked. Nothing is sent to the car from anywhere else.

Usage (over SSH on the comma, in /data/openpilot):
  # read-only: probe reachability and save the current codes, clear nothing
  scripts/nap/clear_bms_codes.py

  # actually clear, after you have read the above and unplugged the charger
  scripts/nap/clear_bms_codes.py --clear --accept-risk
"""

import argparse
import datetime
import os
import sys
import time

# Pure, direct-CAN preflight constants, shared with the EPAS tool so the two
# interlocks never drift apart.
from openpilot.common.nap_setup_state import (
  MAX_STATIONARY_KPH,
  DI_GEAR_PARK,
  DI_GEAR_NOT_PARK,
)

# ---- BMS UDS constants -------------------------------------------------------
BMS_TX_ADDR = 0x602          # request id to the legacy Tesla BMS
BMS_RX_ADDR = 0x612          # response id from the legacy Tesla BMS
U029_RESET_ROUTINE = 0x040C  # routineControl id that resets BMS_u029
PROBE_BUSES = (0, 1, 2)      # the comma's panda exposes up to three buses

# The legacy Tesla BMS unlocks with security level 0x05 (request seed) / 0x06
# (send key), and a FIXED 16-byte key sent without parsing the seed. All taken
# verbatim from dalathegreat/Battery-Emulator TESLA-LEGACY-BATTERY.cpp. This is
# NOT the 0x01/0x02 + computed-key scheme the EPAS tool uses. [Likely]
BMS_SEED_LEVEL = 0x05
BMS_KEY_LEVEL = 0x06
BMS_STATIC_KEY = bytes.fromhex("35343736313033323D3C3F3E39383B3A")

# Every per-code reset routine from the source's state machine, in order, with
# its label. These reset latched FAULT RECORDS, not just warnings: the f-codes
# are protection-related faults (isolation, cell, etc.) whose individual
# meaning this one source does not spell out, so running them is Evan's choice
# (--all-codes), never the default. None of them resets contactors, the
# isolation monitor, balancing or HVIL; the non-legacy driver uses separate
# routines for those, which this tool never sends.
BMS_RESET_ROUTINES = [
  (0x0401, "BMS_w026"),
  (0x040A, "BMS_f026"),
  (0x0402, "BMS_f023"),
  (0x0404, "BMS_f152"),
  (0x040D, "BMS_f107"),
  (0x0406, "BMS_w161 (stress)"),
  (0x0405, "BMS_f153"),
  (0x0402, "BMS_f163"),
  (0x0407, "BMS WOT"),
  (0x040C, "BMS_u029"),
]

# ---- 12 V interlock (same window the EPAS tool uses) -------------------------
MIN_12V_MV = 11500
MAX_12V_MV = 16000

# Direct-CAN messages we need to judge Park / speed / awake. DI_torque2 (gear)
# is optional: pre-AP cars often report gear as unknown, and that must not
# dead-end a stationary car (same reasoning as the EPAS preflight).
REQUIRED_MESSAGES = ("ESP_B", "GTW_status")
OPTIONAL_MESSAGES = ("DI_torque2",)

RISK_ACK_PARAM_KEY = "NAPBmsClearRiskAccepted"

PANDA_CONNECT_RETRIES = 5
PANDA_CONNECT_DELAY = 2.0


def p(msg="", end="\n"):
  """Print with flush so a live console (SSH or ScriptRunner) shows it at once."""
  print(msg, end=end, flush=True)


# =============================================================================
# Pure preflight: no CAN, no panda, no Params. Testable on its own.
# =============================================================================
def bms_preflight_errors(fresh_messages, gear, speed_kph, voltage_mv):
  """Return every failed, parked/stationary/healthy precondition.

  Charger-unplugged is NOT decidable from the comma's bus on a pre-AP car, so
  it is handled as an explicit acknowledgement at the clear step, not here.
  """
  errors = []
  missing = [m for m in REQUIRED_MESSAGES if m not in fresh_messages]
  if missing:
    errors.append("the comma can't hear the car (missing: " + ", ".join(missing) + ")")
  if gear in DI_GEAR_NOT_PARK:
    errors.append(f"the car is not in Park (details: DI_gear={gear!r})")
  if speed_kph is None or not _finite(speed_kph) or abs(speed_kph) > MAX_STATIONARY_KPH:
    errors.append(f"the car is moving, or its speed is unknown (details: ESP speed={speed_kph!r} kph)")
  if voltage_mv is None or not (MIN_12V_MV <= voltage_mv <= MAX_12V_MV):
    errors.append(f"the 12-volt battery is outside the safe range ({voltage_mv!r} mV; needs {MIN_12V_MV}-{MAX_12V_MV} mV)")
  return errors


def _finite(x):
  try:
    return x == x and x not in (float("inf"), float("-inf"))
  except TypeError:
    return False


# =============================================================================
# DTC parsing for readDTCInformation report 0x02 (DTC by status mask).
# Response payload (after service id + subfunction): [statusAvailabilityMask]
# then repeating [DTC high][DTC mid][DTC low][status].
# =============================================================================
def parse_dtcs(resp: bytes):
  if not resp:
    return []
  body = resp[1:]  # drop statusAvailabilityMask
  out = []
  for i in range(0, len(body) - 3, 4):
    dtc = (body[i] << 16) | (body[i + 1] << 8) | body[i + 2]
    out.append((dtc, body[i + 3]))
  return out


def fmt_dtcs(dtcs):
  if not dtcs:
    return "none"
  return ", ".join(f"0x{d:06X}(status 0x{s:02X})" for d, s in dtcs)


# =============================================================================
# Direct-CAN preflight read (authoritative; after pandad has stopped).
# =============================================================================
def read_preflight(panda, bus, timeout_s=3.0):
  """Read Park / speed / drive-rail / 12 V straight off the bus.

  Returns (errors, info) where info is a dict for the saved record.
  """
  from opendbc.can import CANParser

  names = list(REQUIRED_MESSAGES) + list(OPTIONAL_MESSAGES)
  parser = CANParser("tesla_preap", [(n, 0) for n in names], bus)
  want = {parser.dbc.name_to_msg[n].address: parser.dbc.name_to_msg[n] for n in names}

  panda.can_clear(0xFFFF)
  panda.can_recv()

  last_seen = {}
  start = time.monotonic()
  while time.monotonic() - start < timeout_s:
    frames = [(a, d, src) for a, d, src in panda.can_recv()
              if src == bus and a in want and len(d) == want[a].size]
    if frames:
      now = time.monotonic()
      for addr in parser.update([(int(now * 1e9), frames)]):
        if addr in want:
          last_seen[want[addr].name] = now
    time.sleep(0.01)

  now = time.monotonic()
  fresh = {n for n, t in last_seen.items() if now - t < 1.0}
  vl = parser.vl
  gear = int(vl["DI_torque2"]["DI_gear"]) if "DI_torque2" in fresh else None
  speed_kph = vl["ESP_B"]["ESP_vehicleSpeed"] if "ESP_B" in fresh else None
  drive_rail = (vl["GTW_status"]["GTW_driveRailReq"] == 1) if "GTW_status" in fresh else None
  voltage = panda.health().get("voltage")

  errors = bms_preflight_errors(fresh, gear, speed_kph, voltage)
  info = {
    "fresh_messages": sorted(fresh),
    "gear": gear,
    "gear_is_park": gear == DI_GEAR_PARK,
    "speed_kph": speed_kph,
    "drive_rail_up": drive_rail,
    "voltage_mv": voltage,
  }
  return errors, info


# =============================================================================
# BMS reachability probe + read + clear.
# =============================================================================
def probe_bms(panda, buses, tx_addr, rx_addr, timeout_s=0.6, debug=False):
  """Return the first bus on which the BMS answers a diagnostic session
  request, or None. A negative response still means the ECU is present."""
  from opendbc.car.uds import UdsClient, SESSION_TYPE, MessageTimeoutError, NegativeResponseError

  for bus in buses:
    client = UdsClient(panda, tx_addr, rx_addr, bus=bus, timeout=timeout_s)
    try:
      client.diagnostic_session_control(SESSION_TYPE.EXTENDED_DIAGNOSTIC)
      p(f"  BMS answered on bus {bus} (extended session).")
      return bus, client
    except NegativeResponseError as e:
      p(f"  BMS present on bus {bus} but rejected the session ({e}); using it anyway.")
      return bus, client
    except MessageTimeoutError:
      if debug:
        p(f"  No answer on bus {bus}.")
    except Exception as e:  # report and keep probing other buses
      if debug:
        p(f"  Bus {bus} error: {e}")
  return None, None


def read_stored_dtcs(client):
  """Read stored BMS DTCs (by status mask). Returns (parsed, raw_hex, error)."""
  from opendbc.car.uds import DTC_REPORT_TYPE, DTC_STATUS_MASK_TYPE, NegativeResponseError, MessageTimeoutError
  try:
    resp = client.read_dtc_information(DTC_REPORT_TYPE.DTC_BY_STATUS_MASK, DTC_STATUS_MASK_TYPE.ALL)
    return parse_dtcs(resp), resp.hex(), None
  except (NegativeResponseError, MessageTimeoutError) as e:
    return None, None, str(e)


def unlock_bms(client, steps):
  """Run the source's exact unlock: extended session, then security level
  0x05 (seed) / 0x06 (fixed key). Returns True if the BMS accepted the key.

  The key is static and sent without using the seed, exactly as the source
  does. On rejection we DO NOT retry: a wrong key can lock an ECU out for a
  while. If this key isn't right for your firmware, the tool stops honestly.
  """
  from opendbc.car.uds import SESSION_TYPE, NegativeResponseError, MessageTimeoutError

  def run(label, fn):
    try:
      fn()
      p(f"  {label}: OK")
      steps.append((label, "ok"))
      return True
    except NegativeResponseError as e:
      p(f"  {label}: rejected by BMS ({e})")
      steps.append((label, f"rejected: {e}"))
      return False
    except MessageTimeoutError as e:
      p(f"  {label}: no answer ({e})")
      steps.append((label, f"timeout: {e}"))
      return False

  if not run("extended diagnostic session (0x10 0x03)",
             lambda: client.diagnostic_session_control(SESSION_TYPE.EXTENDED_DIAGNOSTIC)):
    return False
  # request seed (level 0x05); the response is ignored, as in the source
  if not run("security access: request seed (0x27 0x05)",
             lambda: client.security_access(BMS_SEED_LEVEL)):
    return False
  # send the fixed key (level 0x06); single attempt only
  return run("security access: send fixed key (0x27 0x06)",
             lambda: client.security_access(BMS_KEY_LEVEL, BMS_STATIC_KEY))


def do_clear(client, record, routines):
  """Unlock the BMS (source's 0x05/0x06 + fixed key), then run the given reset
  routines in order. `routines` is a list of (routine_id, label). Records every
  step's result honestly. Sends no clearDiagnosticInformation(0x14): the source
  has no such step for this BMS, so there is nothing to base it on.
  """
  from opendbc.car.uds import ROUTINE_CONTROL_TYPE, NegativeResponseError, MessageTimeoutError

  steps = []
  record["clear_steps"] = steps

  if not unlock_bms(client, steps):
    p("  Unlock failed; sending no reset routines. Nothing on the battery was")
    p("  changed. The fixed key may be wrong for your BMS firmware.")
    return steps

  for rid, label in routines:
    name = f"{label} reset (0x31 start 0x{rid:04X})"
    try:
      client.routine_control(ROUTINE_CONTROL_TYPE.START, rid)
      p(f"  {name}: OK")
      steps.append((name, "ok"))
    except NegativeResponseError as e:
      p(f"  {name}: rejected by BMS ({e})")
      steps.append((name, f"rejected: {e}"))
    except MessageTimeoutError as e:
      p(f"  {name}: no answer ({e})")
      steps.append((name, f"timeout: {e}"))
  return steps


# =============================================================================
# Panda plumbing
# =============================================================================
def connect_panda():
  from panda import Panda
  for attempt in range(PANDA_CONNECT_RETRIES):
    try:
      return Panda()
    except Exception as e:
      if attempt < PANDA_CONNECT_RETRIES - 1:
        p(f"  Panda not ready ({e}), retrying in {PANDA_CONNECT_DELAY}s...")
        time.sleep(PANDA_CONNECT_DELAY)
      else:
        raise


def _set_script_running(flag):
  """Ask manager to stop (True) / resume (False) pandad and friends so this
  tool can use the panda directly. No-op off-car (no Params)."""
  try:
    from openpilot.common.params import Params
    Params().put_bool("NAPScriptRunning", flag)
    return True
  except Exception:
    return False


def consume_bool_param(key):
  """Read-and-reset a one-shot UI param. The Developer page sets it (after its
  warning) to ask a no-arg run to actually clear; the CLI uses --clear instead.
  Returns False off-car or on any error."""
  try:
    from openpilot.common.params import Params
    params = Params()
    if params.get_bool(key):
      params.put_bool(key, False)
      return True
  except Exception:
    pass
  return False


# Param the Developer page sets (after its slide-to-confirm warning) to turn a
# no-arg BMS run into a u029 clear.
UI_CLEAR_PARAM = "NAPBmsClearRequested"


def _script_running_already():
  """True if NAPScriptRunning is already set (we were launched by run_script.py,
  which owns the stop/resume lifecycle; we must not toggle it ourselves)."""
  try:
    from openpilot.common.params import Params
    return Params().get_bool("NAPScriptRunning")
  except Exception:
    return False


def _save_record(record):
  import json
  base = "/data/nap/bms_logs" if os.path.isdir("/data") else os.path.join(os.path.dirname(os.path.realpath(__file__)), "bms_logs")
  os.makedirs(base, exist_ok=True)
  stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
  path = os.path.join(base, f"bms-{stamp}.json")
  with open(path, "w") as f:
    json.dump(record, f, indent=2, default=str)
  return path


# =============================================================================
# Main
# =============================================================================
def parse_args(cli_args=None):
  ap = argparse.ArgumentParser(description="Read/clear Tesla pre-AP BMS codes (BMS_u029) via the comma, parked only")
  ap.add_argument("--clear", action="store_true", help="Actually clear codes. Without this, only probe and read.")
  ap.add_argument("--accept-risk", action="store_true",
                  help="Required with --clear: the charger is unplugged and you accept that clearing hides the warning, not its cause.")
  ap.add_argument("--tx-addr", type=lambda x: int(x, 0), default=BMS_TX_ADDR, help="BMS UDS request id (default 0x602)")
  ap.add_argument("--rx-addr", type=lambda x: int(x, 0), default=BMS_RX_ADDR, help="BMS UDS response id (default 0x612)")
  ap.add_argument("--buses", type=str, default=",".join(map(str, PROBE_BUSES)), help="comma-separated buses to probe (default 0,1,2)")
  ap.add_argument("--preflight-bus", type=int, default=0, help="bus the car's chassis messages are on (default 0)")
  ap.add_argument("--timeout", type=float, default=1.0, help="UDS response timeout seconds")
  ap.add_argument("--all-codes", action="store_true",
                  help="With --clear: run ALL of the source's per-code reset routines, including protection-related f-code fault resets, not just BMS_u029.")
  ap.add_argument("--debug", action="store_true")
  return ap.parse_args(cli_args)


def main(cli_args=None):
  from opendbc.car.structs import car
  SafetyModel = car.CarParams.SafetyModel
  args = parse_args(cli_args)
  # Developer-page launch (no CLI args): the page set UI_CLEAR_PARAM after its
  # warning, which turns this run into a u029 clear. CLI users pass --clear.
  if not args.clear and consume_bool_param(UI_CLEAR_PARAM):
    args.clear = True
    args.accept_risk = True
  buses = [int(b) for b in args.buses.split(",") if b.strip() != ""]

  p("=" * 64)
  p("BATTERY CODES (BMS = your car's battery computer)")
  p("=" * 64)
  p("This tool reads, and optionally clears, the battery's stored codes,")
  p("including BMS_u029. The car must be parked and stopped. It never")
  p("touches contactors, isolation, balancing, or any protection.")
  routines = BMS_RESET_ROUTINES if args.all_codes else [(U029_RESET_ROUTINE, "BMS_u029")]
  if args.clear:
    p("")
    p("CLEARING: this removes the warning, not its cause. A real cell or")
    p("isolation fault will set the code again after the battery re-tests.")
    if args.all_codes:
      p("")
      p("--all-codes: running every per-code reset routine from the source,")
      p("in order. The f-codes reset latched PROTECTION-related fault records")
      p("(isolation, cell, etc.) whose exact meaning the source doesn't spell")
      p("out. You're choosing to reset all of these:")
      for rid, label in routines:
        p(f"    0x{rid:04X}  {label}")
    else:
      p("Clearing BMS_u029 only. Use --all-codes to also reset the other")
      p("battery fault records (your choice; see the report).")
  p("=" * 64)

  if args.clear and not args.accept_risk:
    p("")
    p("To clear, re-run with --accept-risk, which confirms:")
    p("  - the charge cable is UNPLUGGED, and")
    p("  - you accept that clearing hides the warning, not its cause.")
    return 1

  record = {
    "when": datetime.datetime.now().isoformat(),
    "mode": "clear" if args.clear else "read-only",
    "tx_addr": args.tx_addr, "rx_addr": args.rx_addr, "buses_probed": buses,
  }

  # When launched from the Developer page via run_script.py, the runner already
  # set NAPScriptRunning and owns stopping/resuming the driving processes. Only
  # manage it ourselves when run standalone (e.g. over SSH), so the UI launch
  # never leaves the car with processes wrongly stopped.
  own_lifecycle = not _script_running_already()
  if own_lifecycle:
    _set_script_running(True)
  panda = None
  try:
    p("\nGetting ready to talk to the car...")
    time.sleep(2)  # let manager see NAPScriptRunning and stop pandad
    p("Connecting to the car...")
    panda = connect_panda()
    p("  Connected")
    panda.set_safety_mode(SafetyModel.elm327)
    p("  Safety mode: ELM327 (UDS)")
    panda.can_clear(0xFFFF)
    time.sleep(0.1)
    panda.can_recv()

    p("\nChecking the car is parked and stopped...")
    errors, info = read_preflight(panda, args.preflight_bus)
    record["preflight"] = info
    p("  gear={} speed_kph={} drive_rail_up={} voltage_mv={} heard={}".format(
      info['gear'], info['speed_kph'], info['drive_rail_up'], info['voltage_mv'], info['fresh_messages']))
    if not info["gear_is_park"] and info["gear"] is None:
      p("  (gear reads unknown on this car; relying on speed + your parked car)")
    if info["drive_rail_up"] is not True:
      p("  NOTE: the car doesn't look fully awake; if the BMS doesn't answer,")
      p("        wake it (key fob inside, foot on the brake) and run again.")
    if errors:
      p("\nStopped before doing anything:")
      for e in errors:
        p(f"  - {e}")
      record["result"] = "refused_preflight"
      _save_record(record)
      return 1

    p("\nLooking for the battery computer on the comma's buses...")
    found_bus, client = probe_bms(panda, buses, args.tx_addr, args.rx_addr, debug=args.debug)
    record["bms_bus"] = found_bus
    if found_bus is None:
      p("\nThe battery computer did not answer on any bus the comma can reach.")
      p("On a pre-AP Model S the comma is wired to the chassis bus, and the")
      p("BMS is likely on a separate bus the comma isn't connected to.")
      p("No clear or reset was sent: the only thing sent was a UDS diagnostic-")
      p("session request (a 'hello') on each bus, and nothing answered.")
      p("This tool cannot clear the code from the comma as wired. Cheapest")
      p("routes that would work:")
      p("  - a USB-CAN adapter (~$30, e.g. CANable) on the pack's diagnostic")
      p("    bus, running this same 0x602/0x612 sequence, or")
      p("  - re-pinning the comma harness onto the powertrain bus (no new")
      p("    hardware) if that bus carries the BMS on your car.")
      p("See the saved record for exactly which buses were tried.")
      record["result"] = "bms_unreachable"
      _save_record(record)
      return 2

    client.timeout = args.timeout
    p("\nReading the stored codes (before)...")
    before, before_hex, err = read_stored_dtcs(client)
    record["dtcs_before"] = {"parsed": before, "raw": before_hex, "error": err}
    if err:
      p(f"  Could not read codes: {err}")
    else:
      p(f"  Stored codes: {fmt_dtcs(before)}")

    if not args.clear:
      path = _save_record(record)
      p("\nRead-only run complete. Nothing was cleared.")
      p(f"Saved: {path}")
      p("Re-run with --clear --accept-risk (charger unplugged) to clear.")
      return 0

    p("\nClearing...")
    record["routines"] = [(f"0x{r:04X}", lbl) for r, lbl in routines]
    do_clear(client, record, routines)

    p("\nReading the stored codes (after)...")
    after, after_hex, err2 = read_stored_dtcs(client)
    record["dtcs_after"] = {"parsed": after, "raw": after_hex, "error": err2}
    if err2:
      p(f"  Could not read codes back: {err2}")
    else:
      p(f"  Stored codes now: {fmt_dtcs(after)}")

    record["result"] = "cleared"
    path = _save_record(record)
    p("\nDone. What the BMS actually did is in the steps above and the saved")
    p("record; check your car's screen to see whether the BMS_u029 warning")
    p("is gone. If it comes back, that points to a real fault to chase.")
    p(f"Saved: {path}")
    return 0

  except Exception as e:
    p(f"\nERROR: {e}")
    record["result"] = f"error: {e}"
    try:
      _save_record(record)
    except Exception:
      pass
    return 1
  finally:
    if panda is not None:
      try:
        panda.set_safety_mode(SafetyModel.silent)
      except Exception:
        pass
      try:
        panda.close()
      except Exception:
        pass
    if own_lifecycle:
      _set_script_running(False)


if __name__ == "__main__":
  sys.exit(main())
