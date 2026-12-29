#!/usr/bin/env python3
"""
Read, save and (optionally) clear stored diagnostic trouble codes (DTCs) from a
Tesla pre-AP computer the comma can reach - parked only.

Scope, honestly:
  The ONLY ECU with a diagnostic address sourced in this repo is the power-
  steering computer (EPAS) at UDS 0x730 (scripts/nap/flash_epas.py). So that is
  the default and only built-in target. Reading DTCs (UDS service 0x19) is
  passive. Clearing uses the UDS-standard clearDiagnosticInformation (0x14); if
  the ECU asks for security it uses the EPAS seed->key from flash_epas.py, which
  is sourced for 0x730.

  Left out on purpose (no trustworthy source for the address and/or clear step):
    - The battery computer (BMS), incl. BMS_u029: use clear_bms_codes.py, which
      has the BMS's own unlock and reset routines.
    - Every other ECU (ABS/ESP, body, gateway, DI, ...): no sourced diagnostic
      address. You may pass --tx-addr to target one, but the tool says plainly
      that the address is unverified and you own that choice.

Parked-only, same interlock as the EPAS tool. It changes no protection and
writes no firmware. Run it ON the car; nothing is sent to the car from here.

Usage (on the comma, parked):
  scripts/nap/clear_dtcs.py                      # read + save EPAS DTCs
  scripts/nap/clear_dtcs.py --clear --accept-risk  # clear EPAS DTCs (0x14)
  scripts/nap/clear_dtcs.py --tx-addr 0x... --clear --accept-risk  # unverified ECU
"""

import argparse
import datetime
import os
import sys
import time

# Reuse the BMS tool's parked preflight, panda plumbing and DTC parsing so the
# two tools share one interlock and never drift apart.
from scripts.nap.clear_bms_codes import (
  read_preflight, connect_panda, read_stored_dtcs, fmt_dtcs,
  _set_script_running, _script_running_already, consume_bool_param,
)

# Param the Developer page sets (after its slide-to-confirm warning) to turn a
# no-arg EPAS run into a DTC clear.
UI_CLEAR_PARAM = "NAPDtcClearRequested"

# EPAS UDS diagnostic address (sourced: scripts/nap/flash_epas.py DEFAULT_CAN_ADDR).
EPAS_TX_ADDR = 0x730
KNOWN_SOURCED = {EPAS_TX_ADDR: "EPAS (power steering)"}


def p(msg="", end="\n"):
  print(msg, end=end, flush=True)


def _epas_unlock(client, steps):
  """EPAS security access (level 0x01/0x02 + seed->key), from flash_epas.py.
  Returns True if unlocked. Single attempt; no key retry."""
  from scripts.nap.flash_epas import get_security_access_key
  from opendbc.car.uds import ACCESS_TYPE, NegativeResponseError, MessageTimeoutError
  try:
    seed = client.security_access(ACCESS_TYPE.REQUEST_SEED)
    if seed and not any(seed):
      steps.append(("security access", "already unlocked"))
      return True
    client.security_access(ACCESS_TYPE.SEND_KEY, get_security_access_key(seed))
    p("  security access: granted")
    steps.append(("security access", "ok"))
    return True
  except (NegativeResponseError, MessageTimeoutError) as e:
    p(f"  security access: failed ({e})")
    steps.append(("security access", f"failed: {e}"))
    return False


def do_clear_dtcs(client, record):
  """Clear all stored DTCs with the standard 0x14, unlocking with the EPAS
  seed->key only if the ECU demands security (NRC 0x33)."""
  from opendbc.car.uds import (
    SESSION_TYPE, DTC_GROUP_TYPE, NegativeResponseError, MessageTimeoutError,
  )
  steps = []
  record["clear_steps"] = steps

  def step(label, fn):
    try:
      fn()
      p(f"  {label}: OK")
      steps.append((label, "ok"))
      return True
    except NegativeResponseError as e:
      p(f"  {label}: rejected ({e})")
      steps.append((label, f"rejected: {e}"))
      return e
    except MessageTimeoutError as e:
      p(f"  {label}: no answer ({e})")
      steps.append((label, f"timeout: {e}"))
      return False

  step("extended diagnostic session", lambda: client.diagnostic_session_control(SESSION_TYPE.EXTENDED_DIAGNOSTIC))
  res = step("clear all DTCs (0x14, group 0xFFFFFF)", lambda: client.clear_diagnostic_information(DTC_GROUP_TYPE.ALL))
  if isinstance(res, NegativeResponseError) and res.error_code == 0x33:  # securityAccessDenied
    p("  ECU wants security access; unlocking...")
    if _epas_unlock(client, steps):
      step("clear all DTCs (0x14, retry after unlock)", lambda: client.clear_diagnostic_information(DTC_GROUP_TYPE.ALL))
  return steps


def _save_record(record):
  import json
  base = "/data/nap/dtc_logs" if os.path.isdir("/data") else os.path.join(os.path.dirname(os.path.realpath(__file__)), "dtc_logs")
  os.makedirs(base, exist_ok=True)
  stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
  path = os.path.join(base, f"dtc-{stamp}.json")
  with open(path, "w") as f:
    json.dump(record, f, indent=2, default=str)
  return path


