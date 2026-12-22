#!/usr/bin/env python3
import os
import subprocess
from pathlib import Path

# NOTE: Do NOT import anything here that needs be built (e.g. params)
from openpilot.common.basedir import BASEDIR
from openpilot.common.spinner import Spinner
from openpilot.common.text_window import TextWindow
from openpilot.common.diag_state import diag_screen_running, write_diag_state
from openpilot.common.swaglog import cloudlog, add_file_handler
from openpilot.system.hardware import HARDWARE, AGNOS
from openpilot.system.version import get_build_metadata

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
    # On-screen diagnostics state, throttled (state write fsyncs).
    now = _time.time()
    if now - _last_state_write >= 1.0:
      _last_state_write = now
      write_diag_state("build", "Building the software on the device",
                       percent=_percent,
                       detail=f"Pass {_pass} of 3 - {msg[:90]}")
# --- end installer debug ---


MAX_CACHE_SIZE = 4e9 if "CI" in os.environ else 2e9
CACHE_DIR = Path("/data/scons_cache" if AGNOS else "/tmp/scons_cache")

TOTAL_SCONS_NODES = 2705
MAX_BUILD_PROGRESS = 100

def build(spinner: Spinner, dirty: bool = False, minimal: bool = False) -> None:
  env = os.environ.copy()
  env['SCONS_PROGRESS'] = "1"
  nproc = os.cpu_count()
  if nproc is None:
    nproc = 2

  extra_args = ["--minimal"] if minimal else []

  if AGNOS:
    HARDWARE.set_power_save(False)
    os.sched_setaffinity(0, range(8))  # ensure we can use the isolcpus cores

  # building with all cores can result in using too
  # much memory, so retry with less parallelism
  compile_output: list[bytes] = []
  global _percent, _pass
  write_diag_state("build", "Building the software on the device", percent=0,
                   detail="Pass 1 of 3 - starting")
  # Heartbeat: even when scons is silent on one big file, the screen
  # keeps ticking elapsed/last-update and repeats the last step.
  import threading as _threading
  def _heartbeat():
    while True:
      _time.sleep(5)
      write_diag_state("build", "Building the software on the device",
                       percent=_percent,
                       detail=f"Pass {_pass} of 3 - {_last_build_msg[:90]}")
  _threading.Thread(target=_heartbeat, daemon=True).start()
  for _pass, n in enumerate((nproc, nproc/2, 1), start=1):
    if _pass > 1:
      _percent = 0.0
      write_diag_state("build", "Building the software on the device", percent=0,
                       detail=f"Pass {_pass} of 3 - retrying with fewer parallel jobs (memory)")
    compile_output.clear()
    scons: subprocess.Popen = subprocess.Popen(["scons", f"-j{int(n)}", "--cache-populate", *extra_args], cwd=BASEDIR, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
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
          i = int(line[len(prefix):])
          _percent = MAX_BUILD_PROGRESS * min(1., i / TOTAL_SCONS_NODES)
          if spinner is not None:
            spinner.update_progress(_percent, 100.)
          if _INSTALL_DEBUG and i % 25 == 0:
            _dbg(spinner, f"building {i}/{TOTAL_SCONS_NODES} ({100*i//max(1,TOTAL_SCONS_NODES)}%)")
        elif len(line):
          compile_output.append(line)
          _dbg(spinner, line.decode('utf8', 'replace'))
      except Exception:
        pass

    if scons.returncode == 0:
      break

  if scons.returncode != 0:
    # Read remaining output
    if scons.stdout is not None:
      compile_output += scons.stdout.read().split(b'\n')

    # Build failed log errors
    error_s = b"\n".join(compile_output).decode('utf8', 'replace')
    add_file_handler(cloudlog)
    cloudlog.error("scons build failed\n" + error_s)

    if spinner is not None:
      spinner.close()
    # Failed state stays on the diagnostics screen (log tail + Reboot
    # button); TextWindow is fallback only when no screen is running.
    last = error_s.strip().splitlines()[-1][:110] if error_s.strip() else "no compiler output"
    write_diag_state("failed", "Building the software failed", percent=_percent,
                     detail=last)
    if not os.getenv("CI") and not diag_screen_running():
      with TextWindow("openpilot failed to build\n \n" + error_s) as t:
        t.wait_for_exit()
    exit(1)

  # enforce max cache size
  cache_files = [f for f in CACHE_DIR.rglob('*') if f.is_file()]
  cache_files.sort(key=lambda f: f.stat().st_mtime)
  cache_size = sum(f.stat().st_size for f in cache_files)
  for f in cache_files:
    if cache_size < MAX_CACHE_SIZE:
      break
    cache_size -= f.stat().st_size
    f.unlink()
  write_diag_state("manager", "Build finished - starting the software", percent=100)


if __name__ == "__main__":
  # Diagnostics screen owns the display when present; spinner is the
  # fallback for PC/dev runs. Never both windows at once.
  spinner = None if diag_screen_running() else Spinner()
  if spinner is not None:
    spinner.update_progress(0, 100)
  build_metadata = get_build_metadata()
  build(spinner, build_metadata.openpilot.is_dirty, minimal = AGNOS)
