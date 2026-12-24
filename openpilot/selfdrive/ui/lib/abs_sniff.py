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
    # ESP_hillStartAssistActive: bits 0-1 of byte 0 (2-bit value);
    # ESP_espLampFlash: bit 7 (mask 0x80).
    return {"disc_wiping_active": bool(data[0] & 0x10),
            "abs_brake_event": bool(data[0] & 0x04),
            "brake_lamp": bool(data[0] & 0x08),
            "hill_start_assist": data[0] & 0x03,
            "esp_lamp_flash": bool(data[0] & 0x80)}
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


# ----- four ABS/stability pressure-event tests (2026-12-24) -----
# Evan: "have plenty of sloppy stuff to do traction control test on -
# will do that - build the test for all 4 events". Each event is its own
# gated sequence in the Developer tab: hill hold, traction control,
# diagnostic bleed sniff, true ABS stop. Same rules as the staged test:
# every stage starts only on an explicit user tap, the next stage stays
# locked until the user confirms the previous stage completed safely,
# abort never unlocks, "not safe" stops the sequence. Listen-only:
# no transmit code anywhere; the diagnostic test only records while a
# service tool does the work, and the ABS-stop test is driver braking.
# Decoded values use the Unity database layout, unproven on the April
# 2013 car; raw bytes are always logged as the truth.


@dataclass(frozen=True)
class EventStage:
  id: str
  title: str
  instruction: str
  short_title: str
  short_instruction: str
  markers: tuple  # ((marker_name, large_label, short_label), ...)
  ceiling_mph: float | None = None  # speed above this flags over-speed
  target_mph: float | None = None


@dataclass(frozen=True)
class EventSequence:
  id: str
  title: str
  short_title: str
  purpose: str
  safety_lines: tuple
  short_safety: str  # comma 4 safety screen, must fit 5 short lines
  stages: tuple
  file_prefix: str


