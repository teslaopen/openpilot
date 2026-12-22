#!/usr/bin/env python3
import sys
import os
import subprocess

# NOTE: Do NOT import anything here that needs be built (e.g. params)
from openpilot.common.basedir import BASEDIR
from openpilot.common.spinner import Spinner
from openpilot.common.text_window import TextWindow
from openpilot.common.diag_state import diag_screen_running, write_diag_state
from openpilot.common.hardware import HARDWARE, AGNOS

# --- Tesla Open installer debug mode (default on, TESLAOPEN_INSTALL_DEBUG=0 disables) ---
# The install slider is this scons build: progress % is nodes/TOTAL estimate, so
# 75-90% can sit for a long time on big files or a low-parallelism retry.
# Debug mode shows each file/step on screen and logs it with timestamps.
import time as _time
_INSTALL_DEBUG = os.environ.get("TESLAOPEN_INSTALL_DEBUG", "1") != "0"
_INSTALL_LOG = os.environ.get("TESLAOPEN_INSTALL_LOG", "/data/install-debug.log")
_install_t0 = _time.time()
_percent = 0.0
_pass = 1
_last_state_write = 0.0
_last_build_msg = "starting"
def _dbg(spinner, msg):
  global _last_state_write, _last_build_msg
  _last_build_msg = msg
  line = f"[{_time.strftime('%H:%M:%S')} +{_time.time()-_install_t0:.0f}s] {msg}"
  print(line, flush=True)
  if _INSTALL_DEBUG:
    try:
      with open(_INSTALL_LOG, "a") as f:
        f.write(line + "\n")
    except OSError:
      pass
    if spinner is not None:
      try:
        spinner.update(msg[:110])
      except Exception:
        pass
    # On-screen diagnostics state, throttled: scons can print hundreds of
    # lines a second and the state write fsyncs. Percent moves and the
    # 1-second tick are what the person at the car needs.
    now = _time.time()
    if now - _last_state_write >= 1.0:
      _last_state_write = now
      write_diag_state("build", "Building the software on the device",
                       percent=_percent,
                       detail=f"Pass {_pass} of 3 - {msg[:90]}")
# --- end installer debug ---


def build() -> None:
  global _percent, _pass
  # The diagnostics screen (started by the launch script) owns the
  # display when present; the old spinner is the fallback for PC/dev
  # runs where no diagnostics screen was started. Never both: two
  # raylib windows fighting is how you get a black screen.
  spinner = None if diag_screen_running() else Spinner()
  if spinner is not None:
    spinner.update_progress(0, 100)
  write_diag_state("build", "Building the software on the device", percent=0,
                   detail="Pass 1 of 3 - starting")
  # Heartbeat: even when scons is silent on one big file, the screen
  # keeps ticking elapsed/last-update and repeats the last step, so
  # working never looks like a frozen logo.
  import threading as _threading
  def _heartbeat():
    while True:
      _time.sleep(5)
      write_diag_state("build", "Building the software on the device",
                       percent=_percent,
                       detail=f"Pass {_pass} of 3 - {_last_build_msg[:90]}")
  _threading.Thread(target=_heartbeat, daemon=True).start()

  HARDWARE.set_power_save(False)
  if AGNOS:
    os.sched_setaffinity(0, range(8))  # ensure we can use the isolcpus cores

  # building with all cores can result in using too much memory, so retry serially
  compile_output: list[bytes] = []
  for _pass, parallelism in enumerate(([], ["-j4"], ["-j1"]), start=1):
    if _pass > 1:
      # Say so on screen: a retry restarting the percent looks exactly
      # like the 74-90% stall unless the pass number is shown.
      _percent = 0.0
      write_diag_state("build", "Building the software on the device", percent=0,
                       detail=f"Pass {_pass} of 3 - retrying with fewer parallel jobs (memory)")
    compile_output.clear()
    with subprocess.Popen(["scons", *parallelism], cwd=BASEDIR, env={**os.environ, "PWD": BASEDIR}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as scons:
      assert scons.stdout is not None

      # Read progress from stderr and update spinner
      while scons.poll() is None:
        try:
          line = scons.stdout.readline()
          if line is None:
            continue
          line = line.rstrip()

          prefix = b'progress: '
          if line.startswith(prefix):
            progress = float(line[len(prefix):])
            _percent = 100 * min(1., progress / 100.)
            if spinner is not None:
              spinner.update_progress(_percent, 100.)
            if _INSTALL_DEBUG:
              _dbg(spinner, f"building {progress:.0f}%")
          elif len(line):
            compile_output.append(line)
            _dbg(spinner, line.decode('utf8', 'replace'))
        except Exception:
          pass

      # Drain and close the pipe before retrying or returning.
      for line in scons.stdout.read().split(b'\n'):
        line = line.rstrip()
        if len(line):
          compile_output.append(line)

    if scons.returncode == 0:
      break

  os.sync()

  if scons.returncode != 0:
    # Build failed log errors
    error_s = b"\n".join(compile_output).decode('utf8', 'replace')

    if spinner is not None:
      spinner.close()
    # Failed state stays on the diagnostics screen (log tail + Reboot
    # button); the launch script keeps it up. TextWindow is only the
    # fallback when no diagnostics screen is running.
    last = error_s.strip().splitlines()[-1][:110] if error_s.strip() else "no compiler output"
    write_diag_state("failed", "Building the software failed", percent=_percent,
                     detail=last)
    if not os.getenv("CI") and not diag_screen_running():
      with TextWindow("openpilot failed to build\n \n" + error_s) as t:
        t.wait_for_exit()
    sys.exit(1)

  if spinner is not None:
    spinner.close()
  write_diag_state("manager", "Build finished - starting the software", percent=100)

if __name__ == "__main__":
  build()
