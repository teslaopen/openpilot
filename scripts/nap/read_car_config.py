#!/usr/bin/env python3
"""
Tesla Pre-AP car-configuration reader (READ ONLY).

What this is
  The gateway (GTW) broadcasts the car's hardware configuration on the CAN bus
  in one message, GTW_carConfig (0x398). It is the same kind of information
  Tesla's service tool (Toolbox) shows on its read side: drive (RWD/AWD),
  suspension, autopilot/DAS hardware, radar, EPAS type, chassis, brakes, country
  and so on. This tool listens for that message and prints every field.

What this is NOT
  This tool only listens. It sends nothing to the car, opens no diagnostic
  session, and unlocks nothing. It CANNOT change any setting, and in particular
  it CANNOT turn navigation on. Enabling a feature such as navigation is a
  Toolbox "ODIN" action: it runs online, authenticated to Tesla, against a
  connected car, and it writes to the infotainment/gateway config store. The
  comma cannot reproduce that. GTW_carConfig also carries no navigation field,
  so nav state is not even visible here (nav lives in the MCU/infotainment
  domain, on a bus the comma is not wired to).

  So: this reader answers "what does my car's gateway report about itself",
  which is the honest first step. It does not and will not write config.

Run on-device (parked is not required; it only listens):
  # While openpilot is running (preferred; reads the live bus via cereal):
  python3 scripts/nap/read_car_config.py

  # Direct panda read (does NOT change safety mode, sends nothing):
  python3 scripts/nap/read_car_config.py --panda

Field meanings are from the opendbc community DBC (tesla_preap.dbc) naming.
The raw value of every field is always printed; a plain-language meaning is
added only for the few fields whose values are well established, and even then
it is marked as a community interpretation that has not been checked against a
car.
"""

import argparse
import sys
import time

# GTW_carConfig, 8 bytes. address 0x398 (920). Source: opendbc tesla_preap.dbc.
CAR_CONFIG_ADDR = 0x398
CAR_CONFIG_LEN = 8

# (signal name, start bit, length) — DBC @0+ Motorola (big-endian), unsigned.
# Validated field-for-field against cantools decoding of tesla_preap.dbc over
# 5000 random payloads (see tests/test_read_car_config.py golden vectors).
FIELDS = [
  ("GTW_performanceConfig", 2, 3),
  ("GTW_fourWheelDrive", 4, 2),
  ("GTW_unknown1", 5, 1),
  ("GTW_dasHw", 7, 2),
  ("GTW_parkAssistInstalled", 9, 2),
  ("GTW_forwardRadarHw", 11, 2),
  ("GTW_airSuspensionInstalled", 14, 3),
  ("GTW_unknown2", 15, 1),
  ("GTW_country", 23, 16),
  ("GTW_parkSensorGeometryType", 33, 2),
  ("GTW_rhd", 34, 1),
  ("GTW_bodyControlsType", 35, 1),
  ("GTW_radarPosition", 39, 4),
  ("GTW_rearCornerRadarHw", 41, 2),
  ("GTW_frontCornerRadarHw", 43, 2),
  ("GTW_epasType", 45, 2),
  ("GTW_chassisType", 47, 2),
  ("GTW_wheelType", 52, 5),
  ("GTW_rearSeatControllerMask", 55, 3),
  ("GTW_euVehicle", 56, 1),
  ("GTW_foldingMirrorsInstalled", 57, 1),
  ("GTW_brakeHwType", 59, 2),
  ("GTW_autopilot", 61, 2),
  ("GTW_unknown3", 63, 2),
]

# Plain-language meanings. Only the values below are annotated; anything else
# prints as its raw number. These come from the openpilot/opendbc Tesla
# community and have NOT been checked against a car, so they are shown with a
# question mark and the word "community".
MEANINGS = {
  "GTW_autopilot": {0: "none", 1: "AP1 (Mobileye)", 2: "AP2 (NVIDIA)"},
  "GTW_dasHw": {0: "none", 1: "AP1", 2: "AP2"},
  "GTW_fourWheelDrive": {0: "RWD", 1: "AWD"},
  "GTW_rhd": {0: "left-hand drive", 1: "right-hand drive"},
  "GTW_euVehicle": {0: "no (non-EU)", 1: "yes (EU)"},
  "GTW_foldingMirrorsInstalled": {0: "no", 1: "yes"},
  "GTW_forwardRadarHw": {0: "none", 1: "installed"},
  "GTW_parkAssistInstalled": {0: "none", 1: "installed"},
}


def p(msg=""):
  print(msg, flush=True)


def extract_motorola(data: bytes, start_bit: int, length: int) -> int:
  """Extract an unsigned DBC @0+ (Motorola / big-endian) signal.

  start_bit is the DBC sawtooth MSB position; bits run most-significant first.
  """
  val = 0
  bit = start_bit
  for _ in range(length):
    byte_i = bit // 8
    bit_i = bit % 8
    b = data[byte_i] if byte_i < len(data) else 0
    val = (val << 1) | ((b >> bit_i) & 1)
    bit = (byte_i + 1) * 8 + 7 if bit_i == 0 else bit - 1
  return val