EVENT_SEQUENCES = {
  "hill_hold": EventSequence(
    id="hill_hold",
    title="Hill hold event test",
    short_title="hill hold test",
    purpose=("Find out whether hill hold traps pressure you made with the pedal or builds its own, "
             "and how long it holds after you release the pedal."),
    safety_lines=(
      "Private slope only, clear ahead and clear behind. Nobody in the car's path.",
      "Seatbelts on. Passenger taps markers; driver only drives.",
      "Driver foot stays ready to brake instantly the whole time.",
      "Listen-only: this records messages. It never sends any.",
      "Each stage starts only on your tap, after the last was confirmed safe.",
      "Abort if the car rolls toward anything, warnings appear, or pedal feel is wrong.",
    ),
    stages=(
      EventStage("hill_uphill_drive", "Uphill in Drive: release and observe",
                 "Face uphill in Drive. Stop with the foot brake and hold still. Tap Start, then release "
                 "the pedal and keep your foot hovering over it. Passenger taps 'Pedal released' as you "
                 "release, then 'Car moved' or 'Hold ended' when it rolls or lets go. Foot back on brake, End stage.",
                 "uphill, Drive",
                 "uphill in Drive: stop, start, release pedal, foot hovering. mark released, then moved/ended.",
                 (("pedal_released", "Pedal released", "released"),
                  ("car_moved", "Car moved", "moved"),
                  ("hold_ended", "Hold ended", "hold ended"),
                  ("foot_back_on_brake", "Foot back on brake", "brake on")),
                 ceiling_mph=5.0),
      EventStage("hill_downhill_reverse", "Downhill in Reverse: release and observe",
                 "Only if the slope and space make this safe: face downhill, select Reverse, stop with the "
                 "foot brake. Tap Start, release the pedal, foot hovering. Passenger marks release, then "
                 "movement or hold end. Foot back on brake, End stage. If this stage is not safe here, "
                 "stop the test instead of forcing it — the uphill stages alone are a complete result.",
                 "downhill, Reverse",
                 "only if safe: downhill in Reverse, stop, start, release, mark moved/ended. skip by stopping test.",
                 (("pedal_released", "Pedal released", "released"),
                  ("car_moved", "Car moved", "moved"),
                  ("hold_ended", "Hold ended", "hold ended"),
                  ("foot_back_on_brake", "Foot back on brake", "brake on")),
                 ceiling_mph=5.0),
      EventStage("hill_uphill_long_wait", "Uphill again: wait through the timeout",
                 "Face uphill in Drive again. Stop, tap Start, release the pedal, foot hovering, and wait "
                 "well past the hold time from stage 1 — at least 10 seconds — marking when the car moves "
                 "or the hold ends. This measures the full timeout and whether pressure decays or is renewed.",
                 "uphill, long wait",
                 "uphill again: release and wait 10+ seconds through timeout. mark moved/ended.",
                 (("pedal_released", "Pedal released", "released"),
                  ("car_moved", "Car moved", "moved"),
                  ("hold_ended", "Hold ended", "hold ended"),
                  ("foot_back_on_brake", "Foot back on brake", "brake on")),
                 ceiling_mph=5.0),
    ),
    short_safety="private slope, clear ahead/behind, belts on, passenger taps, driver foot ready to brake instantly. listen-only, never sends. abort if it rolls toward anything or pedal feel is wrong.",
    file_prefix="abs_sniff_hillhold",
  ),
  "traction": EventSequence(
    id="traction",
    title="Traction control event test (sloppy surface)",
    short_title="traction test",
    purpose=("The stability unit braking a spinning wheel is unit-built pressure with no brake pedal. "
             "This logs what changes first: wheelspin, traction flag, pressure, torque reduction."),
    safety_lines=(
      "Closed private sloppy area only, long clear runoff, nobody outside near the car's path.",
      "Steering straight, seatbelts on. Passenger taps markers; driver only drives.",
      "Speed ceiling for every stage: 15 mph. Faster than that is flagged and means lift off.",
      "Listen-only: this records messages. It never sends any.",
      "Throttle stages get stronger only after the gentler stage was confirmed safe.",
      "Abort and lift off smoothly if the car yaws, slides sideways, or heads anywhere unexpected.",
    ),
    stages=(
      EventStage("traction_gentle", "Gentle throttle from stop",
                 "Stopped on the sloppy surface, steering straight. Tap Start, passenger marks 'Throttle on', "
                 "apply gentle throttle until the wheels spin or the car moves, mark 'Wheelspin' and "
                 "'Traction light seen' if it shows, then lift off smoothly and mark 'Throttle off'. End stage.",
                 "gentle throttle",
                 "stopped on slop, straight. gentle throttle to wheelspin, then lift off smoothly. max 15 mph.",
                 (("throttle_on", "Throttle on", "throttle on"),
                  ("wheelspin_started", "Wheelspin started", "spin start"),
                  ("traction_light_seen", "Traction light seen", "tc light"),
                  ("wheelspin_stopped", "Wheelspin stopped", "spin stop"),
                  ("throttle_off", "Throttle off", "throttle off"),
                  ("car_moved_sideways", "Car moved sideways", "sideways")),
                 ceiling_mph=15.0),
      EventStage("traction_moderate", "Moderate throttle from stop",
                 "Only because the gentle stage was safe: stopped, straight, tap Start, moderate throttle "
                 "for a clearer wheelspin/traction event, same markers, lift off smoothly well before "
                 "15 mph. If the car yaws or slides, lift off and Abort.",
                 "moderate throttle",
                 "moderate throttle to clear wheelspin, lift off well before 15 mph.",
                 (("throttle_on", "Throttle on", "throttle on"),
                  ("wheelspin_started", "Wheelspin started", "spin start"),
                  ("traction_light_seen", "Traction light seen", "tc light"),
                  ("wheelspin_stopped", "Wheelspin stopped", "spin stop"),
                  ("throttle_off", "Throttle off", "throttle off"),
                  ("car_moved_sideways", "Car moved sideways", "sideways")),
                 ceiling_mph=15.0),
      EventStage("traction_split_surface", "One wheel sloppy, one wheel firmer",
                 "Only if you can arrange it safely: one rear wheel on sloppy surface, the other on firmer "
                 "ground, steering straight, clear runoff. Gentle throttle only. This is the classic "
                 "one-wheel-braking traction event. Same markers; lift off smoothly; Abort on any yaw.",
                 "split surface",
                 "one rear wheel slop, one firm, gentle throttle only. abort on yaw. max 15 mph.",
                 (("throttle_on", "Throttle on", "throttle on"),
                  ("wheelspin_started", "Wheelspin started", "spin start"),
                  ("traction_light_seen", "Traction light seen", "tc light"),
                  ("wheelspin_stopped", "Wheelspin stopped", "spin stop"),
                  ("throttle_off", "Throttle off", "throttle off"),
                  ("car_moved_sideways", "Car moved sideways", "sideways")),
                 ceiling_mph=15.0),
    ),
    short_safety="closed sloppy area, clear runoff, nobody near path, steering straight, belts on, passenger taps. max 15 mph. listen-only, never sends. lift off + abort on yaw or sideways slide.",
    file_prefix="abs_sniff_traction",
  ),
  "diagnostic_bleed": EventSequence(
    id="diagnostic_bleed",
    title="Diagnostic bleed sniff (passive only)",
    short_title="bleed sniff",
    purpose=("Record car messages while Toolbox runs the stability-unit pump for bleeding. "
             "Toolbox uses a separate connector, so the comma logs at the same time; "
             "no breakout harness needed."),
    safety_lines=(
      "THIS TEST ONLY RECORDS. It does not run the pump and cannot bleed brakes.",
      "Toolbox: separate connector. Comma stays connected, logging passively. No breakout harness needed.",
      "Tesla service manual exactly, qualified person. Parked, supported if wheel removed; pressure bleeder + catch bottles.",
      "Unlock and routines by Toolbox only. Routine ~5 seconds, cannot stop once started. No configuration edits.",
      "Stiffness test only if Toolbox offers it for this car and the manual procedure applies.",
      "Do not drive until bleed complete and pedal firm. Stages start only on your tap after prior confirmed safe.",
    ),
    stages=(
      EventStage("bleed_baseline", "Baseline: parked, awake, Toolbox not yet connected",
                 "Car parked and awake, comma connected and logging, Toolbox not yet connected. Tap Start "
                 "and record about a minute of baseline. End stage. Frames that appear later but not "
                 "here are the interesting ones.",
                 "baseline parked",
                 "parked, comma logging, toolbox not connected. record 1 minute.",
                 (("baseline_note", "Note moment", "note"),),
                 ceiling_mph=0.5),
      EventStage("bleed_tool_connected", "Toolbox connected (separate connector)",
                 "Connect Toolbox on its separate connector per the manual; the comma stays connected "
                 "and keeps logging — no breakout harness needed. Tap Start before connecting if you "
                 "can, mark 'Toolbox connected', then mark 'Gateway unlocked' when Toolbox reports it. "
                 "This screen only records those moments.",
                 "tool connected",
                 "start, connect toolbox (own connector), comma logs. mark connected + unlocked.",
                 (("toolbox_connected", "Toolbox connected", "connected"),
                  ("gateway_unlocked", "Gateway unlocked", "unlocked")),
                 ceiling_mph=0.5),
      EventStage("bleed_routine_fl_rr", "Bleed routine: front-left / rear-right",
                 "Per the service manual only, pressure bleeder and catch bottles ready: start this stage, "
                 "mark 'Routine started' as Toolbox starts the front-left/rear-right bleed routine "
                 "(about 5 seconds, cannot be stopped once started), mark 'Routine stopped' when it "
                 "finishes. Follow the manual for bleed screws and fluid; this screen just listens.",
                 "routine FL/RR",
                 "manual procedure: mark routine started/stopped, front-left/rear-right.",
                 (("routine_started", "Routine started", "started"),
                  ("pump_heard", "Pump heard", "pump heard"),
                  ("routine_stopped", "Routine stopped", "stopped")),
                 ceiling_mph=0.5),
      EventStage("bleed_routine_fr_rl", "Bleed routine: front-right / rear-left",
                 "Per the service manual only, pressure bleeder and catch bottles ready: start this stage, "
                 "mark 'Routine started' as Toolbox starts the front-right/rear-left bleed routine "
                 "(about 5 seconds, cannot be stopped once started), mark 'Routine stopped' when it finishes.",
                 "routine FR/RL",
                 "manual procedure: mark routine started/stopped, front-right/rear-left.",
                 (("routine_started", "Routine started", "started"),
                  ("pump_heard", "Pump heard", "pump heard"),
                  ("routine_stopped", "Routine stopped", "stopped")),
                 ceiling_mph=0.5),
      EventStage("bleed_pedal_check", "Finish: pedal firm check",
                 "Complete the manual's finishing steps. Start this stage, do the pedal firmness check, "
                 "mark 'Pedal firm check done' only when the pedal is verified firm. Do not drive on a "
                 "soft pedal — if it is not firm, that is 'Not safe', and the car stays parked.",
                 "pedal firm check",
                 "finish per manual. mark only when pedal verified firm. soft pedal = not safe, do not drive.",
                 (("pedal_firm_check_done", "Pedal firm check done", "pedal firm"),),
                 ceiling_mph=0.5),
    ),
    short_safety="only records, never runs pump. toolbox separate connector, comma logs too, no harness needed. tesla manual exactly, qualified, parked, supported if wheels off. do not drive until pedal firm.",
    file_prefix="abs_sniff_bleed",
  ),
  "abs_stop": EventSequence(
    id="abs_stop",
    title="True ABS stop test (optional, highest caution)",
    short_title="true ABS stop",
    purpose=("The only test here intended to trigger real anti-lock modulation: firm braking on a "
             "wet or loose surface. Optional — stopping after any stage is a complete result."),
    safety_lines=(
      "Closed private area only, long clear runoff, uniform wet/loose surface, no obstacles or people.",
      "Seatbelts on everyone. Passenger belted taps markers, or start recording before moving.",
      "Tires and brakes known good. Abort the plan if the surface is patchy or the car pulls.",
      "Brake firmly and HOLD. Steer straight. Do not pump the pedal.",
      "Speeds build 10, then 15, then 20 mph, each locked until the last was confirmed safe.",
      "Listen-only: this records messages. It never sends any. Skipping this test entirely is fine.",
    ),
    stages=(
      EventStage("abs_stop_10mph", "10 mph firm brake to stop",
                 "Roll at about 10 mph on the wet/loose surface, steering straight. Passenger marks "
                 "'Brake pressed hard' as you brake firmly and hold to a full stop. Mark 'ABS felt' if "
                 "the pedal pulses or you hear it, then 'Stopped'.",
                 "10 mph firm stop",
                 "10 mph, brake firmly and hold, straight. mark hard brake, abs felt, stopped.",
                 (("brake_pressed_hard", "Brake pressed hard", "hard brake"),
                  ("abs_felt", "ABS felt (pulse/noise)", "abs felt"),
                  ("stopped", "Stopped", "stopped")),
                 ceiling_mph=12.0, target_mph=10.0),
      EventStage("abs_stop_15mph", "15 mph firm brake to stop",
                 "Only because 10 mph was safe and controlled: roll at about 15 mph, brake firmly and "
                 "hold to a full stop, same markers. If the car pulls or the surface feels patchy, "
                 "do not start this stage.",
                 "15 mph firm stop",
                 "15 mph firm stop, same markers. do not start if car pulled at 10.",
                 (("brake_pressed_hard", "Brake pressed hard", "hard brake"),
                  ("abs_felt", "ABS felt (pulse/noise)", "abs felt"),
                  ("stopped", "Stopped", "stopped")),
                 ceiling_mph=17.0, target_mph=15.0),
      EventStage("abs_stop_20mph", "20 mph firm brake to stop",
                 "Only because 15 mph was safe and controlled, with runoff to spare: roll at about 20 mph, "
                 "brake firmly and hold to a full stop, same markers. This is the fastest stage; "
                 "ending after 15 mph is a complete result.",
                 "20 mph firm stop",
                 "20 mph firm stop, same markers. ending after 15 is complete.",
                 (("brake_pressed_hard", "Brake pressed hard", "hard brake"),
                  ("abs_felt", "ABS felt (pulse/noise)", "abs felt"),
                  ("stopped", "Stopped", "stopped")),
                 ceiling_mph=22.0, target_mph=20.0),
    ),
    short_safety="optional, highest caution. closed area, long runoff, uniform wet/loose, belts on, tires/brakes good. brake firmly and hold, steer straight, do not pump. 10/15/20 gated.",
    file_prefix="abs_sniff_absstop",
  ),
}

