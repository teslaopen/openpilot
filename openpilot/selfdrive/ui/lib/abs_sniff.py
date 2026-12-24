"""Staged 1-5 mph ABS CAN sniff test: shared logic for comma 4 and comma 3X.

Listen-only. This module never sends CAN messages: it subscribes to the
received 'can' service and writes raw frames to a JSON-lines file. There is
no transmit socket, no sendcan, and no panda command anywhere in here.

Stages are gated: a stage can only be started by an explicit user tap, and
the next stage stays locked until the user confirms the previous stage
completed safely. Abort never unlocks the next stage.

Research basis (2026-12-24): no known external "brake now" CAN command to
the ABS/ESP unit on the April 2013 pre-Autopilot Model S; the ESP unit
sends brake status frames. This test records raw frames so that picture
can be verified on the actual car. Target frames counted in the summary:

  expected present (ESP status / inputs):
    0x115 ESP_115h   payload undecoded in every database checked
    0x125 ESP_ACC    acceleration, firmware-dependent
    0x135 ESP_135h   ABS event, brake lamp, disc wipe, hill hold, boost
    0x145 ESP_145h   master-cylinder pressure (layout not in this repo's
                     database; Model 3 layout differs, do not mix)
    0x155 ESP_B      vehicle speed, wheel pulse counts
    0x20A BrakeMessage  driver brake status, sender undocumented
    0x208 GTW_ESP1   gateway -> ESP, only documented ESP input
                     (disc-wipe request, hill-hold enable, ESP mode)
  expected absent on a stock 2013 car:
    0x175, 0x148, 0x39D, 0x553, 0x554

Raw bytes are logged for every frame. Decoded values are only speed
(from carState, itself decoded from 0x155) and manual event markers:
this repo's tesla_can.dbc has no 0x145/0x208 layout, so inventing one
here would corrupt the evidence. Decode offline with a full database.
"""
import json
import os
import time
from dataclasses import dataclass

MS_TO_MPH = 2.236936

TARGET_FRAMES = {
  0x115: "ESP_115h (payload undecoded)",
  0x125: "ESP_ACC (acceleration, firmware-dependent)",
  0x135: "ESP_135h (ABS event / wipe / hill hold / boost)",
  0x145: "ESP_145h (master-cylinder pressure)",
  0x155: "ESP_B (speed, wheel pulses)",
  0x20A: "BrakeMessage (driver brake status)",
  0x208: "GTW_ESP1 (gateway to ESP: disc-wipe request)",
}
EXPECTED_ABSENT = {
  0x175: "ESP_wheelSpeeds (iBooster cars only)",
  0x148: "DI_espControl (iBooster cars only)",
  0x39D: "IBST_status (factory iBooster only)",
  0x553: "retrofit iBooster brake command (not stock)",
  0x554: "retrofit iBooster brake status (not stock)",
}
ALL_WATCHED = {**TARGET_FRAMES, **EXPECTED_ABSENT}


@dataclass(frozen=True)
class Stage:
  id: str
  title: str
  instruction: str
  target_mph: float | None  # None = parked stage
  duration_s: float | None = None  # auto-end after this long (baseline)

  @property
  def band(self) -> tuple[float, float]:
    if self.target_mph is None:
      return (0.0, 0.5)
    return (max(0.0, self.target_mph - 0.5), self.target_mph + 0.5)

  @property
  def ceiling_mph(self) -> float:
    return self.band[1]


