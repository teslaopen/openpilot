"""What the speed test pages of the comma 4 and the 3X share: status text, requests, results.

The tests themselves run in the car process (opendbc preap/speed_test.py). A
page only asks for one, so closing it or the UI restarting never leaves the car
in a test. Tune values are only saved here, by hand, with the car off. The comma
3X's driving screen can change the same setting while driving (live_tune.py).
"""
import json
import os
import subprocess
import sys
import threading
import time

from openpilot.common.basedir import BASEDIR
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.car import speed_test_store as store
from openpilot.selfdrive.ui.ui_state import ui_state
from opendbc.car.tesla.preap import speed_test as st
from opendbc.car.tesla.preap import stalk_acc
from opendbc.car.tesla.preap.interface import is_stalk_following
from opendbc.car.tesla.preap.nap_params import NAPParamKeys

try:  # the values following uses, with their limits. Without them the page only shows what was measured
  from opendbc.car.tesla.preap.cruise_tune import TUNE_LIMITS, CruiseTune
  HAS_TUNE = True
except ImportError:
  HAS_TUNE = False
CRUISE_TUNE = "NAPCruiseTune"

MS_TO_MPH, MS_TO_KPH = 2.236936, 3.6
MILE = 1.609344
USUAL_MPH = 60  # for the road a test needs, before cruise has a speed
REPORT = "scripts/nap/speed_test_report.py"
MEASURED = ("gain_up", "gain_down", "delay_s", "lag_s", "max_up", "max_down")
MEASURED_LABELS = {
  "gain_up": ("Pull per mph, up", "m/s² per mph"),
  "gain_down": ("Pull per mph, down", "m/s² per mph"),
  "delay_s": ("Delay after a tap", "s"),
  "lag_s": ("Build-up time", "s"),
  "max_up": ("Strongest speeding up", "m/s²"),
  "max_down": ("Strongest slowing", "m/s²"),
}
# name: soft, normal and firm, for the comma 4
PRESETS = {"jerk_up": (0.2, 0.3, 0.5), "jerk_down": (0.25, 0.4, 0.7)}
# name: (title, step, what it does)
TASTE = {
  "jerk_up": ("Speeding up firmness", 0.05, "How quickly speeding up may build. Lower is softer."),
  "jerk_down": ("Slowing firmness", 0.05, "How quickly ordinary slowing may build. Lower is softer. Real slowdowns ignore it."),
}
# The 5 mph detent: only when the car controller and the panda take it
FIVE_DOWN = hasattr(stalk_acc, "DECEL_5")