EVENT_ORDER = ("hill_hold", "traction", "diagnostic_bleed", "abs_stop")


class AbsEventTest:
  """One gated event sequence (hill hold / traction / bleed / ABS stop).

  Same state machine as AbsSniffTest: safety -> ready -> recording ->
  confirm -> ready (next stage) ... -> done; abort -> ready (same
  stage); not safe -> stopped. Records raw frames plus decoded
  Unity-layout values (unproven on the 2013 car) for 0x208/0x135/0x145,
  markers with elapsed times, speed samples, over-speed flags against
  each stage ceiling. No transmit path exists in this class.
  """

  def __init__(self, sequence_id: str, speed_mph_fn=None, clock=time.monotonic, out_dir=None):
    if sequence_id not in EVENT_SEQUENCES:
      raise ValueError(f"unknown event sequence: {sequence_id}")
    self.sequence = EVENT_SEQUENCES[sequence_id]
    self._speed_fn = speed_mph_fn or (lambda: 0.0)
    self._clock = clock
    self._out_dir = out_dir or default_out_dir()
    self._can_sock = None
    self._file = None
    self._lines_since_flush = 0
    self._last_speed_write = 0.0
    self.reset()

  def reset(self):
    self._close_file()
    self.state = "safety"
    self.stage_index = 0
    self.results = [StageResult(s.id) for s in self.sequence.stages]
    self.counts = {addr: 0 for addr in ALL_WATCHED}
    self.stage_counts = [{addr: 0 for addr in ALL_WATCHED} for _ in self.sequence.stages]
    self.stage_frame_ids = [set() for _ in self.sequence.stages]
    self.total_frames = 0
    self.session_path = None
    self.session_started = None
    self.stage_started = None
    self.note = ""
    self.markers = []  # (stage_id, elapsed_in_stage_s, name, speed_mph)
    # decoded tracking (Unity layout, unproven on this car)
    self.pressure_min = None
    self.pressure_max = None
    self.pressure_last = None
    self._flag_state = {}
    self.flag_events = []  # {flag, stage, start_s (session), duration_s}
    self._flag_since = {}

  @property
  def stage(self) -> EventStage:
    stages = self.sequence.stages
    return stages[min(self.stage_index, len(stages) - 1)]

  @property
  def recording(self) -> bool:
    return self.state == "recording"

  def stage_status(self, index: int) -> str:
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
    ceiling = self.stage.ceiling_mph
    if ceiling is None:
      return "in band"
    return "too fast" if self.speed_mph() > ceiling else "in band"

  def elapsed_s(self) -> float:
    if self.stage_started is None:
      return 0.0
    if self.recording:
      return self._clock() - self.stage_started
    return self.results[self.stage_index].seconds if self.stage_index < len(self.sequence.stages) else 0.0

  def session_elapsed_s(self) -> float:
    return self._clock() - self.session_started if self.session_started else 0.0

  # ----- user actions -----
  def accept_safety(self) -> bool:
    if self.state != "safety":
      return False
    self.state = "ready"
    self.note = "Stage 1 is unlocked. Nothing records until you tap Start."
    return True

  def start_stage(self, index: int | None = None) -> bool:
    if self.state != "ready":
      return False
    if index is not None and index != self.stage_index:
      return False
    if self.stage_index >= len(self.sequence.stages):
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
    self.stage_counts[self.stage_index] = {addr: 0 for addr in ALL_WATCHED}
    self.stage_frame_ids[self.stage_index] = set()
    self.note = f"Recording: {self.stage.title}"
    self._write({"type": "stage_start", "sequence": self.sequence.id, "stage": self.stage.id,
                 "title": self.stage.title, "target_mph": self.stage.target_mph,
                 "ceiling_mph": self.stage.ceiling_mph})
    return True

  def end_stage(self) -> bool:
    if not self.recording:
      return False
    self._finish_stage("ended")
    self.state = "confirm"
    self.note = "Stage ended. Was it completed safely?"
    return True

  def abort(self) -> bool:
    if not self.recording:
      return False
    self._finish_stage("aborted")
    self.results[self.stage_index].outcome = "aborted"
    self.state = "ready"
    self.note = "Aborted. Next stage stays locked. Retry this stage when ready."
    return True

  def confirm_safe(self) -> bool:
    if self.state != "confirm":
      return False
    self.results[self.stage_index].outcome = "completed safely"
    self._write({"type": "stage_confirmed_safe", "sequence": self.sequence.id, "stage": self.stage.id})
    self.stage_index += 1
    if self.stage_index >= len(self.sequence.stages):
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
    self._write({"type": "stage_not_safe", "sequence": self.sequence.id, "stage": self.stage.id})
    self.state = "stopped"
    self.note = "Test stopped. Nothing further is unlocked."
    self._write_summary()
    self._close_file()
    return True

  def restart(self):
    self._write({"type": "session_restarted", "sequence": self.sequence.id})
    self.reset()

  def close(self):
    if self.recording:
      self.abort()
    self._write_summary()
    self._close_file()

  def marker(self, name: str) -> bool:
    if not self.recording:
      return False
    entry = (self.stage.id, round(self.elapsed_s(), 2), name, round(self.speed_mph(), 3))
    self.markers.append(entry)
    self._write({"type": "marker", "sequence": self.sequence.id, "stage": entry[0],
                 "marker": name, "elapsed_in_stage_s": entry[1],
                 "session_elapsed_s": round(self.session_elapsed_s(), 2), "speed_mph": entry[3]})
    return True

  # ----- recording -----
  def record_frame(self, bus: int, address: int, data: bytes):
    if not self.recording:
      return
    speed = self.speed_mph()
    ceiling = self.stage.ceiling_mph
    over = ceiling is not None and speed > ceiling
    result = self.results[self.stage_index]
    result.frames += 1
    result.max_speed_mph = max(result.max_speed_mph, speed)
    if over:
      result.over_speed_frames += 1
    self.total_frames += 1
    if address in self.counts:
      self.counts[address] += 1
      self.stage_counts[self.stage_index][address] += 1
    self.stage_frame_ids[self.stage_index].add(address)
    decoded = decode_disc_wipe_frame(address, data)
    if decoded is not None:
      self._track_decoded(address, decoded)
    record = {"type": "frame", "sequence": self.sequence.id, "stage": self.stage.id,
              "bus": bus, "id": f"0x{address:03X}", "len": len(data), "data": data.hex(),
              "speed_mph": round(speed, 3), "over_speed": over,
              "elapsed_in_stage_s": round(self.elapsed_s(), 3)}
    if decoded is not None:
      record["decoded_unity_layout_unproven"] = decoded
    self._write(record)

  def _track_decoded(self, address: int, decoded: dict):
    now = self.session_elapsed_s()
    if address == 0x145:
      pressure = decoded["master_cyl_pressure_bar_relative"]
      self.pressure_last = pressure
      self.pressure_min = pressure if self.pressure_min is None else min(self.pressure_min, pressure)
      self.pressure_max = pressure if self.pressure_max is None else max(self.pressure_max, pressure)
    if address == 0x135:
      for flag in ("abs_brake_event", "brake_lamp", "disc_wiping_active", "esp_lamp_flash"):
        value = bool(decoded.get(flag))
        if self._flag_state.get(flag) != value:
          if value:
            self._flag_since[flag] = (now, self.stage.id)
          elif flag in self._flag_since:
            start, stage_id = self._flag_since.pop(flag)
            self.flag_events.append({"flag": flag, "stage": stage_id,
                                     "start_session_s": round(start, 2),
                                     "duration_s": round(now - start, 2)})
          self._flag_state[flag] = value
      hill = decoded.get("hill_start_assist")
      if self._flag_state.get("hill_start_assist") != hill:
        if hill:
          self._flag_since["hill_start_assist"] = (now, self.stage.id)
        elif "hill_start_assist" in self._flag_since:
          start, stage_id = self._flag_since.pop("hill_start_assist")
          self.flag_events.append({"flag": "hill_start_assist", "stage": stage_id,
                                   "start_session_s": round(start, 2),
                                   "duration_s": round(now - start, 2)})
        self._flag_state["hill_start_assist"] = hill

  def update(self):
    if not self.recording:
      return
    self._drain_can()
    now = self._clock()
    if now - self._last_speed_write >= 0.1:
      self._last_speed_write = now
      self._write({"type": "speed", "sequence": self.sequence.id, "stage": self.stage.id,
                   "speed_mph": round(self.speed_mph(), 3), "speed_state": self.speed_state(),
                   "elapsed_in_stage_s": round(self.elapsed_s(), 2)})

  def _drain_can(self):
    # Receive-only. No publisher is created, ever.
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

  # ----- derived measurements for the summary -----
  def marker_intervals(self) -> list:
    """Named marker-to-marker durations the event designs call for."""
    wanted = {
      "hill_hold": (("pedal_released", "car_moved"), ("pedal_released", "hold_ended"),
                    ("pedal_released", "foot_back_on_brake")),
      "traction": (("throttle_on", "wheelspin_started"), ("wheelspin_started", "wheelspin_stopped"),
                   ("throttle_on", "throttle_off")),
      "diagnostic_bleed": (("routine_started", "routine_stopped"),),
      "abs_stop": (("brake_pressed_hard", "stopped"), ("brake_pressed_hard", "abs_felt")),
    }.get(self.sequence.id, ())
    intervals = []
    by_stage = {}
    for stage_id, elapsed, name, _speed in self.markers:
      by_stage.setdefault(stage_id, {}).setdefault(name, elapsed)
    for stage_id, marks in by_stage.items():
      for start_name, end_name in wanted:
        if start_name in marks and end_name in marks and marks[end_name] >= marks[start_name]:
          intervals.append({"stage": stage_id, "from": start_name, "to": end_name,
                            "seconds": round(marks[end_name] - marks[start_name], 2)})
    return intervals

  def frames_only_in_later_stages(self) -> dict:
    """Frame IDs seen in a stage but not in stage 1 (baseline comparison,
    built for the diagnostic bleed sniff; reported for every sequence)."""
    if not self.stage_frame_ids:
      return {}
    baseline = self.stage_frame_ids[0]
    out = {}
    for stage, ids in zip(self.sequence.stages[1:], self.stage_frame_ids[1:]):
      new_ids = sorted(ids - baseline)
      if new_ids:
        out[stage.id] = [f"0x{a:03X}" for a in new_ids]
    return out

  def summary(self) -> dict:
    return {
      "sequence": self.sequence.id,
      "stages": [{"stage": r.stage_id, "outcome": r.outcome, "frames": r.frames,
                  "over_speed_frames": r.over_speed_frames,
                  "max_speed_mph": round(r.max_speed_mph, 2),
                  "seconds": round(r.seconds, 1),
                  "target_counts": {f"0x{a:03X}": self.stage_counts[i][a] for a in TARGET_FRAMES}}
                 for i, r in enumerate(self.results)],
      "total_frames": self.total_frames,
      "target_counts": {f"0x{a:03X}": self.counts[a] for a in TARGET_FRAMES},
      "present": [f"0x{a:03X}" for a in ALL_WATCHED if self.counts[a] > 0],
      "absent": [f"0x{a:03X}" for a in ALL_WATCHED if self.counts[a] == 0],
      "expected_absent_seen": [f"0x{a:03X}" for a in EXPECTED_ABSENT if self.counts[a] > 0],
      "markers": [{"stage": s, "elapsed_in_stage_s": t, "marker": name, "speed_mph": speed}
                  for s, t, name, speed in self.markers],
      "marker_intervals": self.marker_intervals(),
      "frames_not_in_first_stage": self.frames_only_in_later_stages(),
      "decoded_unity_layout_unproven": {
        "flag_events": self.flag_events,
        "pressure_bar_relative_min": self.pressure_min,
        "pressure_bar_relative_max": self.pressure_max,
        "pressure_bar_relative_last": self.pressure_last,
      },
      "session_path": self.session_path,
      "session_seconds": round(self.session_elapsed_s(), 1),
    }

  def summary_lines(self) -> list[str]:
    s = self.summary()
    lines = [f"{self.sequence.title}: {s['total_frames']} frames, session {s['session_seconds']:.0f} s"]
    for r in s["stages"]:
      lines.append(f"{r['stage']}: {r['outcome']}, {r['frames']} frames, max {r['max_speed_mph']} mph"
                   + (f", {r['over_speed_frames']} over-speed" if r["over_speed_frames"] else ""))
    for interval in s["marker_intervals"]:
      lines.append(f"  {interval['stage']}: {interval['from']} -> {interval['to']} = {interval['seconds']} s")
    for addr, name in ALL_WATCHED.items():
      count = self.counts[addr]
      tag = "EXPECTED ABSENT" if addr in EXPECTED_ABSENT else "target"
      lines.append(f"0x{addr:03X} {name} [{tag}]: {'PRESENT x' + str(count) if count else 'absent'}")
    if s["expected_absent_seen"]:
      lines.append("Expected-absent frames seen: " + ", ".join(s["expected_absent_seen"]) +
                   " — check car equipment/firmware before interpreting.")
    for stage_id, ids in s["frames_not_in_first_stage"].items():
      lines.append(f"Frames in {stage_id} not seen in first stage: {', '.join(ids[:24])}"
                   + (" ..." if len(ids) > 24 else ""))
    decoded = s["decoded_unity_layout_unproven"]
    if decoded["flag_events"]:
      lines.append("Decoded flag events (Unity layout, unproven on this car):")
      for event in decoded["flag_events"]:
        lines.append(f"  {event['flag']} in {event['stage']} for {event['duration_s']} s")
    if decoded["pressure_bar_relative_max"] is not None:
      lines.append(f"Pressure (relative bar, unproven layout): min {decoded['pressure_bar_relative_min']}, "
                   f"max {decoded['pressure_bar_relative_max']}, last {decoded['pressure_bar_relative_last']}")
    lines.append(f"Log file: {s['session_path']}")
    lines.append("Send the log file for analysis. Raw bytes are the truth; decoded values are a hypothesis.")
    return lines

  # ----- file -----
  def _open_session(self):
    if self._file is not None:
      return
    os.makedirs(self._out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    self.session_path = os.path.join(self._out_dir, f"{self.sequence.file_prefix}_{stamp}.jsonl")
    self._file = open(self.session_path, "a", encoding="utf-8")
    self.session_started = self._clock()
    self._write({"type": "session_start", "wall_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                 "listen_only": True, "sequence": self.sequence.id, "title": self.sequence.title,
                 "target_frames": {f"0x{a:03X}": name for a, name in TARGET_FRAMES.items()},
                 "expected_absent": {f"0x{a:03X}": name for a, name in EXPECTED_ABSENT.items()},
                 "stages": [s.id for s in self.sequence.stages]})

  def _finish_stage(self, how: str):
    result = self.results[self.stage_index]
    result.seconds = self._clock() - self.stage_started if self.stage_started else 0.0
    self._write({"type": "stage_end", "sequence": self.sequence.id, "stage": self.stage.id,
                 "how": how, "seconds": round(result.seconds, 2), "frames": result.frames,
                 "over_speed_frames": result.over_speed_frames,
                 "max_speed_mph": round(result.max_speed_mph, 3)})
    if self._file:
      self._file.flush()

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
