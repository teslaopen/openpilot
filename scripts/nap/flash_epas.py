#!/usr/bin/env python3
"""
Tesla Pre-AP EPAS Firmware Flasher (GUI version)
Extracts, patches, and flashes the EPAS (Electric Power Assisted Steering)
firmware to enable openpilot steering control on pre-AP Tesla vehicles.

Firmware modifications:
  - Patches EPB_epasEACAllow to always return 1
  - Patches GTW_epasControlType to always return 1
  - Patches GTW_epasLDWEnable to always return 1
  (The actual CAN messages must still be present on the bus)

Based on the Tinkla EPAS flasher by the openpilot Tesla community.

CRITICAL: This permanently modifies EPAS firmware. Ensure you have a backup.
Uses direct Panda access with UDS protocol (stops pandad via ScriptRunner).
"""

import argparse
import os
import sys
import time
import struct
import hashlib
import binascii
import datetime

from openpilot.common.nap_setup_state import EPAS_REQUIRED_MESSAGES, epas_preflight_errors

# ============================================
# Firmware Constants
# ============================================
FW_MD5SUM = "9e51ddd80606fbdaaf604c73c8dde0d1"
FW_START_ADDR = 0x7000
FW_END_ADDR = 0x45FFF
FW_SIZE = FW_END_ADDR - FW_START_ADDR + 1
BOOTLOADER_ADDR = 0x3ff7000

# UDS defaults
DEFAULT_CAN_ADDR = 0x730
DEFAULT_CAN_BUS = 0
DEFAULT_BOOTLOADER_FILE = "epas-bootloader-0x3ff7000-0x3ffacbd.bin"
BOOTLOADER_MD5SUM = "09cdd03705692725290942f4065c2706"
BOOTLOADER_SIZE = 15550
RISK_ACK_PARAM_KEY = "NAPEpasRiskAccepted"

# Panda connection
PANDA_CONNECT_RETRIES = 5
PANDA_CONNECT_DELAY = 2.0

EPAS_PATCHES = [
  # load 1 instead of extracting EPB_epasEACAllow
  (0x031750, b"\x80\xff\x74\x2b", b"\x20\x56\x01\x00"),
  # load 1 instead of extracting GTW_epasControlType
  (0x031892, b"\x80\xff\x32\x2a", b"\x20\x56\x01\x00"),
  # load 1 instead of extracting GTW_epasLDWEnable
  (0x031974, b"\x80\xff\x50\x29", b"\x20\x56\x01\x00"),
]


def p(msg="", end="\n"):
  """Print with flush for real-time ScriptRunner display."""
  print(msg, end=end, flush=True)


def progress_bar(current, total, prefix="", width=24):  # fits mici 536px canvas with percent visible
  """Simple text progress bar."""
  pct = current / total if total > 0 else 0
  filled = int(width * pct)
  bar = "#" * filled + "-" * (width - filled)
  p(f"  {prefix}[{bar}] {pct*100:.1f}%")


def _consume_ui_risk_ack() -> bool:
  """
  Consume one-time EPAS risk acknowledgment set by UI.

  Returns True when a valid acknowledgment token was present.
  """
  try:
    from openpilot.common.params import Params
    params = Params()
    accepted = params.get_bool(RISK_ACK_PARAM_KEY)
    if accepted:
      params.put_bool(RISK_ACK_PARAM_KEY, False)
    return accepted
  except Exception:
    return False


def _ensure_risk_ack(args) -> bool:
  """
  Require explicit risk acknowledgment for operations that write EPAS firmware.

  When launched from the ScriptRunner UI, risk is acknowledged by the user
  pressing Start after reading the on-screen warnings.  CLI users must pass
  --accept-risk.
  """
  if args.extract_only:
    return True

  if args.accept_risk:
    return True

  if _consume_ui_risk_ack():
    return True


  p("")
  p("RISK ACKNOWLEDGMENT REQUIRED")
  p("- This changes software inside your electric power steering (EPAS).")
  p("- Losing power partway through can leave the steering not working.")
  p("- By proceeding, you assume this risk.")
  p("")
  p("Re-run with --accept-risk to continue from CLI,")
  p("or start from UI and press the explicit risk agreement prompt.")
  return False


