#!/usr/bin/env python3
"""Read the open road speed tests and work out how the car answers cruise steps.

Run it parked, from the speed test page or by hand:
  cd /data/openpilot && PYTHONPATH=/data/openpilot python scripts/nap/speed_test_report.py

It takes every test that speed_test_store.py saved, and looks through drive logs
for tests from before that existed. Without --save it only reads. With --save it
keeps those tests as well, and stores the result for the page. It never changes
how the car drives: the page asks before any value is used.
"""
import argparse
import glob
import json
import os
import re
import sys
import time

import zstandard

from openpilot.cereal import log
from openpilot.selfdrive.car import speed_test_store as store
from openpilot.selfdrive.car.speed_test_store import Collector
from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap import speed_test_fit as fit

MAX_SEGMENTS = 600   # ten hours. Each one is only looked at once with --save
PER_TEST = 4         # newest runs of each test that count for the values
LOOKED_AT = "logs_read.json"


def read(path):
  data = open(path, "rb").read()
  if data[:4] == b"\x28\xb5\x2f\xfd":
    data = zstandard.ZstdDecompressor().decompressobj().decompress(data)
  try:
    yield from log.Event.read_multiple_bytes(data)
  except Exception:
    pass  # the last message of a log can be cut off


def segments(root):
  """Newest ten hours, oldest first, as (route, number, folder)."""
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


def looked_at(folder):
  try:
    with open(os.path.join(folder, LOOKED_AT)) as f:
      return set(json.load(f))
  except (OSError, ValueError, TypeError):
    return set()


def collect(root, say=print, skip=frozenset(), looked=None):
  """Runs from the drive logs. looked: a list that gets the minutes that need no second look."""
  runs = []
  collector, last = Collector(runs.append), None
  segs = [x for x in segments(root) if os.path.basename(x[2]) not in skip]
  say(f"Looking through {len(segs)} minutes of driving")
  for route, number, folder in segs:
    rlog = one(folder, "rlog")
    if looked is not None and time.time() - os.path.getmtime(rlog) > 120:  # noqa: TID251 file times. Not the one still being written
      looked.append(os.path.basename(folder))
    if not has_test(folder):
      continue
    if last is not None and last != (route, number - 1):
      collector.close("logEnds")
    last = (route, number)
    collector.when = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(rlog)))
    for m in sorted(read(rlog), key=lambda m: m.logMonoTime):
      collector.add(m)
  collector.close("logEnds")
  return [r for r in runs if r.taps]


def gather(root, folder, keep, say=print):
  """All runs ever saved plus those only the logs have, oldest first."""
  skip, looked = looked_at(folder), []
  found = [r for r in collect(root, say, skip, looked) if not store.known(r, folder)]
  if keep:
    for run in found:
      store.save(run, folder)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, LOOKED_AT)
    with open(path + ".tmp", "w") as f:
      json.dump(sorted(skip | set(looked))[-5000:], f)
    os.replace(path + ".tmp", path)
    found = []
  runs = [r for x in store.saved(folder) if (r := store.load(x["path"])) is not None] + found
  return sorted(runs, key=lambda r: (r.when, r.mono))


def how_far(run):
  halves = run.halves
  if halves >= st.BY_ID[run.test].halves:
    return "done"
  if run.test == st.BANG_BANG:
    return f"{halves} of {st.BY_ID[run.test].halves} turns"
  return "first half" if halves else "cut short"


TORQUE_KEYS = ("torque_jump", "torque_rate", "torque_uneven", "torque_idle", "torque_high", "torque_low")


def analyse(runs):
  """The dict the page shows."""
  counted = [r for r in runs if r.usable() is not None]
  finished = sorted((r for i in st.BY_ID for r in [x for x in counted if x.test == i][-PER_TEST:]), key=lambda r: (r.when, r.mono))
  result = fit.fit(finished)
  clean = [r for r in finished if r.noisy == "none"]
  if not result.ok and 0 < len(clean) < len(finished) and (alone := fit.fit(clean)).ok:
    result = alone  # the noisy runs only blurred it
  out = {"version": 1, "when": finished[-1].when if finished else (runs[-1].when if runs else ""),
         "ok": result.ok, "why": result.why, "runs": len(finished), "noisy": len(finished) - len(clean),
         "saved": len(runs), "part": len([r for r in finished if how_far(r) != "done"]),
         "values": {}, "spread": {}, "error_mph": None, "timing": {}, "pid": {}, "tests": [],
         "accel_per_nm": result.accel_per_nm and round(result.accel_per_nm, 5), "used_torque": result.used_torque}
  if result.values:
    out["error_mph"] = round(result.error_mph, 3)
    out["values"] = {k: round(v, 2) for k, v in result.values.items()}
    out["spread"] = {k: round(min(v, 9.0), 2) for k, v in result.spread.items()}
  if result.ok:
    out["timing"] = fit.step_timing(result.values)
  for run in finished:
    far, run = how_far(run), run.usable()
    r = fit.response(run)
    row = {"test": run.test, "when": run.when, "noisy": run.noisy, "far": far, "slope": None if run.road is None else round(run.road[0] / -0.0981, 1)}
    for key in ("readback_s", "delay_s", "rise_s", "overshoot_mph", "peak_accel", "peak_jerk", "ripple", "speed_high", "speed_low", *TORQUE_KEYS):
      value = getattr(r, key)
      row[key] = None if value is None else round(value, 2)
    out["tests"].append(row)
    if run.test == st.BANG_BANG and (b := fit.bang_bang(run)):
      out["pid"] = {k: round(v, 2) for k, v in b.items()}
  return out


def text(out):
  lines = []
  if not out["tests"]:
    return "No speed test found."
  lines.append(f"Speed tests up to {out['when']}: {out['saved']} saved, {out['runs']} used, {out['part']} of those not whole")
  for r in out["tests"]:
    lines.append(f"{r['when'][5:]}  {r['test']}  {st.BY_ID[r['test']].name:<20} {r['far']}" + ("" if r["slope"] is None else f", slope {r['slope']:+.1f}%"))
  lines.append("\ntest  shown  starts  10-90%  over   accel  jerk  uneven   (s, s, s, mph, m/s2, m/s3, m/s2)")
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
  parser.add_argument("--save", action="store_true", help="keep tests found in the logs, and store the result for the speed test page")
  parser.add_argument("--logs", default=None)
  parser.add_argument("--saved", default=store.default_dir(), help="where the saved tests are")
  args = parser.parse_args()
  if args.logs is None:
    from openpilot.common.hardware.hw import Paths
    args.logs = Paths.log_root()
  out = analyse(gather(args.logs, args.saved, args.save))
  print(text(out))
  if args.save:
    from openpilot.common.params import Params
    Params().put("NAPSpeedTestResult", out, block=True)
  return 0 if out["tests"] else 1


if __name__ == "__main__":
  sys.exit(main())