STAGES = (
  Stage("parked_baseline", "Parked baseline",
        "Parked, foot OFF the brake, hands off everything. Recording runs 30 seconds, then stops itself.", None, 30.0),
  Stage("parked_brake", "Parked brake sweep",
        "Parked. Press the brake slowly, hold it hard, release slowly. Do that twice. Tap the marker buttons as you press and release.", None),
  Stage("brake_1mph", "1 mph brake test",
        "Roll at about 1 mph, then brake gently to a full stop. Passenger taps markers; driver only drives.", 1.0),
  Stage("brake_2mph", "2 mph brake test",
        "Roll at about 2 mph, then brake gently to a full stop.", 2.0),
  Stage("brake_3mph", "3 mph brake test",
        "Roll at about 3 mph, then brake gently to a full stop.", 3.0),
  Stage("brake_4mph", "4 mph brake test",
        "Roll at about 4 mph, then brake gently to a full stop.", 4.0),
  Stage("brake_5mph", "5 mph brake test",
        "Roll at about 5 mph, then brake gently to a full stop. This is the fastest stage.", 5.0),
  Stage("control_3mph", "Control run, 3 mph, no brake",
        "Roll at about 3 mph and do NOT touch the brake pedal. Let regen/coast stop the car. "
        "This separates rolling frames from braking frames.", 3.0),
)

SAFETY_LINES = (
  "Closed private area only. No traffic, no people in the path.",
  "Passenger works the screen. Driver only drives, foot ready on the brake.",
  "Listen-only: this test records messages. It never sends any.",
  "Each test starts only when you tap Start, after the one before it was confirmed safe.",
  "Abort is always on screen. Abort never unlocks the next test.",
  "If anything feels wrong: brake, stop, tap Abort.",
)


def default_out_dir() -> str:
  override = os.environ.get("ABS_SNIFF_DIR")
  if override:
    return override
  if os.path.isdir("/data/media/0"):
    return "/data/media/0/abs_sniff"
  return os.path.expanduser("~/abs_sniff")


@dataclass
class StageResult:
  stage_id: str
  outcome: str = "not run"  # not run | recording | completed safely | aborted | not safe
  frames: int = 0
  over_speed_frames: int = 0
  max_speed_mph: float = 0.0
  seconds: float = 0.0