# ============================================
# Security Access Algorithm (Tesla-specific)
# ============================================
def get_security_access_key(seed):
  key = 0xc541a9

  mask = struct.unpack('<I', seed.ljust(4, b'\x00'))[0] | 0x20000000
  for _i in range(32):
    msb = key & 1 ^ mask & 1
    mask = mask >> 1
    key = key >> 1
    if msb != 0:
      key = (key | msb << 0x17) ^ 0x109028

  mask = 0x55f222f9
  for _i in range(32):
    msb = key & 1 ^ mask & 1
    mask = mask >> 1
    key = key >> 1
    if msb != 0:
      key = (key | msb << 0x17) ^ 0x109028

  key = bytes([
    (key & 0xff0) >> 4,
    (key & 0xf000) >> 8 | (key & 0xf00000) >> 20,
    (key & 0xf0000) >> 16 | (key & 0xf) << 4,
  ])

  return key


# ============================================
# UDS Helper Functions
# ============================================
def _unlock(uds_client):
  """Security access; a zero seed means the ECU is already unlocked."""
  from opendbc.car.uds import ACCESS_TYPE
  p("Requesting security access seed...")
  seed = uds_client.security_access(ACCESS_TYPE.REQUEST_SEED)
  p(f"  Seed: 0x{seed.hex()}")
  if seed and not any(seed):
    p("  ECU already unlocked")
    return
  p("Sending security access key...")
  key = get_security_access_key(seed)
  p(f"  Key: 0x{key.hex()}")
  uds_client.security_access(ACCESS_TYPE.SEND_KEY, key)


def wait_for_ecu(uds_client):
  """Wait for ECU to respond after reboot."""
  from opendbc.car.uds import MessageTimeoutError, NegativeResponseError

  p("  Waiting for ECU .", end="")
  prev_timeout = uds_client.timeout
  uds_client.timeout = 0.1
  try:
    for _ in range(50):
      try:
        uds_client.tester_present()
        p("")
        return
      except (MessageTimeoutError, NegativeResponseError):
        p(".", end="")
  finally:
    uds_client.timeout = prev_timeout
  raise Exception("the steering did not answer after restarting")


