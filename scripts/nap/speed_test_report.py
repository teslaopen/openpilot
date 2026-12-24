#!/usr/bin/env python3
"""Read the open road speed tests from the drive logs and work out how the car answers cruise steps.

Run it parked, from the speed test page or by hand:
  cd /data/openpilot && python scripts/nap/speed_test_report.py

It only reads logs. With --save it stores the result for the page. It never
changes how the car drives: the page asks before any value is used.
"""
import argparse
import glob
import os
import re
import sys
import time
from collections import deque

import numpy as np
import zstandard

from openpilot.cereal import log
from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap import speed_test_fit as fit

STALK = 0x45
DI_TORQUE1 = 0x108
LEAD_IN = 3.0  # s of motor torque before a test starts, for how even it is on its own
MAX_SEGMENTS = 180   # three hours
MAX_RUNS = 21


def read(path):
  data = open(path, "rb").read()
  if data[:4] == b"\x28\xb5\x2f\xfd":
    data = zstandard.ZstdDecompressor().decompressobj().decompress(data)
  try:
    yield from log.Event.read_multiple_bytes(data)
  except Exception:
    pass  # the last message of a log can be cut off


def segments(root):
  """Newest three hours, oldest first, as (route, number, folder)."""
  found = []
  for folder in glob.glob(os.path.join(root, "*--*")):
    m = re.fullmatch(r"(.+)--(\d+)", os.path.basename(folder))
    if m and one(folder, "rlog"):
      found.append((os.path.getmtime(one(folder, "rlog")), m[1], int(m[2]), folder))
  newest = sorted(found)[-MAX_SEGMENTS:]
  return [x[1:] for x in sorted(newest, key=lambda x: (min(y[0] for y in newest if y[1] == x[1]), x[2]))]


def one(folder, kind):
  files = sorted(glob.glob(os.path.join(folder, kind + "*")))
  return files[0] if files else None


def has_test(folder):
  path = one(folder, "qlog")
  if path is None:
    return True
  return any(m.which() == "carState" and str(m.carState.preapSpeedTest.state) == st.RUNNING for m in read(path))


def cluster_units(speeds_ms):
  """Set speeds are whole numbers on the cluster: whole mph or whole km/h?"""
  def off(factor):
    x = np.asarray(speeds_ms) * factor
    return float(np.mean(np.abs(x - np.round(x))))
  return 1.0 if off(2.236936) <= off(3.6) else st.MPH["KPH"]


def motor_torque(dat):
  """DI_torqueMotor in Nm, None when the car sends no value (tesla_preap.dbc)."""
  if len(dat) < 8:
    return None
  raw = dat[2] | (dat[3] & 0x1F) << 8
  raw -= 0x2000 if raw & 0x1000 else 0
  return None if raw == -0x1000 else raw * 0.25


class Collector:
  def __init__(self):
    self.runs, self.rows, self.taps, self.test, self.when = [], [], [], 0, ""
    self.torque, self.noisy = deque(), "none"

  def close(self, reason):
    if len(self.rows) > 200:
      rows = np.array(self.rows)
      unit = cluster_units(rows[:, 2])
      t0 = rows[0, 0]
      # everything in mph
      self.runs.append(fit.Run(self.test, rows[:, 0] - t0, rows[:, 1] * 2.236936, np.round(rows[:, 2] * 2.236936 * unit) / unit,
                               [(t - t0, b) for t, b in self.taps], reason, unit, self.when, *self._torque(t0), self.noisy))
    self.rows, self.taps = [], []

  def _torque(self, t0):
    x = np.array([(t, nm) for t, nm in self.torque if t >= t0 - LEAD_IN]).reshape(-1, 2)
    return (x[:, 0] - t0, x[:, 1]) if len(x) else (None, None)

  def add(self, m):
    which = m.which()
    if which == "carState":
      cs = m.carState
      test = cs.preapSpeedTest
      if str(test.state) == st.RUNNING:
        self.test, self.noisy = test.test, str(test.noisy)
        self.rows.append((m.logMonoTime * 1e-9, cs.vEgoRaw, cs.cruiseState.speed))
      elif self.rows:
        self.close(str(test.reason))
    elif which == "can":  # the comma logs all of it, so tests driven on an older version have it too
      now = m.logMonoTime * 1e-9
      for c in m.can:
        if c.address == DI_TORQUE1 and c.src == 0 and (nm := motor_torque(c.dat)) is not None:
          self.torque.append((now, nm))
      while self.torque and not self.rows and self.torque[0][0] < now - LEAD_IN - 1:
        self.torque.popleft()
    elif which == "sendcan" and self.rows:
      for c in m.sendcan:
        if c.address == STALK and c.dat and (c.dat[0] & 0x3F) in fit.STEP_BUTTONS:
          self.taps.append((m.logMonoTime * 1e-9, c.dat[0] & 0x3F))


def collect(root, say=print):
  collector, last = Collector(), None
  segs = segments(root)
  say(f"Looking through {len(segs)} minutes of driving")
  for route, number, folder in segs:
    if not has_test(folder):
      continue
    if last is not None and last != (route, number - 1):
      collector.close("logEnds")
    last = (route, number)
    collector.when = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(one(folder, "rlog"))))
    for m in sorted(read(one(folder, "rlog")), key=lambda m: m.logMonoTime):
      collector.add(m)
  collector.close("logEnds")
  return collector.runs


TORQUE_KEYS = ("torque_jump", "torque_rate", "torque_uneven", "torque_idle", "torque_high", "torque_low")


