#!/usr/bin/env python3
import sys
import os
import subprocess

# NOTE: Do NOT import anything here that needs be built (e.g. params)
from openpilot.common.basedir import BASEDIR
from openpilot.common.spinner import Spinner
from openpilot.common.text_window import TextWindow
from openpilot.common.hardware import HARDWARE, AGNOS

# --- Tesla Open installer debug mode (default on, TESLAOPEN_INSTALL_DEBUG=0 disables) ---
# The install slider is this scons build: progress % is nodes/TOTAL estimate, so
# 75-90% can sit for a long time on big files or a low-parallelism retry.
# Debug mode shows each file/step on screen and logs it with timestamps.
import time as _time
_INSTALL_DEBUG = os.environ.get("TESLAOPEN_INSTALL_DEBUG", "1") != "0"
_INSTALL_LOG = os.environ.get("TESLAOPEN_INSTALL_LOG", "/data/install-debug.log")
_install_t0 = _time.time()
def _dbg(spinner, msg):
  line = f"[{_time.strftime('%H:%M:%S')} +{_time.time()-_install_t0:.0f}s] {msg}"
  print(line, flush=True)
  if _INSTALL_DEBUG:
    try:
      with open(_INSTALL_LOG, "a") as f:
        f.write(line + "\n")
    except OSError:
      pass
    try:
      spinner.update(msg[:110])
    except Exception:
      pass
# --- end installer debug ---


def build() -> None:
  spinner = Spinner()
  spinner.update_progress(0, 100)

  HARDWARE.set_power_save(False)
  if AGNOS:
    os.sched_setaffinity(0, range(8))  # ensure we can use the isolcpus cores

  # building with all cores can result in using too much memory, so retry serially
  compile_output: list[bytes] = []
  for parallelism in ([], ["-j4"], ["-j1"]):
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
            spinner.update_progress(100 * min(1., progress / 100.), 100.)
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

    # Show TextWindow
    spinner.close()
    if not os.getenv("CI"):
      with TextWindow("openpilot failed to build\n \n" + error_s) as t:
        t.wait_for_exit()
    sys.exit(1)

if __name__ == "__main__":
  build()