def decode_car_config(data: bytes) -> dict:
  """Decode all GTW_carConfig fields to raw integers."""
  return {name: extract_motorola(data, start, length) for name, start, length in FIELDS}


def _meaning(name: str, value: int) -> str:
  table = MEANINGS.get(name)
  if table and value in table:
    return f"  = {table[value]}? (community)"
  if name == "GTW_country" and value:
    # 16-bit; often two ASCII characters of a country/market code. Guess only.
    hi, lo = (value >> 8) & 0xFF, value & 0xFF
    if 0x20 <= hi < 0x7F and 0x20 <= lo < 0x7F:
      return f"  = \"{chr(hi)}{chr(lo)}\"? (community, maybe a market code)"
  return ""


def format_report(decoded: dict, bus: int | None) -> str:
  lines = []
  lines.append("=" * 60)
  lines.append("CAR CONFIGURATION (GTW_carConfig 0x398) - READ ONLY")
  lines.append("=" * 60)
  if bus is not None:
    lines.append(f"Heard on CAN bus {bus}.")
  lines.append("")
  for name, _start, _length in FIELDS:
    if name.startswith("GTW_unknown"):
      continue
    value = decoded[name]
    short = name[4:] if name.startswith("GTW_") else name
    lines.append(f"  {short:24s} {value:<6d}{_meaning(name, value)}")
  lines.append("")
  lines.append("This is the gateway's own broadcast of the car's hardware")
  lines.append("configuration. It is read only. This tool sends nothing and")
  lines.append("cannot change any of these, and cannot turn navigation on:")
  lines.append("enabling a feature is a Tesla Toolbox online (ODIN) action.")
  return "\n".join(lines)


def _bus_of(msg) -> int:
  return getattr(msg, "src", 0)


def read_via_cereal(timeout_s: float):
  """Listen for GTW_carConfig over cereal while openpilot runs. Returns
  (bus, data) or None. Listen-only: never publishes."""
  try:
    from openpilot.cereal import messaging
  except ImportError:
    p("cereal not available. Run on-device with the openpilot environment,")
    p("or use --panda.")
    return None
  sm = messaging.SubMaster(["can"])
  deadline = time.monotonic() + timeout_s
  best = None  # prefer bus 0, but accept any bus and report which
  while time.monotonic() < deadline:
    sm.update(100)
    if sm.updated["can"]:
      for msg in sm["can"]:
        if msg.address == CAR_CONFIG_ADDR and len(msg.dat) >= CAR_CONFIG_LEN:
          bus = _bus_of(msg)
          data = bytes(msg.dat)
          if bus == 0:
            return bus, data
          if best is None:
            best = (bus, data)
    if best is not None and time.monotonic() > deadline - timeout_s / 2:
      # saw it on a non-zero bus; keep listening briefly for bus 0 then accept
      pass
  return best


def read_via_panda(timeout_s: float):
  """Direct panda read. Does NOT change safety mode and sends nothing.
  Returns (bus, data) or None."""
  try:
    from panda import Panda
  except ImportError:
    p("panda library not available.")
    return None
  try:
    panda = Panda()
  except Exception as e:
    p(f"Could not connect to panda: {e}")
    return None
  try:
    panda.can_clear(0xFFFF)
    deadline = time.monotonic() + timeout_s
    best = None
    while time.monotonic() < deadline:
      for msg in panda.can_recv():
        if len(msg) == 4:
          addr, _, dat, src = msg
        elif len(msg) == 3:
          addr, dat, src = msg
        else:
          continue
        if addr == CAR_CONFIG_ADDR and len(dat) >= CAR_CONFIG_LEN:
          data = bytes(dat)
          if src == 0:
            return src, data
          if best is None:
            best = (src, data)
      time.sleep(0.005)
    return best
  finally:
    try:
      panda.close()
    except Exception:
      pass


def main(argv=None) -> int:
  parser = argparse.ArgumentParser(description="Read Tesla pre-AP car configuration (read only).")
  parser.add_argument("--panda", action="store_true",
                      help="read the bus directly through panda (does not change safety mode, sends nothing)")
  parser.add_argument("--timeout", type=float, default=5.0, help="seconds to listen (default 5)")
  args = parser.parse_args(argv)

  p("Reading car configuration. This only listens; it sends nothing and")
  p("cannot change any setting (including navigation).")
  p("")

  found = read_via_panda(args.timeout) if args.panda else read_via_cereal(args.timeout)

  if found is None:
    p("GTW_carConfig (0x398) was NOT heard on the bus.")
    p("Nothing was sent. The comma may not be wired to a bus that carries it,")
    p("or the car was not awake. No configuration could be read.")
    return 2

  bus, data = found
  p(f"Raw GTW_carConfig: {data.hex()}")
  p("")
  p(format_report(decode_car_config(data), bus))
  return 0


if __name__ == "__main__":
  sys.exit(main())