class SpeedTests:
  def __init__(self):
    self._reader: threading.Thread | None = None
    self.read_error = ""
    self._cache: dict = {}
    self._progress: tuple[float, dict] = (-1e9, {})

  # live

  @property
  def units(self) -> str:
    return "km/h" if ui_state.is_metric else "mph"

  def _speed(self, ms: float) -> float:
    return ms * (MS_TO_KPH if ui_state.is_metric else MS_TO_MPH)

  @property
  def live(self) -> bool:
    return ui_state.started and ui_state.sm.alive["carState"]

  def speed_text(self) -> str:
    return f"{self._speed(ui_state.sm['carState'].vEgo):.2f}" if self.live else "--"

  def cruise_text(self) -> str:
    speed = self._speed(ui_state.sm["carState"].cruiseState.speed) if self.live else 0.0
    return f"{speed:.0f}" if speed > 1 else "--"

  def max_text(self) -> str:
    speed = self._speed(ui_state.sm["carState"].preapDriverMaxSpeed) if self.live else 0.0
    return f"{speed:.0f}" if speed > 1 else "--"

  def accel_text(self) -> str:
    return f"{ui_state.sm['carState'].aEgo:+.2f}" if self.live else "--"

  def torque_text(self) -> str:
    return f"{ui_state.sm['carState'].preapMotorTorque:+.0f}" if self.live else "--"

  # tests

  @property
  def tests(self) -> tuple[st.Test, ...]:
    return st.available_tests(FIVE_DOWN)

  def _test(self):
    return ui_state.sm["carState"].preapSpeedTest

  @property
  def state(self) -> str:
    return str(self._test().state) if self.live else st.OFF

  @property
  def current(self) -> int:
    return self._test().test if self.live else 0

  @property
  def busy(self) -> bool:
    """Armed or running: show Stop."""
    return self.state not in (st.OFF, st.DONE, st.ENDED)

  def unavailable(self) -> str:
    """Why no test can be armed, or empty."""
    if not ui_state.started:
      return "Turn the car on"
    if ui_state.CP is None or ui_state.CP.carFingerprint != "TESLA_MODEL_S_PREAP" or not is_stalk_following(ui_state.CP):
      return "Needs Follow the car in front, without a pedal box"
    if not self.live:
      return "Waiting for the car"
    return ""

  def status(self) -> tuple[str, str]:
    """(short, one line more)."""
    why = self.unavailable()
    if why:
      return "Not ready", why
    state, test, reason = self.state, self.current, st.REASON_TEXT.get(str(self._test().reason), "")
    if state == st.WAITING:
      return f"Test {test} armed", reason or "Getting ready"
    if state == st.READY:
      return f"Test {test} ready", "Tap the stalk up once to start"
    if state == st.STARTING:
      return f"Test {test} starting", "First step in a few seconds"
    if state == st.RUNNING:
      return f"Test {test} running", "Brake, gas or stalk ends it"
    if state == st.DONE:
      return f"Test {test} saved", "Normal following is back"
    if state == st.ENDED:
      return f"Test {test} ended", f"{reason}. What it measured is saved"
    if test and reason:
      return f"Test {test} ended", reason
    return "Pick a test", "Then pull the stalk twice"

  # what is saved

  def _saved(self) -> dict[int, tuple[int, int]]:
    now = time.monotonic()
    if now - self._progress[0] > 1.0:  # the page asks every frame
      self._progress = (now, store.progress())
    return self._progress[1]

  def is_done(self, test: st.Test) -> bool:
    return self._saved().get(test.id, (0, 0))[0] > 0

  def saved_text(self, test: st.Test) -> str:
    times, halves = self._saved().get(test.id, (0, 0))
    if times:
      return "done" if times == 1 else f"done {times}x"
    return "part saved" if halves else "to do"

  @property
  def missing(self) -> tuple[st.Test, ...]:
    return tuple(t for t in self.tests if not self.is_done(t))

  def road_text(self, test: st.Test) -> str:
    """Road this test takes at the speed cruise is set to."""
    mph = ui_state.sm["carState"].cruiseState.speed * MS_TO_MPH if self.live else 0.0
    miles = st.road_miles(test, mph if mph >= 18 else USUAL_MPH)
    return f"{miles * MILE:.1f} km" if ui_state.is_metric else f"{miles:.1f} mi"

  def _ask(self, what: str):
    ui_state.params.put(NAPParamKeys.SPEED_TEST_REQUEST, f"{what}:{int(time.monotonic() * 1000)}")

  def start(self, test_id: int):
    if not self.unavailable():
      self._ask(f"run:{test_id}")

  def start_missing(self):
    """The ones not done yet, one by one, each with its own tap. All of them once none is missing."""
    if not self.unavailable():
      self._ask("run:" + ",".join(str(t.id) for t in self.missing or self.tests))

  def stop(self):
    self._ask("stop:0")

  # results

  def _param(self, key: str) -> dict | None:
    """A saved JSON object, read at most twice a second: pages ask every frame."""
    now = time.monotonic()
    if key not in self._cache or now - self._cache[key][0] > 0.5:
      try:
        value = ui_state.params.get(key)
      except Exception:
        value = None
      self._cache[key] = (now, value if isinstance(value, dict) else None)
    return self._cache[key][1]

  @property
  def reading(self) -> bool:
    return self._reader is not None and self._reader.is_alive()

  def read_results(self):
    """Read the drive logs. Heavy, so only with the car off."""
    if self.reading or not ui_state.is_offroad():
      return
    self.read_error = ""

    def work():
      try:
        done = subprocess.run([sys.executable, os.path.join(BASEDIR, REPORT), "--save"], cwd=BASEDIR, capture_output=True, text=True,
                              timeout=600, preexec_fn=lambda: os.nice(10), check=False)
        if done.returncode != 0:
          self.read_error = (done.stdout.strip().splitlines() or ["Could not read the logs"])[-1] if not done.stderr else "Could not read the logs"
          cloudlog.warning(f"speed test report: {done.stdout[-500:]} {done.stderr[-2000:]}")
      except Exception:
        self.read_error = "Could not read the logs"
        cloudlog.exception("speed test report failed")

    self._reader = threading.Thread(target=work, daemon=True)
    self._reader.start()

  def result(self) -> dict | None:
    result = self._param(NAPParamKeys.SPEED_TEST_RESULT)
    return result if result is not None and result.get("version") == 1 else None

  def summary(self) -> tuple[str, bool]:
    """(what the results say, usable)."""
    result = self.result()
    if self.read_error:
      return self.read_error, False
    if result is None:
      return "No results yet. Drive some tests, turn the car off, then read them.", False
    if not result["ok"]:
      return f"{result['when']}: not good enough. {result['why']}.", False
    noisy = f" ({result['noisy']} noisy)" if result.get("noisy") else ""
    return f"{result['when']}: {result['runs']} tests{noisy}, model within {result['error_mph']:.2f} mph.", True

  def timing_text(self) -> str:
    result = self.result()
    timing = result.get("timing", {}) if result else {}
    parts = []
    if "tap_gap_s" in timing:
      parts.append(f"1 mph taps blend up to {timing['tap_gap_s']} s apart.")
    if "five_near_mph" in timing:
      parts.append(f"Next 5 mph step at {timing['five_near_mph']:.1f} mph to go.")
    return " ".join(parts)

  def torque_rows(self) -> list[dict]:
    """The newest run of each test that has motor torque, in the order of the tests."""
    result = self.result()
    rows = {r["test"]: r for r in (result or {}).get("tests", []) if r.get("torque_jump") is not None and r["test"] in st.BY_ID}
    return [rows[i] for i in sorted(rows)]

  def torque_note(self) -> str:
    result, rows = self.result(), self.torque_rows()
    if result is None:
      return "No results yet. Drive some tests, turn the car off, then read them."
    if not rows:
      return "No motor torque in these results. Press Read results again."
    steady = [r["torque_idle"] for r in rows if r.get("torque_idle") is not None]
    note = f"{result['when']}: less is smoother."
    if steady:
      note += f" At a steady speed the biggest jump is {max(steady):.0f} Nm."
    if any(r.get("noisy", "none") != "none" for r in rows):
      note += " Marked runs are noisy."
    if not result.get("accel_per_nm"):
      note += " Torque did not go with the speed, so the tune uses speed alone."
    return note

  # tune

  def _saved_tune(self) -> dict:
    return self._param(CRUISE_TUNE) or {}

  def tune(self) -> "CruiseTune":
    return CruiseTune.from_json(json.dumps(self._saved_tune()))

  def now_text(self, name: str) -> str:
    return f"{getattr(self.tune(), name):.2f}" if HAS_TUNE else "--"

  def _save(self, changes: dict):
    if not HAS_TUNE or not ui_state.is_offroad():
      return
    saved = {k: v for k, v in self._saved_tune().items() if k in TUNE_LIMITS}
    for name, value in changes.items():
      low, high = TUNE_LIMITS[name]
      value = round(min(high, max(low, float(value))), 3)
      saved[name] = value
      if value == getattr(CruiseTune(), name):
        del saved[name]
    self._write_tune(saved)

  def _write_tune(self, values: dict):
    ui_state.params.put(CRUISE_TUNE, values, block=True)
    self._cache.pop(CRUISE_TUNE, None)

  def proposed(self) -> dict:
    """Measured values that differ from what the car uses now, only from a good result."""
    result = self.result()
    if not HAS_TUNE or result is None or not result.get("ok"):
      return {}
    now, new = self.tune(), {}
    for name in MEASURED:
      value = result.get("values", {}).get(name)
      if isinstance(value, (int, float)) and not isinstance(value, bool):
        low, high = TUNE_LIMITS[name]
        value = min(high, max(low, float(value)))
        if abs(value - getattr(now, name)) >= 0.005:
          new[name] = value
    return new

  def accept(self):
    self._save(self.proposed())

  def set_value(self, name: str, value: float):
    self._save({name: value})

  def nudge(self, name: str, direction: int):
    self.set_value(name, getattr(self.tune(), name) + direction * TASTE[name][1])

  @property
  def five_down(self) -> bool:
    return HAS_TUNE and bool(self.tune().five_down)

  def set_five_down(self, on: bool):
    self._save({"five_down": int(on)})

  def reset_tune(self):
    if HAS_TUNE and ui_state.is_offroad():
      self._write_tune({})
