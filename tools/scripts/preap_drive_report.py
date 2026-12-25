#!/usr/bin/env python3
"""What the recorded drives say about steering: where in the lane, weaving, curves, the steering warning, stops that were not
there, and whether our stalk messages touched the wipers or lights. For a pre-AP Model S.

On the comma, with the car off:  /usr/local/venv/bin/python3 /data/openpilot/tools/scripts/preap_drive_report.py
Or on a computer with a built openpilot:  preap_drive_report.py <folder with the drives>
It only reads. It prints numbers and times, no places. The full logs (rlog) are used where they are there, they say more.
Cruise and the set speed are not in it.
"""
import argparse
import glob
import math
import os
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "opendbc_repo"), os.path.join(ROOT, "msgq_repo")]  # a terminal on the comma has none of them

import numpy as np

from tools.scripts.preap_steer_log import CLOSE, LOGS, check, newest, read

MPH = 0.44704
STALK, STALK_SENT = 0x45, 128
STALK_BITS = {"wipers": ((2, 0xF0), (6, 0x07)), "high beams": ((2, 0x0C),), "turn signal": ((2, 0x03),)}  # (byte, bits)
STRAIGHT = 1 / 1500      # 1/m
CURVE_ACCEL = 0.8        # m/s^2 sideways: a curve that counts
MIN_CURVE_S = 1.5
WEAVE_M = 0.12           # a swing to each side of more than this is felt
STOP_S = 0.5             # shorter is one frame of the model


@dataclass
class Rows:
  """What was so at each message of the driving model."""
  t: list[float] = field(default_factory=list)
  v: list[float] = field(default_factory=list)
  left: list[float] = field(default_factory=list)    # lane lines at the car, m to the right
  right: list[float] = field(default_factory=list)
  sure: list[float] = field(default_factory=list)
  asked: list[float] = field(default_factory=list)   # curvature, 1/m to the right
  got: list[float] = field(default_factory=list)
  free: list[bool] = field(default_factory=list)     # steering alone: on, no hand, no signal, no lane change


@dataclass
class Drive:
  rows: Rows = field(default_factory=Rows)
  stops: list[tuple[float, float, float, float, bool]] = field(default_factory=list)  # t, how long, speed at the start and after, car ahead
  pulls: int = 0
  touched: dict[str, int] = field(default_factory=dict)
  offset_cm: int = 0
  model: str = ""


def collect(messages: Iterable, drive: Drive) -> None:
  r = drive.rows
  v = asked = got = 0.0
  active = hand = signal = lead = main = False
  own: bytes | None = None
  sent: list[bytes] = []
  wipes, wiped = 0, -10.0  # a wipe we asked for on purpose is no fault
  stop: list | None = None
  t = 0.0
  for m in messages:
    which, t = m.which(), m.logMonoTime / 1e9
    if which == "carState":
      cs = m.carState
      v, hand, signal = cs.vEgo, cs.steeringPressed, cs.leftBlinker or cs.rightBlinker
      if cs.preapBody.ourWipes != wipes:
        wipes, wiped = cs.preapBody.ourWipes, t
      pressed = any(str(b.type) in ("setCruise", "mainCruise") and b.pressed for b in cs.buttonEvents)
      drive.pulls += pressed and not main
      main = pressed
    elif which == "carControl":
      active = m.carControl.latActive
    elif which == "controlsState":
      asked, got = m.controlsState.desiredCurvature, m.controlsState.curvature
    elif which == "radarState":
      lead = m.radarState.leadOne.present and m.radarState.leadOne.dRel < 80
    elif which == "longitudinalPlan":
      if m.longitudinalPlan.preapStopAhead:
        stop = stop or [t, v, lead]
        stop[2] = stop[2] or lead
      elif stop is not None:
        drive.stops.append((stop[0], t - stop[0], stop[1], v, stop[2]))
        stop = None
    elif which == "drivingModelData":
      lines = m.drivingModelData.laneLineMeta
      changing = m.drivingModelData.meta.laneChangeState.raw != 0
      for column, value in zip((r.t, r.v, r.left, r.right, r.sure, r.asked, r.got, r.free),
                               (t, v, lines.leftY, lines.rightY, min(lines.leftProb, lines.rightProb), asked, got,
                                active and not (hand or signal or changing)), strict=True):
        column.append(value)
    elif which == "initData":
      for e in m.initData.params.entries:
        if e.key == "DrivingLaneOffsetCm":
          drive.offset_cm = int(bytes(e.value) or 0)
    elif which == "can":
      for c in m.can:
        if c.address != STALK or len(c.dat) < 7:
          continue
        if c.src == STALK_SENT:
          sent.append(bytes(c.dat))
        elif c.src == 0:
          before, own = own, bytes(c.dat)
          if before is not None and t - wiped > 2.0:
            for ours in sent:  # it may differ from one of the two: then the driver moved the lever just then
              drive.touched["sent"] = drive.touched.get("sent", 0) + 1
              for name, places in STALK_BITS.items():
                drive.touched[name] = drive.touched.get(name, 0) + all(any((ours[i] ^ car[i]) & mask for i, mask in places) for car in (before, own))
          sent = []
  if stop is not None:
    drive.stops.append((stop[0], t - stop[0], stop[1], v, stop[2]))


