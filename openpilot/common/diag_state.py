#!/usr/bin/env python3
"""Tesla Open on-screen diagnostics state (install / first boot / startup).

Why this exists: during install and boot the only screen the repo controls
is whatever it draws itself. Echoing to stdout in launch_chffrplus.sh goes
to a tmux pane nobody can see, and /data/install-debug.log needs SSH.
So every repo-controlled phase writes a tiny JSON state file, and
openpilot/system/ui/diag.py (started first thing by the launch script)
renders it: step name, percent when known, elapsed time, time since the
last update, the last log lines, and plain words for what to do.

Stdlib only, on purpose: this must import and run before the scons build
exists (same rule as build.py: nothing here may need building).

State file: /data/diag-state.json (override TESLAOPEN_DIAG_STATE).
Log file:   /data/install-debug.log (override TESLAOPEN_INSTALL_LOG).

Shell use (launch_chffrplus.sh):
  python3 openpilot/common/diag_state.py --phase build --step "Building" \
      --percent 79 --detail "scons pass 1" --hint "Wait - do not unplug."
Python use:
  from openpilot.common.diag_state import write_diag_state
  write_diag_state(phase="manager", step="Starting manager")
"""
import argparse
import json
import os
import sys
import time

STATE_PATH = os.environ.get("TESLAOPEN_DIAG_STATE", "/data/diag-state.json")
LOG_PATH = os.environ.get("TESLAOPEN_INSTALL_LOG", "/data/install-debug.log")
PID_PATH = os.environ.get("TESLAOPEN_DIAG_PID", "/data/diag-screen.pid")

# Plain-language default "what to do" per phase. Callers may override.
# No acronyms without words: the person reading this is standing at a car.
DEFAULT_HINTS = {
  "launch": "Wait. Do not unplug power.",
  "agnos": "Updating the device operating system. Wait, keep power connected. It may reboot by itself.",
  "overlay": "Installing a downloaded update. Wait. Do not unplug power.",
  "build": "Building the software on the device. This can take several minutes. Wait, keep power connected.",
  "manager": "Starting the driving software. Wait a moment.",
  "restarting": "It stopped and is restarting by itself. Wait.",
  "failed": "Take a photo of this screen, then tap Reboot. If it comes back, send the photo for help.",
  "done": "",
}

# A phase with no state update for this long is shown amber, then red.
# The screen keeps ticking either way, so "stuck" is never a guess.
STALE_AMBER_S = 120
STALE_RED_S = 600


def format_elapsed(seconds: float) -> str:
  seconds = max(0, int(seconds))
  if seconds < 60:
    return f"{seconds}s"
  minutes, sec = divmod(seconds, 60)
  if minutes < 60:
    return f"{minutes}m {sec:02d}s"
  hours, minutes = divmod(minutes, 60)
  if hours < 48:
    return f"{hours}h {minutes:02d}m"
  days, hours = divmod(hours, 24)
  return f"{days}d {hours}h"


def stale_level(age_s: float) -> str:
  """'ok' | 'amber' | 'red' for time since the last state update."""
  if age_s >= STALE_RED_S:
    return "red"
  if age_s >= STALE_AMBER_S:
    return "amber"
  return "ok"


def read_diag_state(path: str = STATE_PATH) -> dict | None:
  try:
    with open(path) as f:
      state = json.load(f)
    return state if isinstance(state, dict) else None
  except (OSError, ValueError):
    return None


def write_diag_state(phase: str, step: str, percent: float | None = None,
                     detail: str = "", hint: str | None = None,
                     path: str = STATE_PATH, now: float | None = None) -> dict:
  """Atomically replace the state file. Never raises: diagnostics must
  not be able to break install/boot."""
  now = time.time() if now is None else now
  prev = read_diag_state(path) or {}
  # A same-phase step update with no percent/detail (install_step,
  # status_write's log line) must not wipe build progress off screen.
  if percent is None and prev.get("phase") == phase:
    percent = prev.get("percent")
    if not detail:
      detail = prev.get("detail", "")
  # Keep the original start time across updates within one boot attempt,
  # so elapsed means "since this started", not "since last step".
  started = prev.get("started_at") if prev.get("phase") != "done" else None
  # A state file left by an earlier boot, or a clock jump (network time
  # sync mid-install), must not poison elapsed/stale: if the previous
  # update is over an hour old or timestamps are in the future, this is
  # a new attempt and the clock starts now.
  prev_updated = prev.get("updated_at")
  if not isinstance(prev_updated, (int, float)) or now - prev_updated > 3600 or prev_updated > now + 60:
    started = None
  if isinstance(started, (int, float)) and (started > now + 60 or now - started > 86400):
    started = None
  state = {
    "phase": phase,
    "step": step,
    "percent": None if percent is None else max(0.0, min(100.0, float(percent))),
    "detail": detail,
    "hint": DEFAULT_HINTS.get(phase, "") if hint is None else hint,
    "started_at": started if isinstance(started, (int, float)) else now,
    "updated_at": now,
  }
  try:
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w") as f:
      json.dump(state, f)
      f.flush()
      os.fsync(f.fileno())
    os.replace(tmp, path)
  except OSError:
    pass
  return state


def append_log(line: str, path: str = LOG_PATH) -> None:
  try:
    with open(path, "a") as f:
      f.write(f"[{time.strftime('%H:%M:%S')}] {line}\n")
  except OSError:
    pass


def last_log_lines(count: int, path: str = LOG_PATH) -> list[str]:
  try:
    with open(path, errors="replace") as f:
      lines = [ln.rstrip() for ln in f if ln.strip()]
    return lines[-count:]
  except OSError:
    return []


def reboot_button_rect(big: bool) -> tuple[float, float, float, float]:
  """Reboot button rectangle (x, y, width, height) for each screen.

  Single source of truth: diag.py draws exactly this rectangle and the
  touch test uses exactly this rectangle, so what you see is what you
  tap. Large screen 2160x1080 (comma 3X), small 536x240 (comma 4).
  """
  if big:
    w, h, margin = 2160, 1080, 72
    bw, bh = 420, 140
  else:
    w, h, margin = 536, 240, 16
    bw, bh = 180, 56
  return (w - margin - bw, h - margin * 0.45 - bh, bw, bh)


def point_in_reboot_button(x: float, y: float, big: bool, pad: float | None = None) -> bool:
  """True if a touch point is on the Reboot button (with finger padding)."""
  bx, by, bw, bh = reboot_button_rect(big)
  if pad is None:
    pad = 40 if big else 16
  return bx - pad <= x <= bx + bw + pad and by - pad <= y <= by + bh + pad


def diag_screen_running(pid_path: str = PID_PATH) -> bool:
  try:
    with open(pid_path) as f:
      pid = int(f.read().strip())
    os.kill(pid, 0)
    return True
  except (OSError, ValueError):
    return False


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description="Write Tesla Open diagnostics screen state")
  parser.add_argument("--phase", required=True)
  parser.add_argument("--step", required=True)
  parser.add_argument("--percent", type=float, default=None)
  parser.add_argument("--detail", default="")
  parser.add_argument("--hint", default=None)
  parser.add_argument("--log", action="store_true", help="also append step to the install log")
  args = parser.parse_args(argv)
  write_diag_state(args.phase, args.step, percent=args.percent, detail=args.detail, hint=args.hint)
  if args.log:
    append_log(args.step)
  return 0


if __name__ == "__main__":
  sys.exit(main())
