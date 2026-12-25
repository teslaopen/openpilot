#!/usr/bin/env python3
"""Would "Warn when the car isn't steering" (NAPSteerCheck) have warned on the drives this comma has recorded?

On the comma, with the car off:  /usr/local/venv/bin/python3 /data/openpilot/tools/scripts/ap1_steer_log.py
It only reads. It prints times and numbers, no places. Every line under "WOULD HAVE WARNED" is either a false
alarm, or the car really did not steer. The small logs (10 times a second) are read first, and the full log of
a minute (100 times a second) only where the wheel was off by more than half of what is allowed.

The last line is about the screen: how much light the road camera needed, in percent of its longest exposure. The calm
colors and "Screen at night" take 4 % and more for night, 1.2 % and less for day.
"""
import argparse
import glob
import itertools
import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "opendbc_repo"), os.path.join(ROOT, "msgq_repo")]  # a terminal on the comma has none of them

import zstandard as zstd

from openpilot.cereal import log
from openpilot.selfdrive.selfdrived.steer_check import SteerCheck, allowed_error

LOGS = "/data/media/0/realdata"
EPAS = 0x370
# EPAS_eacErrorCode, as the driver would say it. The rest has no meaning to a driver.
REASONS = {1: "too slow", 2: "too fast", 3: "hands on the wheel", 4: "temporary fault", 5: "angle refused", 6: "angle refused", 7: "angle refused",
           8: "angle refused", 9: "angle refused", 10: "motor force", 11: "force at the wheel", 12: "low steering assist", 13: "sensors differ",
           14: "parking brake"}
CLOSE = 0.5   # share of the allowed error


@dataclass
class Minute:
  steering_s: float = 0.0
  worst: float = 0.0        # share of the allowed error, hands off the wheel
  warnings: list[str] = field(default_factory=list)
  exposures: list[float] = field(default_factory=list)  # %


def read(path: str) -> Iterator:
  with open(path, "rb") as f:
    data = f.read()
  if data[:4] == b"\x28\xb5\x2f\xfd":
    data = zstd.ZstdDecompressor().decompressobj().decompress(data)
  try:
    yield from log.Event.read_multiple_bytes(data)
  except Exception:  # the last message of a log can be cut off
    return


def check(messages: Iterator, dt: float) -> Minute:
  minute, steer_check = Minute(), SteerCheck(dt)
  active = enabled = warned = False
  sent, reason, start = 0.0, 0, None
  for m in messages:
    which = m.which()
    start = start or m.logMonoTime
    if which == "carControl":
      active = m.carControl.latActive
    elif which == "selfdriveState":
      enabled = m.selfdriveState.enabled
    elif which == "carOutput":
      sent = m.carOutput.actuatorsOutput.steeringAngleDeg
    elif which == "wideRoadCameraState":
      minute.exposures.append(m.wideRoadCameraState.exposureValPercent)
    elif which == "can":
      for c in m.can:
        if c.address == EPAS and c.src == 0 and len(c.dat) >= 7:
          reason = c.dat[2] >> 4
    elif which == "carState":
      cs = m.carState
      on = steer_check.update(enabled and active, sent, cs.steeringAngleDeg, cs.steeringPressed, cs.vEgo)
      minute.steering_s += dt if enabled and active else 0.0
      if len(steer_check.sent) == steer_check.sent.maxlen and steer_check.free_s >= 1.0 and cs.vEgo > 5.0:
        off = max(min(steer_check.sent) - cs.steeringAngleDeg, cs.steeringAngleDeg - max(steer_check.sent), 0.0)
        minute.worst = max(minute.worst, off / allowed_error(cs.vEgo))
      if on and not warned:
        minute.warnings.append(f"second {(m.logMonoTime - start) / 1e9:4.1f}, {cs.vEgo * 2.237:.0f} mph: sent {sent:.1f} deg, wheel at " +
                               f"{cs.steeringAngleDeg:.1f} deg" + (f", steering unit says: {REASONS.get(reason, f'code {reason}')}" if reason else ""))
      warned = on
  return minute


def newest(folder: str, name: str) -> str | None:
  files = sorted(glob.glob(os.path.join(glob.escape(folder), name + "*")))
  return files[-1] if files else None


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  parser.add_argument("folder", nargs="?", default=LOGS)
  args = parser.parse_args()
  folders = sorted(glob.glob(os.path.join(args.folder, "*--*")), key=os.path.getmtime)
  total, worst, warnings, read_minutes, exposures = 0.0, 0.0, 0, 0, []
  for folder in folders:
    small = newest(folder, "qlog")
    if small is None:
      continue
    read_minutes += 1
    minute = check(read(small), 0.1)
    total += minute.steering_s
    exposures += minute.exposures
    full = newest(folder, "rlog")
    if full is not None and (minute.warnings or minute.worst > CLOSE):
      minute = check(read(full), 0.01)
    worst = max(worst, minute.worst)
    warnings += len(minute.warnings)
    name = os.path.basename(folder)
    for line in minute.warnings:
      print(f"WOULD HAVE WARNED  {name}  {line}", flush=True)
    if not minute.warnings and minute.worst > CLOSE:
      print(f"close, {minute.worst:.0%} of what is allowed  {name}", flush=True)
  print(f"\n{read_minutes} recorded minutes, {total / 60:.0f} of them steering. Warnings: {warnings}. " +
        f"Furthest the wheel was off: {worst:.0%} of what is allowed.")
  if exposures:
    bands = list(itertools.pairwise((0.0, 0.3, 1.2, 4.0, 10.0, 30.0, 101.0)))
    shares = [sum(a <= x < b for x in exposures) / len(exposures) for a, b in bands]
    print("Camera exposure: " + ", ".join(f"{a:g} to {min(b, 100):g} %: {share:.0%} of the time" for (a, b), share in zip(bands, shares, strict=True)))


if __name__ == "__main__":
  main()