def extract_firmware(uds_client, start_addr, end_addr):
  """Extract firmware from EPAS ECU via UDS."""
  from opendbc.car.uds import SESSION_TYPE

  p("Starting extended diagnostic session...")
  uds_client.diagnostic_session_control(SESSION_TYPE.EXTENDED_DIAGNOSTIC)

  _unlock(uds_client)

  p("Extracting firmware...")
  p(f"  Start addr: {hex(start_addr)}")
  p(f"  End addr:   {hex(end_addr)}")
  total = end_addr - start_addr + 1
  fw = b""
  chunk_size = 128
  chunks_done = 0
  total_chunks = (total + chunk_size - 1) // chunk_size
  report_every = max(1, total_chunks // 20)  # report ~20 times

  for addr in range(start_addr, end_addr + 1, chunk_size):
    dat = uds_client.read_memory_by_address(addr, chunk_size)
    if len(dat) != chunk_size:
      raise Exception(f"Expected {chunk_size} bytes but got {len(dat)} at addr {hex(addr)}")
    fw += dat
    chunks_done += 1
    if chunks_done % report_every == 0 or chunks_done == total_chunks:
      progress_bar(chunks_done, total_chunks, "Extract: ")

  p(f"  Extracted {len(fw)} bytes")
  return fw


def update_checksums(fw, offset, restore=False):
  """Recalculate firmware checksums after patching."""
  for addr in [0x79c0, 0x79d0]:
    idx = addr - offset
    if idx < 0:
      raise Exception(f"Checksum address {hex(addr)} is before firmware start")

    start = struct.unpack('<I', fw[idx:idx + 4])[0]
    end = struct.unpack('<I', fw[idx + 4:idx + 8])[0]

    if start < offset or end < start:
      raise Exception(f"Invalid checksum range {hex(start)}-{hex(end)}")
    if end - offset >= len(fw):
      raise Exception(f"Checksum end addr {hex(end)} is outside firmware range")

    crc32 = binascii.crc32(fw[start - offset:end - offset + 1])
    cksum = struct.pack("<I", crc32)

    if not restore:
      changed = "CHANGED" if cksum != fw[idx + 8:idx + 12] else "unchanged"
      p(f"  {hex(start)}-{hex(end)}: CRC32={hex(crc32)} ({changed})")

    fw = fw[:idx + 8] + cksum + fw[idx + 12:]

  return fw


def patch_firmware(fw, offset, restore=False):
  """Apply or revert EPAS firmware patches."""
  mods = [list(mod) for mod in EPAS_PATCHES]

  for addr, old_val, new_val in mods:
    idx = addr - offset
    if idx < 0:
      raise Exception(f"Patch address {hex(addr)} is before firmware start")

    if restore:
      if fw[idx:idx + len(old_val)] != new_val:
        continue
      tmp = old_val
      old_val = new_val
      new_val = tmp
    else:
      p(f"  {hex(addr)}: 0x{fw[idx:idx + len(old_val)].hex()} -> 0x{new_val.hex()}")
      if len(old_val) != len(new_val):
        raise Exception(f"Patch size mismatch at {hex(addr)}")
      if fw[idx:idx + len(old_val)] != old_val:
        raise Exception(f"Unexpected firmware content at {hex(addr)}: " +
                        f"0x{fw[idx:idx + len(old_val)].hex()} != 0x{old_val.hex()}")

    fw = fw[:idx] + new_val + fw[idx + len(new_val):]

  return fw


def load_bootloader(bootloader_path):
  with open(bootloader_path, "rb") as f:
    fw = f.read()
  bl_md5 = hashlib.md5(fw).hexdigest()
  if len(fw) != BOOTLOADER_SIZE or bl_md5 != BOOTLOADER_MD5SUM:
    raise Exception("Bootloader integrity check failed! " +
                    f"Expected md5={BOOTLOADER_MD5SUM} size={BOOTLOADER_SIZE}, " +
                    f"got md5={bl_md5} size={len(fw)}")
  return fw


def flash_bootloader(uds_client, bootloader, start_addr):
  """Flash bootloader to EPAS ECU. Image was validated before extraction."""
  from opendbc.car.uds import SESSION_TYPE, ROUTINE_CONTROL_TYPE
  fw = bootloader
  fw_len = len(fw)
  end_addr = start_addr + fw_len - 1
  p(f"  Bootloader size: {fw_len} bytes")

  p("Starting programming session...")
  uds_client.diagnostic_session_control(SESSION_TYPE.PROGRAMMING)
  wait_for_ecu(uds_client)

  _unlock(uds_client)

  p("Requesting download...")
  p(f"  Start addr: {hex(start_addr)}")
  p(f"  End addr:   {hex(end_addr)}")
  p(f"  Size:       {hex(fw_len)}")
  block_size = uds_client.request_download(start_addr, fw_len)

  p("Transferring bootloader...")
  p(f"  Block size: {block_size}")
  chunk_size = block_size - 2
  if chunk_size <= 0:
    raise Exception(f"Invalid block size {block_size} returned by ECU")
  cnt = 0
  total_chunks = (fw_len + chunk_size - 1) // chunk_size
  report_every = max(1, total_chunks // 10)

  for i in range(0, fw_len, chunk_size):
    cnt += 1
    uds_client.transfer_data(cnt & 0xFF, fw[i:i + chunk_size])
    if cnt % report_every == 0 or i + chunk_size >= fw_len:
      progress_bar(cnt, total_chunks, "Bootloader: ")

  p("Requesting transfer exit...")
  uds_client.request_transfer_exit()

  p("Entering bootloader...")
  uds_client.routine_control(ROUTINE_CONTROL_TYPE.START, 0x0301,
                             struct.pack(">I", start_addr))
  p("  Bootloader flashed successfully")


def flash_firmware(uds_client, fw_slice, start_addr, end_addr):
  """Flash modified firmware to EPAS ECU."""
  from opendbc.car.uds import (SESSION_TYPE, ROUTINE_CONTROL_TYPE,
                                ROUTINE_IDENTIFIER_TYPE, RESET_TYPE, MessageTimeoutError)

  slice_len = end_addr - start_addr + 1
  if slice_len != len(fw_slice):
    raise Exception(f"Firmware size mismatch: expected {slice_len}, got {len(fw_slice)}")

  start_and_length = struct.pack('>II', start_addr, slice_len)

  p("Erasing memory...")
  p(f"  Start addr: {hex(start_addr)}")
  p(f"  End addr:   {hex(end_addr)}")
  p(f"  Size:       {hex(slice_len)}")
  uds_client.routine_control(ROUTINE_CONTROL_TYPE.START,
                             ROUTINE_IDENTIFIER_TYPE.ERASE_MEMORY,
                             start_and_length)

  p("Requesting download...")
  block_size = uds_client.request_download(start_addr, slice_len)

  p("Transferring firmware...")
  p(f"  Block size: {block_size}")
  chunk_size = block_size - 2
  if chunk_size <= 0:
    raise Exception(f"Invalid block size {block_size} returned by ECU")
  cnt = 0
  total_chunks = (slice_len + chunk_size - 1) // chunk_size
  report_every = max(1, total_chunks // 20)

  for i in range(0, slice_len, chunk_size):
    cnt += 1
    uds_client.transfer_data(cnt & 0xFF, fw_slice[i:i + chunk_size])
    if cnt % report_every == 0 or i + chunk_size >= slice_len:
      progress_bar(cnt, total_chunks, "Firmware: ")

  p("Requesting transfer exit...")
  uds_client.request_transfer_exit()

  p("Resetting ECU...")
  wait_for_ecu(uds_client)
  try:
    uds_client.ecu_reset(RESET_TYPE.HARD | 0x80)
  except MessageTimeoutError:
    # suppress-response bit set, timeout expected (waits for reboot)
    pass
  wait_for_ecu(uds_client)

  p("Starting extended diagnostic session...")
  uds_client.diagnostic_session_control(SESSION_TYPE.EXTENDED_DIAGNOSTIC)

  _unlock(uds_client)

  p("Checking dependencies...")
  uds_client.routine_control(ROUTINE_CONTROL_TYPE.START, 0xDC03)

  p("  Firmware flashed successfully!")


def detect_patch_state(fw, offset=FW_START_ADDR):
  states = []
  for addr, stock, patched in EPAS_PATCHES:
    value = fw[addr - offset:addr - offset + len(stock)]
    states.append("stock" if value == stock else "patched" if value == patched else "unknown")
  return states[0] if len(set(states)) == 1 else "mixed"


def _atomic_write(path, data):
  os.makedirs(os.path.dirname(path), exist_ok=True)
  tmp = f"{path}.tmp.{os.getpid()}"
  with open(tmp, "wb") as f:
    f.write(data)
    f.flush()
    os.fsync(f.fileno())
  os.replace(tmp, path)
  dir_fd = os.open(os.path.dirname(path), os.O_RDONLY)
  try:
    os.fsync(dir_fd)
  finally:
    os.close(dir_fd)


def _record_setup(state=None, error=None, backup=None, required=False):
  try:
    from openpilot.common.params import Params
    params = Params()
    if backup is not None:
      params.put("NAPSetupEpasBackup", backup)
    if error is not None:
      params.put("NAPSetupLastError", error)
    if state is not None:
      params.put("NAPSetupEpasState", state)
      if required and params.get("NAPSetupEpasState") != state:
        raise OSError("setup state did not persist")
  except Exception:
    if required:
      raise
    p("WARNING: could not record setup state in Params")


def _load_verified_backup():
  """Recovery source for an ECU whose current image no longer normalizes."""
  from openpilot.common.params import Params
  path = Params().get("NAPSetupEpasBackup")
  if not path or not os.path.isfile(path):
    raise Exception("no good saved copy of the steering software was found, so nothing was changed")
  with open(path, "rb") as f:
    fw = f.read()
  if len(fw) != FW_SIZE or hashlib.md5(fw).hexdigest() != FW_MD5SUM:
    raise Exception("the saved copy of the steering software did not check out, so nothing was changed")
  return path, fw


def check_vehicle_preflight(panda, bus, label):
  """Authoritative interlock, from direct CAN after pandad has stopped.

  The UI cannot see the real brake switch (pre-AP carstate suppresses it)
  or per-message freshness, and aggregate canValid can fail for unrelated
  messages.  Require exactly the messages EPAS service depends on.
  """
  from opendbc.can import CANParser
  parser = CANParser("tesla_preap", [(name, 0) for name in EPAS_REQUIRED_MESSAGES], bus)
  messages = {parser.dbc.name_to_msg[name].address: parser.dbc.name_to_msg[name] for name in EPAS_REQUIRED_MESSAGES}
  panda.can_clear(0xFFFF)
  panda.can_recv()
  last_seen = {}
  # Wait for the car to be ready instead of judging one 2 s snapshot: on a
  # fresh vehicle the bus may still be waking up (messages appearing, drive
  # rail coming up after the brake press) when pandad stops, and a slow-
  # cycling required message can miss a single freshness window. The pass
  # criteria are unchanged; this only gives them time to become true and
  # tells the driver what is still missing while waiting.
  start = time.monotonic()
  deadline = start + 15.0
  next_report = start + 2.0
  errors = ["waiting for the car"]
  while True:
    frames = [(a, d, src) for a, d, src in panda.can_recv() if src != bus or a not in messages or len(d) == messages[a].size]
    now = time.monotonic()
    if frames:
      for addr in parser.update([(int(now * 1e9), frames)]):
        if addr in messages:
          last_seen[messages[addr].name] = now
    if now - start >= 2.0:
      fresh = {name for name, seen in last_seen.items() if now - seen < 1.0}
      vl = parser.vl
      voltage = panda.health().get("voltage")
      errors = epas_preflight_errors(
        fresh, int(vl["DI_torque2"]["DI_gear"]), vl["ESP_B"]["ESP_vehicleSpeed"],
        int(vl["BrakeMessage"]["driverBrakeStatus"]), vl["GTW_status"]["GTW_driveRailReq"] == 1, voltage)
      if not errors or now >= deadline:
        break
      if now >= next_report:
        p(f"  {label}: waiting - " + "; ".join(errors))
        next_report = now + 5.0
    time.sleep(0.02)
  p(f"  {label}: fresh={sorted(fresh)} gear={vl['DI_torque2']['DI_gear']} " +
    f"speed_kph={vl['ESP_B']['ESP_vehicleSpeed']} brake={vl['BrakeMessage']['driverBrakeStatus']} " +
    f"drive_rail={vl['GTW_status']['GTW_driveRailReq']} voltage_mv={voltage} " +
    f"epas_fault={vl['EPAS_sysStatus']['EPAS_steeringFault']}")
  if errors:
    raise Exception("stopped before changing anything: " + "; ".join(errors))


def connect_panda():
  """Connect to Panda with retries."""
  from panda import Panda

  for attempt in range(PANDA_CONNECT_RETRIES):
    try:
      panda = Panda()
      return panda
    except Exception as e:
      if attempt < PANDA_CONNECT_RETRIES - 1:
        p(f"  Panda not ready ({e}), retrying in {PANDA_CONNECT_DELAY}s...")
        time.sleep(PANDA_CONNECT_DELAY)
      else:
        raise


def parse_args(cli_args=None):
  parser = argparse.ArgumentParser(
    description="Patch/restore Tesla Pre-AP EPAS firmware via Panda UDS",
  )
  parser.add_argument("--extract-only", action="store_true",
                      help="Extract firmware only; do not flash")
  parser.add_argument("--restore", action="store_true",
                      help="Flash stock firmware image (no patch modifications)")
  parser.add_argument("--debug", action="store_true",
                      help="Enable UDS debug logging")
  parser.add_argument("--accept-risk", action="store_true",
                      help="Acknowledge EPAS flashing risk and allow write operations")
  parser.add_argument("--bootloader", type=str, default=DEFAULT_BOOTLOADER_FILE,
                      help="Bootloader filename/path (relative paths are resolved under scripts/nap/firmware)")
  parser.add_argument("--can-addr", type=lambda x: int(x, 0), default=DEFAULT_CAN_ADDR,
                      help="UDS transmit CAN address (default: 0x730)")
  parser.add_argument("--can-bus", type=int, default=DEFAULT_CAN_BUS,
                      help="CAN bus number (default: 0)")
  return parser.parse_args(cli_args)


def main(cli_args=None):
  from opendbc.car.structs import car
  from opendbc.car.uds import UdsClient
  SafetyModel = car.CarParams.SafetyModel
  args = parse_args(cli_args)

  p("=" * 60)
  p("STEERING SOFTWARE (EPAS = your electric power steering)")
  p("=" * 60)
  p("")
  p("This tool will:")
  p("  1. Read the steering software in your car right now")
  p("  2. Save a copy of the original and check the copy is good")
  if args.extract_only:
    p("  3. Stop there - nothing in your car is changed")
  elif args.restore:
    p("  3. Put the original steering software back")
  else:
    p("  3. Change the software so openpilot can turn the wheel")
    p("  4. Read it back to prove the change landed correctly")
  p("")
  p("Do not turn the car off or unplug anything until it finishes.")
  p("A copy of the original software is saved first, so this can be undone.")
  p("=" * 60)

  if not _ensure_risk_ack(args):
    return 1

  # Resolve paths relative to script location
  script_dir = os.path.dirname(os.path.realpath(__file__))
  firmware_dir = os.path.join(script_dir, "firmware")
  bootloader_path = args.bootloader
  if not os.path.isabs(bootloader_path):
    bootloader_path = os.path.join(firmware_dir, bootloader_path)

  bootloader = None
  if not args.extract_only:
    try:
      bootloader = load_bootloader(bootloader_path)
    except Exception as e:
      p(f"\nERROR: {e}")
      return 1

  panda = None
  write_started = False
  try:
    # Allow time for manager to see NAPScriptRunning and stop pandad
    p("\nGetting ready to talk to the car...")
    time.sleep(2)

    p("Connecting to the car...")
    panda = connect_panda()
    p("  Connected")

    panda.set_safety_mode(SafetyModel.elm327)
    p("  Safety mode: ELM327 (UDS)")

    # Flush stale CAN messages left by pandad / other processes
    p("  Flushing CAN buffers...")
    panda.can_clear(0xFFFF)
    time.sleep(0.1)
    panda.can_recv()

    check_vehicle_preflight(panda, args.can_bus, "preflight")
    uds_client = UdsClient(panda, args.can_addr, bus=args.can_bus, timeout=1)
    p(f"  UDS client: addr=0x{args.can_addr:03X}, bus={args.can_bus}")

    # Step 1: Extract firmware
    p("\n" + "=" * 40)
    p("STEP 1: Extract Firmware")
    p("=" * 40)

    # Always read the connected ECU.  The repository ships a valid stock
    # image, so the old cached-file path could flash/restore without ever
    # identifying the car in front of it.
    raw_fw = extract_firmware(uds_client, FW_START_ADDR, FW_END_ADDR)
    patch_state = detect_patch_state(raw_fw)
    backup_dir = os.environ.get("NAP_EPAS_BACKUP_DIR") or ("/data/nap/epas_backups" if os.path.isdir("/data") else os.path.join(firmware_dir, "backups"))
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S%f")
    raw_fn = os.path.join(backup_dir, f"epas-{stamp}-raw-{patch_state}.bin")
    _atomic_write(raw_fn, raw_fw)
    p(f"  Connected EPAS patch state: {patch_state}")
    p(f"  Raw image: {raw_fn} sha256={hashlib.sha256(raw_fw).hexdigest()}")
    # Exact-image check: checksum normalization must not mask a bad CRC.
    fw_slice = None
    if patch_state in ("stock", "patched") and len(raw_fw) == FW_SIZE:
      try:
        stock = update_checksums(patch_firmware(raw_fw, FW_START_ADDR, restore=True), FW_START_ADDR, restore=True)
        patched = update_checksums(patch_firmware(stock, FW_START_ADDR), FW_START_ADDR) if hashlib.md5(stock).hexdigest() == FW_MD5SUM else None
      except Exception:
        stock = patched = None
      if patched is not None and raw_fw in (stock, patched):
        fw_slice = stock
    if fw_slice is None:
      if not args.restore:
        raise Exception(f"this steering software is not one setup knows, so nothing was changed (details: {patch_state})")
      # Recovery: a partial/mixed ECU that still answers UDS and passes
      # preflight can be restored only from its hash-verified backup.
      backup_fn, fw_slice = _load_verified_backup()
      patch_state = "recovery"
      p(f"  Current image unsupported; restoring verified backup {backup_fn}")
    else:
      backup_fn = os.path.join(backup_dir, f"epas-{stamp}-stock-verified.bin")
      _atomic_write(backup_fn, fw_slice)
      _atomic_write(backup_fn + ".sha256", f"{hashlib.sha256(fw_slice).hexdigest()}  {os.path.basename(backup_fn)}\n".encode())
      _record_setup(state="flashed" if patch_state == "patched" else "backup_verified", error="", backup=backup_fn, required=True)
      p(f"  Verified backup: {backup_fn}")

    if args.extract_only:
      p("\nCOPY SAVED. Nothing in your car was changed.")
      return 0
    if not args.restore and patch_state == "patched":
      p("\nYour steering software already lets openpilot steer. Nothing was changed.")
      return 0
    if args.restore and patch_state == "stock":
      p("\nYour steering software is already the original. Nothing was changed.")
      return 0

    if not args.restore:
      fw_slice = update_checksums(patch_firmware(fw_slice, FW_START_ADDR), FW_START_ADDR)

    # Extraction takes time and the driver may have released the brake or
    # shifted.  Last gate before programming session; bootloader then runs.
    check_vehicle_preflight(panda, args.can_bus, "final preflight")
    _record_setup(state="write_in_progress", error="the steering software update started but was not proven finished.", backup=backup_fn, required=True)
    write_started = True
    flash_bootloader(uds_client, bootloader, BOOTLOADER_ADDR)
    flash_firmware(uds_client, fw_slice, FW_START_ADDR, FW_END_ADDR)

    p("\nReading firmware back for verification...")
    readback = extract_firmware(uds_client, FW_START_ADDR, FW_END_ADDR)
    if readback != fw_slice:
      readback_fn = os.path.join(backup_dir, f"epas-{stamp}-readback-mismatch.bin")
      _atomic_write(readback_fn, readback)
      diff = sum(a != b for a, b in zip(readback, fw_slice, strict=False)) + abs(len(readback) - len(fw_slice))
      raise Exception(f"the steering software did not check out after the update (details: {diff} bytes differ; saved {readback_fn})")
    _record_setup(state="backup_verified" if args.restore else "flashed", error="", backup=backup_fn)
    p("\nDONE, AND CHECKED. The steering software in the car matches what was sent.")
    p("Turn the car off and back on, then check the steering while parked before driving.")
    return 0

  except KeyboardInterrupt:
    _record_setup(state="recovery_required" if write_started else None,
                  error="the steering step was interrupted" + (" during the update." if write_started else " before anything was changed."))
    p("\nInterrupted!")
    return 1
  except Exception as e:
    _record_setup(state="recovery_required" if write_started else None, error=f"{type(e).__name__}: {e}")
    p(f"\nERROR: {e}")
    import traceback
    traceback.print_exc()
    return 1
  finally:
    if panda is not None:
      try:
        panda.set_safety_mode(SafetyModel.silent)
      except Exception:
        pass
      finally:
        try:
          panda.close()
          p("\nConnection to the car closed.")
        except Exception:
          pass


if __name__ == "__main__":
  sys.exit(main())