def analyse(runs):
  """The dict the page shows."""
  finished = [r for r in runs if r.reason == "none"][-MAX_RUNS:]
  result = fit.fit(finished)
  clean = [r for r in finished if r.noisy == "none"]
  if not result.ok and 0 < len(clean) < len(finished) and (alone := fit.fit(clean)).ok:
    result = alone  # the noisy runs only blurred it
  out = {"version": 1, "when": finished[-1].when if finished else (runs[-1].when if runs else ""),
         "ok": result.ok, "why": result.why, "runs": len(finished), "noisy": len(finished) - len(clean), "ended": len([r for r in runs if r.reason != "none"]),
         "values": {}, "spread": {}, "error_mph": None, "timing": {}, "pid": {}, "tests": [],
         "accel_per_nm": result.accel_per_nm and round(result.accel_per_nm, 5), "used_torque": result.used_torque}
  if result.values:
    out["error_mph"] = round(result.error_mph, 3)
    out["values"] = {k: round(v, 2) for k, v in result.values.items()}
    out["spread"] = {k: round(min(v, 9.0), 2) for k, v in result.spread.items()}
  if result.ok:
    out["timing"] = fit.step_timing(result.values)
  for run in finished:
    r = fit.response(run)
    row = {"test": run.test, "when": run.when, "noisy": run.noisy}
    for key in ("readback_s", "delay_s", "rise_s", "overshoot_mph", "peak_accel", "peak_jerk", "ripple", "speed_high", "speed_low", *TORQUE_KEYS):
      value = getattr(r, key)
      row[key] = None if value is None else round(value, 2)
    out["tests"].append(row)
    if run.test == 7 and (b := fit.bang_bang(run)):
      out["pid"] = {k: round(v, 2) for k, v in b.items()}
  return out


def text(out):
  lines = []
  if not out["tests"]:
    return "No finished speed test in the last three hours of driving."
  lines.append(f"Speed tests up to {out['when']}: {out['runs']} finished, {out['ended']} ended early")
  lines.append("test  shown  starts  10-90%  over   accel  jerk  uneven   (s, s, s, mph, m/s2, m/s3, m/s2)")
  for r in out["tests"]:
    cells = [r[k] for k in ("readback_s", "delay_s", "rise_s", "overshoot_mph", "peak_accel", "peak_jerk", "ripple")]
    lines.append(f"{r['test']}  {st.BY_ID[r['test']].name:<20}" + "".join("     - " if c is None else f"{c:7.2f}" for c in cells))
  if any(r["torque_jump"] is not None for r in out["tests"]):
    lines.append("\nMotor torque, less is smoother: biggest jump within 0.1 s, fastest change, how uneven a slowdown was, jump while steady")
    lines.append("test   mph from    to      jump Nm  Nm/s  uneven Nm  steady Nm  most Nm  least Nm")
    for r in out["tests"]:
      cells = [r[k] for k in ("speed_high", "speed_low", "torque_jump", "torque_rate", "torque_uneven", "torque_idle", "torque_high", "torque_low")]
      lines.append(f"{r['test']}  {st.BY_ID[r['test']].name:<20}" + "".join("      - " if c is None else f"{c:8.1f}" for c in cells))
  else:
    lines.append("\nNo motor torque in these logs.")
  lines += [f"Test {r['test']} is noisy: {st.REASON_TEXT[r['noisy']].lower()}" for r in out["tests"] if r["noisy"] != "none"]
  if out["values"]:
    if out["accel_per_nm"]:
      lines.append(f"\n10 Nm more speeds the car up by {10 * out['accel_per_nm']:.2f} m/s2."
                   + (" The values below use torque and speed." if out["used_torque"] else " Speed alone gave the surer values below."))
    elif any(r["torque_jump"] is not None for r in out["tests"]):
      lines.append("\nTorque did not go with the speed in these tests, so the values below use speed alone.")
    lines.append(f"\nHow cruise answers (model is {out['error_mph']} mph off on average):")
    lines += [f"  {k:<10}{v:6.2f}  +-{out['spread'][k]:.2f}" for k, v in out["values"].items()]
    for k in ("max_up", "max_down"):
      if k not in out["values"]:
        lines.append(f"  {k:<10} not reached in these tests")
  if out["timing"]:
    t = out["timing"]
    lines.append("\nTiming that follows from it:")
    if "tap_gap_s" in t:
      lines.append(f"  1 mph taps feel like one change up to {t['tap_gap_s']} s apart")
    if "five_near_mph" in t:
      lines.append(f"  5 mph steps: send the next one when the car is {t['five_near_mph']:.1f} mph above the set speed,"
                   + f" about every {t['five_every_s']} s, slowing {-t['five_accel']} m/s2, uneven by {t['five_ripple']:.2f}")
  if out["pid"]:
    p = out["pid"]
    lines.append(f"\nBang-bang: swings {p['swing_mph']} mph every {p['period_s']} s. Textbook PI for that: P {p['kp']}, I time {p['ti_s']} s")
  lines.append("\nGood enough to use." if out["ok"] else f"\nNot good enough to use: {out['why']}.")
  return "\n".join(lines)


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument("--save", action="store_true", help="store the result for the speed test page")
  parser.add_argument("--logs", default=None)
  args = parser.parse_args()
  if args.logs is None:
    from openpilot.common.hardware.hw import Paths
    args.logs = Paths.log_root()
  out = analyse(collect(args.logs))
  print(text(out))
  if args.save:
    from openpilot.common.params import Params
    Params().put("NAPSpeedTestResult", out, block=True)
  return 0 if out["tests"] else 1


if __name__ == "__main__":
  sys.exit(main())