def stretches(on: np.ndarray, t: np.ndarray, least: float) -> Iterator[slice]:
  """Without a hole of more than a second."""
  edges = np.flatnonzero((on[1:] != on[:-1]) | (np.diff(t) > 1.0)) + 1
  for a, b in zip([0, *edges], [*edges, len(on)], strict=True):
    if b - a > 2 and on[a] and t[b - 1] - t[a] >= least:
      yield slice(a, b)


def side(m: float) -> str:
  return f"{abs(m) * 100:.0f} cm {'right' if m > 0 else 'left'}"


def report(drive: Drive) -> list[str]:
  a = {name: np.array(values) for name, values in vars(drive.rows).items()}
  t, out = a["t"], []
  if len(t) < 20:
    return ["Too little recorded to say anything about steering."]
  width = a["right"] - a["left"]
  lane = a["free"] & (a["sure"] > 0.5) & (width > 2.6) & (width < 4.8) & (a["v"] > 25 * MPH)
  place = -(a["left"] + a["right"]) / 2  # of the car, from the middle of the lane, to the right
  straight = lane & (np.abs(a["asked"]) < STRAIGHT)

  # 1 where in the lane
  if straight.sum() * np.median(np.diff(t)) < 60:
    out.append("In the lane: less than a minute of straight road with clear lines, no answer.")
  else:
    low, middle, high = np.percentile(place[straight], (10, 50, 90))
    off = middle - drive.offset_cm / 100
    verdict = "as chosen" if abs(off) < 0.08 else f"{side(off)} of what you chose" if drive.offset_cm else f"it sits {side(off)}"
    out.append(f"In the lane, straight road: {side(middle)} of the middle, mostly between {side(low)} and {side(high)}. {verdict[0].upper()}{verdict[1:]}.")
    if abs(off) >= 0.08:
      out.append(f"  Lane position {'left' if off > 0 else 'right'} by {max(10, round(abs(off) * 10) * 10):.0f} cm would even it out.")

  # 2 weaving: swings around its own mean, over 20 s of straight road each
  swings, periods, worst = [], [], (0.0, 0.0)
  for s in stretches(straight, t, 20.0):
    for start in np.arange(t[s][0], t[s][-1] - 20.0 + 1e-6, 20.0):
      w = (t >= start) & (t < start + 20.0)
      x = place[w] - np.polyval(np.polyfit(t[w] - start, place[w], 2), t[w] - start)
      size = math.sqrt(2) * float(np.std(x))
      swings.append(size)
      worst = max(worst, (size, start))
      crossings = t[w][1:][(x[1:] > 0) != (x[:-1] > 0)]
      if size > WEAVE_M and len(crossings) > 1:
        periods.append(2 * (crossings[-1] - crossings[0]) / (len(crossings) - 1))
  if swings:
    felt = sum(x > WEAVE_M for x in swings) / len(swings)
    text = f"Weaving: swings of {np.median(swings) * 100:.0f} cm to each side as a rule, {felt:.0%} of the time more than {WEAVE_M * 100:.0f} cm"
    out.append(text + (f", about every {np.median(periods):.0f} s" if periods else "") + f". Worst {worst[0] * 100:.0f} cm at {clock(worst[1] - t[0])}.")
    lag = delay(t, a["asked"], a["got"], a["free"] & (a["v"] > 25 * MPH))
    if lag is not None:
      out.append(f"  The car turns {lag:.2f} s after it is told to." + ("" if lag < 0.35 else " That is late and can be the cause."))
  else:
    out.append("Weaving: no 20 s of straight road in one piece, no answer.")

  # 3 curves
  curves = []
  sideways = a["v"] ** 2 * a["asked"]
  for s in stretches(a["free"] & (np.abs(sideways) > CURVE_ACCEL), t, MIN_CURVE_S):
    turn = np.sign(np.median(sideways[s]))
    short = 1 - np.median(a["got"][s] / a["asked"][s])
    known = lane[s]
    inside = float(np.median(place[s][known]) - drive.offset_cm / 100) * turn if known.any() else math.nan
    curves.append((float(np.max(np.abs(sideways[s]))), short, inside, a["v"][s][0] / MPH, a["v"][s].min() / MPH, t[s][0] - t[0]))
  if curves:
    c = np.array(curves)
    inside = np.nanmedian(c[:, 2]) if not np.isnan(c[:, 2]).all() else math.nan
    out.append(f"Curves: {len(c)}, up to {c[:, 0].max():.1f} m/s2 sideways. It turns " +
               (f"{np.median(c[:, 1]):.0%} less than asked" if np.median(c[:, 1]) > 0.03 else "as much as asked") + "." +
               ("" if math.isnan(inside) else f" It {'cuts them by' if inside > 0 else 'runs wide by'} {abs(inside) * 100:.0f} cm." if abs(inside) >= 0.1
                else " It keeps the lane."))
    hard = c[np.argmax(c[:, 0])]
    out.append(f"  The tightest at {clock(hard[5])}: came in at {hard[3]:.0f} mph, slowest {hard[4]:.0f}.")
  else:
    out.append("Curves: none that counts.")
  return out


