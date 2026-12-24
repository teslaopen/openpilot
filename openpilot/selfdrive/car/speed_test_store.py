"""Keeps every speed test that was driven (opendbc preap/speed_test.py), one small file each.

As a process it only listens. While a test is ready or running it collects the
exact speed, the set speed, our stalk steps, the motor torque and the slope, and
writes them the moment the test ends, also when the driver took over. The files
are outside the drive logs and outside the software, so they outlast both the
clean-up of old drives and updates.

scripts/nap/speed_test_report.py reads them, and fills in tests from drive logs
that a version without this process made.
"""
import json
import os
import re
import time
from collections import deque

import numpy as np

import openpilot.cereal.messaging as messaging
from openpilot.common.swaglog import cloudlog
from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap import speed_test_fit as fit

STALK = 0x45
DI_TORQUE1 = 0x108
LEAD_IN = 3.0  # s of motor torque before a test starts, for how even it is on its own
MS_TO_MPH = 2.236936
SAME_RUN_NS = 5_000_000_000
VERSION = 1
NAME = re.compile(r"(\d{8}-\d{4}|nodate)_test(\d+)_half(\d+)_(\d+)\.json")


def default_dir() -> str:
  if override := os.environ.get("SPEED_TEST_DIR"):
    return override
  if os.path.isdir("/data/media/0"):
    return "/data/media/0/speed_tests"
  return os.path.expanduser("~/speed_tests")


# files

def saved(folder: str | None = None) -> list[dict]:
  """What is there, oldest first, from the file names alone: when, test, halves, mono, path."""
  folder = folder or default_dir()
  try:
    names = os.listdir(folder)
  except OSError:
    return []
  found = [(m, name) for name in names if (m := NAME.fullmatch(name))]
  out = [{"when": m[1], "test": int(m[2]), "halves": int(m[3]), "mono": int(m[4]), "path": os.path.join(folder, name)} for m, name in found]
  return sorted((x for x in out if x["test"] in st.BY_ID), key=lambda x: (x["when"], x["mono"]))


def progress(folder: str | None = None) -> dict[int, tuple[int, int]]:
  """test -> (times driven to the end, most halves of any run)."""
  out: dict[int, tuple[int, int]] = {}
  for x in saved(folder):
    times, best = out.get(x["test"], (0, 0))
    out[x["test"]] = (times + (x["halves"] >= st.BY_ID[x["test"]].halves), max(best, x["halves"]))
  return out


def known(run: fit.Run, folder: str | None = None) -> bool:
  return any(x["test"] == run.test and abs(x["mono"] - run.mono) < SAME_RUN_NS for x in saved(folder))


def _list(x, digits):
  return None if x is None else [round(float(v), digits) for v in x]


def save(run: fit.Run, folder: str | None = None) -> str | None:
  """Writes one run. None when no step was sent: then there is nothing to keep."""
  folder = folder or default_dir()
  if not run.taps:
    return None
  os.makedirs(folder, exist_ok=True)
  data = {"version": VERSION, "test": run.test, "when": run.when, "reason": run.reason, "noisy": run.noisy, "unit": run.unit, "mono": run.mono,
          "road": run.road, "taps": [[round(t, 3), int(b)] for t, b in run.taps], "t": _list(run.t, 3), "v": _list(run.v, 3),
          "set_speed": _list(run.set_speed, 2), "torque_t": _list(run.torque_t, 3), "torque": _list(run.torque, 2)}
  stamp = re.sub(r"\D", "", run.when)
  stamp = f"{stamp[:8]}-{stamp[8:12]}" if len(stamp) == 12 else "nodate"
  path = os.path.join(folder, f"{stamp}_test{run.test}_half{run.halves}_{run.mono}.json")
  with open(path + ".tmp", "w") as f:
    json.dump(data, f)
    f.flush()
    os.fsync(f.fileno())
  os.replace(path + ".tmp", path)
  return path


def load(path: str) -> fit.Run | None:
  try:
    with open(path) as f:
      d = json.load(f)
    if d["version"] != VERSION:
      return None
    arrays = {k: None if d[k] is None else np.array(d[k], float) for k in ("t", "v", "set_speed", "torque_t", "torque")}
    return fit.Run(d["test"], arrays["t"], arrays["v"], arrays["set_speed"], [(t, b) for t, b in d["taps"]], d["reason"], d["unit"], d["when"],
                   arrays["torque_t"], arrays["torque"], d["noisy"], d["mono"], None if d["road"] is None else tuple(d["road"]))
  except (OSError, ValueError, KeyError, TypeError):
    return None


# messages

def cluster_units(speeds_ms):
  """Set speeds are whole numbers on the cluster: whole mph or whole km/h?"""
  def off(factor):
    x = np.asarray(speeds_ms) * factor
    return float(np.mean(np.abs(x - np.round(x))))
  return 1.0 if off(MS_TO_MPH) <= off(3.6) else st.MPH["KPH"]