def parse_args(cli_args=None):
  ap = argparse.ArgumentParser(description="Read/clear Tesla pre-AP DTCs (default: EPAS 0x730), parked only")
  ap.add_argument("--clear", action="store_true", help="Actually clear DTCs. Without this, only read and save.")
  ap.add_argument("--accept-risk", action="store_true",
                  help="Required with --clear: you accept that clearing hides faults, not their cause.")
  ap.add_argument("--tx-addr", type=lambda x: int(x, 0), default=EPAS_TX_ADDR,
                  help="UDS request address (default 0x730 = EPAS, the only sourced one)")
  ap.add_argument("--rx-addr", type=lambda x: int(x, 0), default=None, help="UDS response address (default: tx+8)")
  ap.add_argument("--preflight-bus", type=int, default=0)
  ap.add_argument("--timeout", type=float, default=1.0)
  return ap.parse_args(cli_args)


def main(cli_args=None):
  from opendbc.car.structs import car
  from opendbc.car.uds import UdsClient, SESSION_TYPE, MessageTimeoutError, NegativeResponseError, get_rx_addr_for_tx_addr
  SafetyModel = car.CarParams.SafetyModel
  args = parse_args(cli_args)
  # Developer-page launch (no CLI args): the page set UI_CLEAR_PARAM after its
  # warning, which turns this run into a clear. CLI users pass --clear.
  if not args.clear and consume_bool_param(UI_CLEAR_PARAM):
    args.clear = True
    args.accept_risk = True
  rx_addr = args.rx_addr if args.rx_addr is not None else get_rx_addr_for_tx_addr(args.tx_addr)
  label = KNOWN_SOURCED.get(args.tx_addr)

  p("=" * 64)
  p("FAULT CODES (DTCs) on a car computer")
  p("=" * 64)
  if label:
    p(f"Target: {label}, UDS 0x{args.tx_addr:03X}. The car must be parked and stopped.")
  else:
    p(f"Target: UDS 0x{args.tx_addr:03X} - NOT a sourced address. You're choosing")
    p("this; the tool can't vouch for which computer it is or what clearing does.")
  if args.clear:
    p("CLEARING removes the stored faults, not their cause; a live fault returns.")
  p("=" * 64)

  if args.clear and not args.accept_risk:
    p("\nTo clear, re-run with --accept-risk.")
    return 1

  record = {
    "when": datetime.datetime.now().isoformat(),
    "mode": "clear" if args.clear else "read-only",
    "tx_addr": args.tx_addr, "rx_addr": rx_addr, "target": label or "unverified",
  }

  own_lifecycle = not _script_running_already()
  if own_lifecycle:
    _set_script_running(True)
  panda = None
  try:
    p("\nGetting ready to talk to the car...")
    time.sleep(2)
    panda = connect_panda()
    panda.set_safety_mode(SafetyModel.elm327)
    panda.can_clear(0xFFFF)
    time.sleep(0.1)
    panda.can_recv()

    p("\nChecking the car is parked and stopped...")
    errors, info = read_preflight(panda, args.preflight_bus)
    record["preflight"] = info
    p(f"  gear={info['gear']} speed_kph={info['speed_kph']} voltage_mv={info['voltage_mv']} heard={info['fresh_messages']}")
    if errors:
      p("\nStopped before doing anything:")
      for e in errors:
        p(f"  - {e}")
      record["result"] = "refused_preflight"
      _save_record(record)
      return 1

    client = UdsClient(panda, args.tx_addr, rx_addr, bus=args.preflight_bus, timeout=max(args.timeout, 0.6))
    p(f"\nContacting the computer at 0x{args.tx_addr:03X}...")
    try:
      client.diagnostic_session_control(SESSION_TYPE.EXTENDED_DIAGNOSTIC)
      p("  It answered.")
    except NegativeResponseError:
      p("  It answered (rejected the session, but it's there).")
    except MessageTimeoutError:
      p(f"\nNo answer at 0x{args.tx_addr:03X}. Only a diagnostic 'hello' was sent, and nothing")
      p("replied. Nothing was cleared. The computer may be on a bus the comma")
      p("isn't wired to, or the car may not be awake.")
      record["result"] = "ecu_unreachable"
      _save_record(record)
      return 2

    client.timeout = args.timeout
    p("\nReading stored codes (before)...")
    before, before_hex, err = read_stored_dtcs(client)
    record["dtcs_before"] = {"parsed": before, "raw": before_hex, "error": err}
    p(f"  {('Stored codes: ' + fmt_dtcs(before)) if err is None else ('Could not read: ' + err)}")

    if not args.clear:
      path = _save_record(record)
      p(f"\nRead-only run complete. Nothing was cleared.\nSaved: {path}")
      return 0

    p("\nClearing...")
    do_clear_dtcs(client, record)
    p("\nReading stored codes (after)...")
    after, after_hex, err2 = read_stored_dtcs(client)
    record["dtcs_after"] = {"parsed": after, "raw": after_hex, "error": err2}
    p(f"  {('Stored codes now: ' + fmt_dtcs(after)) if err2 is None else ('Could not read back: ' + err2)}")
    record["result"] = "cleared"
    path = _save_record(record)
    p(f"\nDone. See the steps above and the saved record.\nSaved: {path}")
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