def delay(t: np.ndarray, asked: np.ndarray, got: np.ndarray, on: np.ndarray) -> float | None:
  """Seconds between what is asked and what the car does, where the two fit best."""
  dt = float(np.median(np.diff(t)))
  if dt > 0.12:  # the small logs have two of these a second
    return None
  best = (0.0, None)
  parts = [s for s in stretches(on, t, 10.0) if np.std(asked[s]) > 1e-5]
  for n in range(round(1.0 / dt) + 1):
    x = np.concatenate([np.diff(asked[s])[:len(asked[s]) - 1 - n] for s in parts]) if parts else np.array([])
    y = np.concatenate([np.diff(got[s])[n:] for s in parts]) if parts else np.array([])
    if len(x) > 200 and np.std(x) > 0 and np.std(y) > 0:
      fit = float(np.corrcoef(x, y)[0, 1])
      if fit > max(best[0], 0.2):
        best = (fit, n * dt)
  return best[1]


def stop_lines(drive: Drive, start: float) -> list[str]:
  """A stop that was planned, held for a moment, and was none: the car was fast enough again when the plan was dropped."""
  stops = [s for s in drive.stops if s[1] >= STOP_S]
  false = [s for s in stops if s[3] > max(10 * MPH, 0.6 * s[2]) and not s[4]]
  out = [f"Stops the model planned: {len(stops)}. With no car ahead and dropped again while driving on: {len(false)}."]
  for t, long, before, after, _ in false[:12]:
    out.append(f"  at {clock(t - start)}: {long:.1f} s, {before / MPH:.0f} to {after / MPH:.0f} mph")
  return out


def stalk_lines(drive: Drive) -> list[str]:
  sent = drive.touched.get("sent", 0)
  if not sent:
    return ["Wipers and lights when engaging: needs the full logs (rlog), and cruise used once."]
  wrong = {k: n for k, n in drive.touched.items() if k != "sent" and n}
  if not wrong:
    return [f"Wipers and lights when engaging: all {sent} stalk messages we sent had them as your own lever had. If a wiper moves, it is not from us."]
  return [f"Wipers and lights when engaging: of {sent} stalk messages we sent, " + ", ".join(f"{n} changed the {k}" for k, n in wrong.items()) + "."]


def clock(s: float) -> str:
  return f"{int(s) // 60}:{int(s) % 60:02}"


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  parser.add_argument("folder", nargs="?", default=LOGS)
  args = parser.parse_args()
  routes: dict[str, list[str]] = {}
  for folder in glob.glob(os.path.join(args.folder, "**", "*--*"), recursive=True):
    route, _, minute = folder.rpartition("--")
    if minute.isdigit() and (newest(folder, "rlog") or newest(folder, "qlog")):
      routes.setdefault(route, []).append(folder)
  if not routes:
    print("No drives found in " + args.folder)
  for route, folders in sorted(routes.items(), key=lambda r: min(os.path.getmtime(f) for f in r[1])):
    folders.sort(key=lambda f: int(f.rpartition("--")[2]))
    drive, warnings, close = Drive(), [], 0.0
    full = 0
    for folder in folders:
      rlog, qlog = newest(folder, "rlog"), newest(folder, "qlog")
      full += rlog is not None
      collect(read(rlog or qlog), drive)
      minute = check(read(rlog or qlog), 0.01 if rlog else 0.1)
      warnings += [f"  minute {folder.rpartition('--')[2]}, {w}" for w in minute.warnings]
      close = max(close, minute.worst)
    print(f"\n=== {os.path.basename(route)}: {len(folders)} minutes, {full} of them with the full log ===")
    start = drive.rows.t[0] if drive.rows.t else 0.0
    for line in report(drive):
      print(line)
    print(f"Warn when the car isn't steering: would have warned {len(warnings)} times. Furthest off: {close:.0%} of what is allowed" +
          (", close" if CLOSE < close and not warnings else "") + ".")
    for line in [*warnings, *stop_lines(drive, start), *stalk_lines(drive)]:
      print(line, flush=True)


if __name__ == "__main__":
  main()