class AbsSniffTest:
  """State machine + recorder. UI pages drive it; it owns no widgets.

  States: safety -> ready -> recording -> confirm -> ready (next stage)
  ... -> done. Abort: recording -> ready (same stage, still locked
  beyond it). "Not safe": confirm -> stopped. Restart resets to safety.
  """

  def __init__(self, speed_mph_fn=None, clock=time.monotonic, out_dir=None):
    self._speed_fn = speed_mph_fn or (lambda: 0.0)
    self._clock = clock
    self._out_dir = out_dir or default_out_dir()
    self._can_sock = None
    self._file = None
    self._lines_since_flush = 0
    self._last_speed_write = 0.0
    self.reset()

  # ----- state -----
  def reset(self):
    self._close_file()
    self.state = "safety"  # safety | ready | recording | confirm | stopped | done
    self.stage_index = 0  # next stage to run / current stage
    self.results = [StageResult(s.id) for s in STAGES]
    self.counts = {addr: 0 for addr in ALL_WATCHED}
    self.total_frames = 0
    self.session_path = None
    self.session_started = None
    self.stage_started = None
    self.note = ""

  @property
  def stage(self) -> Stage:
    return STAGES[min(self.stage_index, len(STAGES) - 1)]

  @property
  def recording(self) -> bool:
    return self.state == "recording"

  def stage_status(self, index: int) -> str:
    """locked | current | done | aborted | not safe, for the checklist."""
    outcome = self.results[index].outcome
    if outcome == "completed safely":
      return "done"
    if index == self.stage_index and self.state != "done":
      return "current"
    if outcome in ("aborted", "not safe"):
      return outcome
    return "locked" if index > self.stage_index else outcome

  def speed_mph(self) -> float:
    try:
      return abs(float(self._speed_fn()))
    except Exception:
      return 0.0

  def speed_state(self) -> str:
    """in band | below | too fast, against the current stage."""
    speed = self.speed_mph()
    low, high = self.stage.band
    if speed > high:
      return "too fast"
    if speed < low:
      return "below"
    return "in band"

  def elapsed_s(self) -> float:
    if self.stage_started is None:
      return 0.0
    if self.recording:
      return self._clock() - self.stage_started
    return self.results[self.stage_index].seconds if self.stage_index < len(STAGES) else 0.0

  # ----- user actions (the only way stages advance) -----
  def accept_safety(self) -> bool:
    if self.state != "safety":
      return False
    self.state = "ready"
    self.note = "Stage 1 is unlocked. Nothing records until you tap Start."
    return True

  def start_stage(self, index: int | None = None) -> bool:
    """Start the current unlocked stage. Locked stages cannot start."""
    if self.state != "ready":
      return False
    if index is not None and index != self.stage_index:
      return False  # skipping ahead is impossible
    if self.stage_index >= len(STAGES):
      return False
    self._open_session()
    self.state = "recording"
    self.stage_started = self._clock()
    self._last_speed_write = 0.0
    result = self.results[self.stage_index]
    result.outcome = "recording"
    result.frames = 0
    result.over_speed_frames = 0
    result.max_speed_mph = 0.0
    self.note = f"Recording: {self.stage.title}"
    self._write({"type": "stage_start", "stage": self.stage.id, "title": self.stage.title,
                 "target_mph": self.stage.target_mph, "band_mph": list(self.stage.band)})
    return True

  def end_stage(self) -> bool:
    if not self.recording:
      return False
    self._finish_stage("ended")
    self.state = "confirm"
    self.note = "Stage ended. Was it completed safely?"
    return True

  def abort(self) -> bool:
    """Abort recording. Never unlocks the next stage; same stage retries."""
    if not self.recording:
      return False
    self._finish_stage("aborted")
    self.results[self.stage_index].outcome = "aborted"
    self.state = "ready"
    self.note = "Aborted. Next test stays locked. Retry this stage when ready."
    return True

  def confirm_safe(self) -> bool:
    """The only action that unlocks exactly the next stage."""
    if self.state != "confirm":
      return False
    self.results[self.stage_index].outcome = "completed safely"
    self._write({"type": "stage_confirmed_safe", "stage": self.stage.id})
    self.stage_index += 1
    if self.stage_index >= len(STAGES):
      self.state = "done"
      self.note = "All stages completed safely."
      self._write_summary()
      self._close_file()
    else:
      self.state = "ready"
      self.note = f"Unlocked: {self.stage.title}. It starts only when you tap Start."
    return True

  def confirm_not_safe(self) -> bool:
    if self.state != "confirm":
      return False
    self.results[self.stage_index].outcome = "not safe"
    self._write({"type": "stage_not_safe", "stage": self.stage.id})
    self.state = "stopped"
    self.note = "Test stopped. Nothing further is unlocked."
    self._write_summary()
    self._close_file()
    return True

  def restart(self):
    """Reset all locks. The old session file is kept as-is."""
    self._write({"type": "session_restarted"})
    self.reset()

  def close(self):
    """Leaving the page: stop recording, mark aborted, unlock nothing."""
    if self.recording:
      self.abort()
    self._write_summary()
    self._close_file()

  def marker(self, name: str) -> bool:
    if not self.recording:
      return False
    self._write({"type": "marker", "stage": self.stage.id, "marker": name,
                 "speed_mph": round(self.speed_mph(), 3)})
    return True

  # ----- recording -----
  def record_frame(self, bus: int, address: int, data: bytes):
    if not self.recording:
      return
    speed = self.speed_mph()
    over = speed > self.stage.ceiling_mph
    result = self.results[self.stage_index]
    result.frames += 1
    result.max_speed_mph = max(result.max_speed_mph, speed)
    if over:
      result.over_speed_frames += 1
    self.total_frames += 1
    if address in self.counts:
      self.counts[address] += 1
    self._write({"type": "frame", "stage": self.stage.id, "bus": bus,
                 "id": f"0x{address:03X}", "len": len(data), "data": data.hex(),
                 "speed_mph": round(speed, 3), "over_speed": over})

  def update(self):
    """Called by the UI each frame: drain received CAN, auto-end baseline."""
    if not self.recording:
      return
    self._drain_can()
    now = self._clock()
    if now - self._last_speed_write >= 0.1:
      self._last_speed_write = now
      self._write({"type": "speed", "stage": self.stage.id,
                   "speed_mph": round(self.speed_mph(), 3),
                   "speed_state": self.speed_state()})
    if self.stage.duration_s is not None and now - self.stage_started >= self.stage.duration_s:
      self.marker("auto_end_duration_reached")
      self.end_stage()

  def _drain_can(self):
    # Subscribe lazily so host tests never need the messaging library.
    # Receive-only: sub_sock on 'can'. No publisher is created, ever.
    try:
      if self._can_sock is None:
        from openpilot.cereal import messaging
        self._can_sock = messaging.sub_sock("can", timeout=0)
      from openpilot.cereal import messaging
      for msg in messaging.drain_sock(self._can_sock):
        if msg.which() == "can":
          for frame in msg.can:
            self.record_frame(frame.src, frame.address, bytes(frame.dat))
    except Exception:
      # No car / no messaging (bench, host): recording continues with
      # markers and speed samples; frame count honestly stays low.
      self._can_sock = None

  # ----- file -----
  def _open_session(self):
    if self._file is not None:
      return
    os.makedirs(self._out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    self.session_path = os.path.join(self._out_dir, f"abs_sniff_{stamp}.jsonl")
    self._file = open(self.session_path, "a", encoding="utf-8")
    self.session_started = self._clock()
    self._write({"type": "session_start", "wall_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                 "listen_only": True,
                 "target_frames": {f"0x{a:03X}": name for a, name in TARGET_FRAMES.items()},
                 "expected_absent": {f"0x{a:03X}": name for a, name in EXPECTED_ABSENT.items()},
                 "stages": [s.id for s in STAGES]})

  def _finish_stage(self, how: str):
    result = self.results[self.stage_index]
    result.seconds = self._clock() - self.stage_started if self.stage_started else 0.0
    self._write({"type": "stage_end", "stage": self.stage.id, "how": how,
                 "seconds": round(result.seconds, 2), "frames": result.frames,
                 "over_speed_frames": result.over_speed_frames,
                 "max_speed_mph": round(result.max_speed_mph, 3)})
    if self._file:
      self._file.flush()

  def summary(self) -> dict:
    return {
      "stages": [{"stage": r.stage_id, "outcome": r.outcome, "frames": r.frames,
                  "over_speed_frames": r.over_speed_frames,
                  "max_speed_mph": round(r.max_speed_mph, 2),
                  "seconds": round(r.seconds, 1)} for r in self.results],
      "total_frames": self.total_frames,
      "target_counts": {f"0x{a:03X}": self.counts[a] for a in TARGET_FRAMES},
      "present": [f"0x{a:03X}" for a in ALL_WATCHED if self.counts[a] > 0],
      "absent": [f"0x{a:03X}" for a in ALL_WATCHED if self.counts[a] == 0],
      "expected_absent_seen": [f"0x{a:03X}" for a in EXPECTED_ABSENT if self.counts[a] > 0],
      "session_path": self.session_path,
      "session_seconds": round(self._clock() - self.session_started, 1) if self.session_started else 0.0,
    }

  def summary_lines(self) -> list[str]:
    s = self.summary()
    lines = [f"{r['stage']}: {r['outcome']}, {r['frames']} frames, max {r['max_speed_mph']} mph"
             for r in s["stages"]]
    lines.append(f"Total frames: {s['total_frames']}")
    for addr, name in ALL_WATCHED.items():
      count = self.counts[addr]
      tag = "EXPECTED ABSENT" if addr in EXPECTED_ABSENT else "target"
      lines.append(f"0x{addr:03X} {name} [{tag}]: {'PRESENT x' + str(count) if count else 'absent'}")
    if s["expected_absent_seen"]:
      lines.append("Note: expected-absent frames were seen: " + ", ".join(s["expected_absent_seen"]) +
                   " — check car equipment/firmware before interpreting.")
    lines.append(f"Log file: {s['session_path']}")
    lines.append("Send the log file for analysis. This test alone does not prove a brake command exists.")
    return lines

  def _write_summary(self):
    if self._file is not None:
      self._write({"type": "summary", **self.summary()})

  def _write(self, record: dict):
    if self._file is None:
      return
    record = {"t_mono": round(self._clock(), 6), **record}
    self._file.write(json.dumps(record) + "\n")
    self._lines_since_flush += 1
    if self._lines_since_flush >= 500:
      self._lines_since_flush = 0
      self._file.flush()

  def _close_file(self):
    if self._file is not None:
      try:
        self._file.flush()
        self._file.close()
      except Exception:
        pass
      self._file = None


# ----- disc-wipe passive logging run (separate from the staged test) -----
# Natural disc wipe is a wet/highway function, so this run is NOT locked
# behind the 1-5 mph stages and unlocks nothing. Passive only: it records
# whether the gateway requests a wipe (0x208), whether the ESP reports
# wiping (0x135), and what master-cylinder pressure does (0x145).
# Decoded values use the Unity (Tinkla/xnor) database layout, which is
# unproven on the April 2013 car; raw bytes are always logged alongside.
DISC_WIPE_MARKERS = (
  ("wipers_continuous", "Wipers continuous"),
  ("wipers_intermittent", "Wipers intermittent"),
  ("wipers_off", "Wipers off"),
  ("rain_heavier", "Rain heavier"),
  ("rain_lighter", "Rain lighter"),
  ("driver_braked", "Driver braked"),
  ("felt_or_heard", "Felt or heard something"),
)
DISC_WIPE_INSTRUCTION_LINES = (
  "Purpose: log whether the car itself requests a brake disc wipe in wet weather, and what the wipe-active flag and brake pressure do. This finds out if those signals exist on this car.",
  "Conditions needed: rain or wet road, wipers on continuous, steady highway speed above about 45 mph where legal and safe, as little driver braking as possible.",
  "Suggested run: about 20 minutes, or at least 3 wipe events. A dry-road run with wipers off is a useful control run.",
  "Passenger works the screen and taps markers. Driver only drives.",
  "Listen-only: this records messages. It never sends any. It cannot start a wipe.",
  "End the run or Abort any time. Nothing is locked or unlocked by this run.",
)


def decode_disc_wipe_frame(address: int, data: bytes) -> dict | None:
  """Unity database layout, unproven on April 2013 car. Raw is truth."""
  if address == 0x208 and len(data) >= 1:
    # GTW_brakeDiscWipeRequest: bits 4-5 of byte 0, little-endian.
    return {"disc_wipe_request": (data[0] >> 4) & 0x3}
  if address == 0x135 and len(data) >= 1:
    # ESP_brakeDiscWipingActive: Motorola bit 4 of byte 0 (mask 0x10);
    # ESP_absBrakeEvent bit 2 (0x04), ESP_brakeLamp bit 3 (0x08).
    return {"disc_wiping_active": bool(data[0] & 0x10),
            "abs_brake_event": bool(data[0] & 0x04),
            "brake_lamp": bool(data[0] & 0x08)}
  if address == 0x145 and len(data) >= 6:
    # ESP_brakeMasterCylPress: bits 32-41 little-endian, 0.25 bar/step,
    # -42.5 bar offset (offset suspect: treat as relative, calibrate
    # against parked baseline). Quality flag bit 13.
    raw = int.from_bytes(data[4:6], "little") & 0x3FF
    return {"master_cyl_pressure_bar_relative": round(raw * 0.25 - 42.5, 2),
            "master_cyl_pressure_raw": raw,
            "master_cyl_pressure_qf": bool(data[1] & 0x20)}
  return None


class DiscWipePassiveRun:
  """Independent passive disc-wipe logger. States: instructions ->
  recording -> done | aborted. Starts only on an explicit user tap;
  no connection to the staged test's locks in either direction."""

  STAGE_ID = "disc_wipe_passive"

  def __init__(self, speed_mph_fn=None, clock=time.monotonic, out_dir=None):
    self._speed_fn = speed_mph_fn or (lambda: 0.0)
    self._clock = clock
    self._out_dir = out_dir or default_out_dir()
    self._can_sock = None
    self._file = None
    self._lines_since_flush = 0
    self._last_speed_write = 0.0
    self.state = "instructions"  # instructions | recording | done | aborted
    self.counts = {addr: 0 for addr in ALL_WATCHED}
    self.total_frames = 0
    self.session_path = None
    self.started = None
    self.ended = None
    self.markers = []  # (elapsed_s, name, speed_mph)
    self.note = ""
    self._speed_sum = 0.0
    self._speed_samples = 0
    self.max_speed_mph = 0.0
    # decoded-event tracking (Unity layout, unproven on this car)
    self._request_value = None
    self._request_since = None
    self.request_events = []  # {value, start_s, hold_s}
    self._active = None
    self._active_since = None
    self.active_events = []  # {start_s, duration_s, delay_from_request_s}
    self._last_request_start = None
    self.pressure_min = None
    self.pressure_max = None
    self.pressure_last = None

  @property
  def recording(self) -> bool:
    return self.state == "recording"

  def speed_mph(self) -> float:
    try:
      return abs(float(self._speed_fn()))
    except Exception:
      return 0.0

  def elapsed_s(self) -> float:
    if self.started is None:
      return 0.0
    end = self._clock() if self.recording else (self.ended or self._clock())
    return max(0.0, end - self.started)

  def start(self) -> bool:
    """Explicit user tap only. Independent of staged-test locks."""
    if self.state != "instructions":
      return False
    self._open_session()
    self.state = "recording"
    self.started = self._clock()
    self._last_speed_write = 0.0
    self.note = "Recording disc-wipe passive log. Passenger taps markers."
    self._write({"type": "stage_start", "stage": self.STAGE_ID,
                 "title": "Disc wipe passive log (wet highway)",
                 "passive_only": True, "decoded_layout": "unity_database_unproven_on_2013"})
    return True

  def end(self) -> bool:
    if not self.recording:
      return False
    self.state = "done"
    self._finish("ended")
    self.note = "Run ended. Summary below; log file has the raw frames."
    return True

  def abort(self) -> bool:
    if not self.recording:
      return False
    self.state = "aborted"
    self._finish("aborted")
    self.note = "Aborted. Partial log is kept."
    return True

  def close(self):
    if self.recording:
      self.abort()
    self._close_file()

  def marker(self, name: str) -> bool:
    if not self.recording:
      return False
    entry = (round(self.elapsed_s(), 2), name, round(self.speed_mph(), 3))
    self.markers.append(entry)
    self._write({"type": "marker", "stage": self.STAGE_ID, "marker": name,
                 "elapsed_s": entry[0], "speed_mph": entry[2]})
    return True

  def record_frame(self, bus: int, address: int, data: bytes):
    if not self.recording:
      return
    speed = self.speed_mph()
    self.total_frames += 1
    self.max_speed_mph = max(self.max_speed_mph, speed)
    if address in self.counts:
      self.counts[address] += 1
    decoded = decode_disc_wipe_frame(address, data)
    if decoded is not None:
      self._track_decoded(address, decoded)
    record = {"type": "frame", "stage": self.STAGE_ID, "bus": bus,
              "id": f"0x{address:03X}", "len": len(data), "data": data.hex(),
              "speed_mph": round(speed, 3), "elapsed_s": round(self.elapsed_s(), 3)}
    if decoded is not None:
      record["decoded_unity_layout_unproven"] = decoded
    self._write(record)

  def _track_decoded(self, address: int, decoded: dict):
    now = self.elapsed_s()
    if address == 0x208:
      value = decoded["disc_wipe_request"]
      if value != self._request_value:
        if self._request_value in (1, 2) and self._request_since is not None:
          self.request_events.append({"value": self._request_value,
                                      "start_s": round(self._request_since, 2),
                                      "hold_s": round(now - self._request_since, 2)})
        if value in (1, 2):
          self._request_since = now
          self._last_request_start = now
        else:
          self._request_since = None
        self._request_value = value
    elif address == 0x135:
      active = decoded["disc_wiping_active"]
      if active != self._active:
        if active:
          self._active_since = now
        elif self._active_since is not None:
          delay = None
          if self._last_request_start is not None and self._last_request_start <= self._active_since:
            delay = round(self._active_since - self._last_request_start, 2)
          self.active_events.append({"start_s": round(self._active_since, 2),
                                     "duration_s": round(now - self._active_since, 2),
                                     "delay_from_request_s": delay})
          self._active_since = None
        self._active = active
    elif address == 0x145:
      pressure = decoded["master_cyl_pressure_bar_relative"]
      self.pressure_last = pressure
      self.pressure_min = pressure if self.pressure_min is None else min(self.pressure_min, pressure)
      self.pressure_max = pressure if self.pressure_max is None else max(self.pressure_max, pressure)

  def update(self):
    if not self.recording:
      return
    self._drain_can()
    now = self._clock()
    if now - self._last_speed_write >= 0.1:
      self._last_speed_write = now
      speed = self.speed_mph()
      self._speed_sum += speed
      self._speed_samples += 1
      self.max_speed_mph = max(self.max_speed_mph, speed)
      self._write({"type": "speed", "stage": self.STAGE_ID,
                   "speed_mph": round(speed, 3), "elapsed_s": round(self.elapsed_s(), 2)})

  def _drain_can(self):
    # Receive-only, same as the staged test. No publisher, ever.
    try:
      if self._can_sock is None:
        from openpilot.cereal import messaging
        self._can_sock = messaging.sub_sock("can", timeout=0)
      from openpilot.cereal import messaging
      for msg in messaging.drain_sock(self._can_sock):
        if msg.which() == "can":
          for frame in msg.can:
            self.record_frame(frame.src, frame.address, bytes(frame.dat))
    except Exception:
      self._can_sock = None

  def _finish(self, how: str):
    self.ended = self._clock()
    # Close out any request/active event still open at end of run.
    now = self.elapsed_s()
    if self._request_value in (1, 2) and self._request_since is not None:
      self.request_events.append({"value": self._request_value,
                                  "start_s": round(self._request_since, 2),
                                  "hold_s": round(now - self._request_since, 2),
                                  "still_open_at_end": True})
      self._request_since = None
    if self._active and self._active_since is not None:
      self.active_events.append({"start_s": round(self._active_since, 2),
                                 "duration_s": round(now - self._active_since, 2),
                                 "delay_from_request_s": None, "still_open_at_end": True})
      self._active_since = None
    self._write({"type": "stage_end", "stage": self.STAGE_ID, "how": how,
                 "seconds": round(now, 2), "frames": self.total_frames,
                 "max_speed_mph": round(self.max_speed_mph, 3)})
    self._write({"type": "summary", **self.summary()})
    if self._file:
      self._file.flush()
    self._close_file()

  def summary(self) -> dict:
    return {
      "run": self.STAGE_ID,
      "outcome": self.state,
      "duration_s": round(self.elapsed_s(), 1),
      "total_frames": self.total_frames,
      "max_speed_mph": round(self.max_speed_mph, 2),
      "mean_speed_mph": round(self._speed_sum / self._speed_samples, 2) if self._speed_samples else 0.0,
      "target_counts": {f"0x{a:03X}": self.counts[a] for a in TARGET_FRAMES},
      "present": [f"0x{a:03X}" for a in ALL_WATCHED if self.counts[a] > 0],
      "absent": [f"0x{a:03X}" for a in ALL_WATCHED if self.counts[a] == 0],
      "expected_absent_seen": [f"0x{a:03X}" for a in EXPECTED_ABSENT if self.counts[a] > 0],
      "markers": [{"elapsed_s": t, "marker": name, "speed_mph": speed} for t, name, speed in self.markers],
      "decoded_unity_layout_unproven": {
        "request_events": self.request_events,
        "wipe_active_events": self.active_events,
        "pressure_bar_relative_min": self.pressure_min,
        "pressure_bar_relative_max": self.pressure_max,
        "pressure_bar_relative_last": self.pressure_last,
      },
      "session_path": self.session_path,
    }

  def summary_lines(self) -> list[str]:
    s = self.summary()
    lines = [f"Disc-wipe passive log: {s['duration_s']:.0f} s, {s['total_frames']} frames, "
             f"max {s['max_speed_mph']} mph, mean {s['mean_speed_mph']} mph"]
    for addr in (0x208, 0x135, 0x145):
      count = self.counts[addr]
      lines.append(f"0x{addr:03X} {TARGET_FRAMES[addr]}: {'PRESENT x' + str(count) if count else 'absent'}")
    other = [f"0x{a:03X} x{self.counts[a]}" for a in TARGET_FRAMES if a not in (0x208, 0x135, 0x145)]
    lines.append("Other targets: " + ", ".join(other))
    if s["expected_absent_seen"]:
      lines.append("Expected-absent frames seen: " + ", ".join(s["expected_absent_seen"]))
    decoded = s["decoded_unity_layout_unproven"]
    lines.append(f"Decoded (Unity layout, unproven on this car): {len(decoded['request_events'])} wipe request event(s), "
                 f"{len(decoded['wipe_active_events'])} wipe-active event(s)")
    for event in decoded["request_events"]:
      kind = "light" if event["value"] == 1 else "strong"
      lines.append(f"  request {kind} at {event['start_s']} s, held {event['hold_s']} s")
    for event in decoded["wipe_active_events"]:
      lines.append(f"  wipe active at {event['start_s']} s for {event['duration_s']} s"
                   + (f", delay from request {event['delay_from_request_s']} s" if event["delay_from_request_s"] is not None else ""))
    if decoded["pressure_bar_relative_max"] is not None:
      lines.append(f"  pressure (relative bar): min {decoded['pressure_bar_relative_min']}, "
                   f"max {decoded['pressure_bar_relative_max']}, last {decoded['pressure_bar_relative_last']}")
    lines.append(f"Markers: {len(s['markers'])}")
    lines.append(f"Log file: {s['session_path']}")
    lines.append("Raw bytes are in the log; decoded values are a hypothesis to check offline.")
    return lines

  def _open_session(self):
    if self._file is not None:
      return
    os.makedirs(self._out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    self.session_path = os.path.join(self._out_dir, f"abs_sniff_discwipe_{stamp}.jsonl")
    self._file = open(self.session_path, "a", encoding="utf-8")
    self._write({"type": "session_start", "wall_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                 "listen_only": True, "run": self.STAGE_ID,
                 "target_frames": {f"0x{a:03X}": name for a, name in TARGET_FRAMES.items()},
                 "expected_absent": {f"0x{a:03X}": name for a, name in EXPECTED_ABSENT.items()}})

  def _write(self, record: dict):
    if self._file is None:
      return
    record = {"t_mono": round(self._clock(), 6), **record}
    self._file.write(json.dumps(record) + "\n")
    self._lines_since_flush += 1
    if self._lines_since_flush >= 500:
      self._lines_since_flush = 0
      self._file.flush()

  def _close_file(self):
    if self._file is not None:
      try:
        self._file.flush()
        self._file.close()
      except Exception:
        pass
      self._file = None
