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

import numpy as np
import zstandard

from openpilot.cereal import log
from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap import speed_test_fit as fit

STALK = 0x45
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


class Collector:
  def __init__(self):
    self.runs, self.rows, self.taps, self.test, self.when = [], [], [], 0, ""

  def close(self, reason):
    if len(self.rows) > 200:
      rows = np.array(self.rows)
      unit = cluster_units(rows[:, 2])
      t0 = rows[0, 0]
      # everything in mph
      self.runs.append(fit.Run(self.test, rows[:, 0] - t0, rows[:, 1] * 2.236936, np.round(rows[:, 2] * 2.236936 * unit) / unit,
                               [(t - t0, b) for t, b in self.taps], reason, unit, self.when))
    self.rows, self.taps = [], []

  def add(self, m):
    which = m.which()
    if which == "carState":
      cs = m.carState
      test = cs.preapSpeedTest
      if str(test.state) == st.RUNNING:
        self.test = test.test
        self.rows.append((m.logMonoTime * 1e-9, cs.vEgoRaw, cs.cruiseState.speed))
      elif self.rows:
        self.close(str(test.reason))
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


def analyse(runs):
  """The dict the page shows."""
  finished = [r for r in runs if r.reason == "none"][-MAX_RUNS:]
  result = fit.fit(finished)
  out = {"version": 1, "when": finished[-1].when if finished else (runs[-1].when if runs else ""),
         "ok": result.ok, "why": result.why, "runs": len(finished), "ended": len([r for r in runs if r.reason != "none"]),
         "values": {}, "spread": {}, "error_mph": None, "timing": {}, "pid": {}, "tests": []}
  if result.values:
    out["error_mph"] = round(result.error_mph, 3)
    out["values"] = {k: round(v, 2) for k, v in result.values.items()}
    out["spread"] = {k: round(min(v, 9.0), 2) for k, v in result.spread.items()}
  if result.ok:
    out["timing"] = fit.step_timing(result.values)
  for run in finished:
    r = fit.response(run)
    row = {"test": run.test, "when": run.when}
    for key in ("readback_s", "delay_s", "rise_s", "overshoot_mph", "peak_accel", "peak_jerk", "ripple"):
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
  if out["values"]:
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