def motor_torque(dat):
  """DI_torqueMotor in Nm, None when the car sends no value (tesla_preap.dbc)."""
  if len(dat) < 8:
    return None
  raw = dat[2] | (dat[3] & 0x1F) << 8
  raw -= 0x2000 if raw & 0x1000 else 0
  return None if raw == -0x1000 else raw * 0.25


class Collector:
  """Turns messages, live or from a log, into runs. Each finished run goes to `done`."""
  def __init__(self, done):
    self.done = done
    self.rows, self.taps, self.test, self.when = [], [], 0, ""
    self.torque, self.pitch, self.noisy, self.mono = deque(), [], "none", 0
    self.raw_torque = False

  def close(self, reason):
    if len(self.rows) > 200:
      rows = np.array(self.rows)
      unit = cluster_units(rows[:, 2])
      t0 = rows[0, 0]
      road = np.array(self.pitch).reshape(-1, 2)
      # everything in mph
      self.done(fit.Run(self.test, rows[:, 0] - t0, rows[:, 1] * MS_TO_MPH, np.round(rows[:, 2] * MS_TO_MPH * unit) / unit,
                        [(t - t0, b) for t, b in self.taps if t >= t0], reason, unit, self.when, *self._torque(t0), self.noisy, self.mono,
                        fit.road_pull(road[:, 0] - t0, road[:, 1])))
    self.rows, self.taps, self.pitch = [], [], []

  def _torque(self, t0):
    x = np.array([(t, nm) for t, nm in self.torque if t >= t0 - LEAD_IN]).reshape(-1, 2)
    return (x[:, 0] - t0, x[:, 1]) if len(x) else (None, None)

  def _add_torque(self, now, nm):
    self.torque.append((now, nm))
    while self.torque and not self.rows and self.torque[0][0] < now - LEAD_IN - 1:
      self.torque.popleft()

  def add(self, m):
    which, now = m.which(), m.logMonoTime * 1e-9
    if which == "carState":
      cs = m.carState
      test = cs.preapSpeedTest
      if str(test.state) == st.RUNNING:
        if not self.rows:
          self.mono = m.logMonoTime
        self.test, self.noisy = test.test, str(test.noisy)
        self.rows.append((now, cs.vEgoRaw, cs.cruiseState.speed))
      elif self.rows:
        self.close(str(test.reason))
      if not self.raw_torque and cs.preapMotorTorque != 0:
        self._add_torque(now, cs.preapMotorTorque)
    elif which == "can":  # the comma logs all of it, so tests driven on an older version have it too
      for c in m.can:
        if c.address == DI_TORQUE1 and c.src == 0 and (nm := motor_torque(c.dat)) is not None:
          if not self.raw_torque:
            self.raw_torque = True
            self.torque.clear()
          self._add_torque(now, nm)
    elif which == "carControl" and self.rows:
      if len(m.carControl.orientationNED) == 3:
        self.pitch.append((now, m.carControl.orientationNED[1]))
    elif which == "sendcan" and self.rows:
      for c in m.sendcan:
        if c.address == STALK and c.dat and (c.dat[0] & 0x3F) in fit.STEP_BUTTONS:
          self.taps.append((now, c.dat[0] & 0x3F))


# the process

BUSY = (st.READY, st.STARTING, st.RUNNING)


def record(run: fit.Run):
  try:
    if path := save(run):
      cloudlog.warning(f"speed test saved: {os.path.basename(path)}")
  except Exception:
    cloudlog.exception("speed test not saved")


def main():
  idle = messaging.sub_sock("carState", conflate=True, timeout=1000)
  while True:
    # nothing to do for nearly all of a drive: look four times a second
    m = messaging.recv_one(idle)
    if m is None or str(m.carState.preapSpeedTest.state) not in BUSY:
      time.sleep(0.25)
      continue

    collector = Collector(record)
    socks = [messaging.sub_sock(s, conflate=False) for s in ("carState", "carControl", "sendcan")]
    quiet, state = 0, st.READY
    try:
      while state in BUSY and quiet < 100:
        time.sleep(0.05)
        messages = sorted((x for s in socks for x in messaging.drain_sock(s)), key=lambda x: x.logMonoTime)
        quiet = 0 if messages else quiet + 1
        for x in messages:
          collector.when = time.strftime("%Y-%m-%d %H:%M") if time.time() > 1.7e9 else ""  # noqa: TID251 the date
          collector.add(x)
          if x.which() == "carState":
            state = str(x.carState.preapSpeedTest.state)
    finally:  # also when the car is switched off during a test
      collector.close("logEnds")


if __name__ == "__main__":
  main()
