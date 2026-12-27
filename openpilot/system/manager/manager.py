#!/usr/bin/env python3
import datetime
import os
import signal
import sys
import time
import traceback

from openpilot.cereal import log
import openpilot.cereal.messaging as messaging
from openpilot.common.utils import atomic_write
from openpilot.common.kept_settings import SettingsKeeper
from openpilot.common.params import Params, ParamKeyFlag
from openpilot.common.text_window import TextWindow
from openpilot.common.diag_state import append_log, diag_screen_running, write_diag_state
from openpilot.common.hardware import HARDWARE
from openpilot.system.manager.helpers import unblock_stdout, save_bootlog
from openpilot.system.manager.process import ensure_running
from openpilot.system.manager.process_config import managed_processes
from openpilot.system.updated import while_on
from openpilot.system.athena.registration import register, UNREGISTERED_DONGLE_ID
from openpilot.common.swaglog import cloudlog, add_file_handler
from openpilot.common.version import get_build_metadata, terms_version, training_version
from openpilot.common.hardware.hw import Paths


def _diag(step: str, phase: str = "manager", hint: str | None = None) -> None:
  """On-screen diagnostics step. Never raises (write_diag_state swallows
  its own errors); the screen is owned by the launch script's diag.py."""
  write_diag_state(phase, step, hint=hint)


def manager_init() -> None:
  _diag("Preparing settings")
  save_bootlog()

  build_metadata = get_build_metadata()

  params = Params()
  params.clear_all(ParamKeyFlag.CLEAR_ON_MANAGER_START)
  # A stale restart/shutdown request must never survive into a new boot:
  # if it did, the manager would reboot, the request would still be set,
  # and the device would loop on the logo. Clear explicitly, flag or not.
  for _k in ("DoReboot", "DoShutdown", "DoUninstall"):
    try:
      params.remove(_k)
    except Exception:
      pass
  params.clear_all(ParamKeyFlag.CLEAR_ON_ONROAD_TRANSITION)
  params.clear_all(ParamKeyFlag.CLEAR_ON_OFFROAD_TRANSITION)
  params.clear_all(ParamKeyFlag.CLEAR_ON_IGNITION_ON)
  if build_metadata.release_channel:
    params.clear_all(ParamKeyFlag.DEVELOPMENT_ONLY)

  if params.get_bool("RecordFrontLock"):
    params.put_bool("RecordFront", True, block=True)

  if params.get_bool("AlwaysOnDMLock"):
    params.put_bool("AlwaysOnDM", True, block=True)

  SettingsKeeper(params).start()  # after an older version ran

  # set unset params to their default value
  for k in params.all_keys():
    default_value = params.get_default_value(k)
    if default_value is not None and params.get(k) is None:
      params.put(k, default_value, block=True)

  # Create folders needed for msgq
  try:
    os.mkdir(Paths.shm_path())
  except FileExistsError:
    pass
  except PermissionError:
    print(f"WARNING: failed to make {Paths.shm_path()}")

  # set params
  serial = HARDWARE.get_serial()
  params.put("Version", build_metadata.openpilot.version, block=True)
  params.put("TermsVersion", terms_version, block=True)
  params.put("TrainingVersion", training_version, block=True)
  params.put("GitCommit", build_metadata.openpilot.git_commit, block=True)
  params.put("GitCommitDate", build_metadata.openpilot.git_commit_date, block=True)
  params.put("GitBranch", build_metadata.channel, block=True)
  params.put("GitRemote", build_metadata.openpilot.git_origin, block=True)
  params.put_bool("IsTestedBranch", build_metadata.tested_channel, block=True)
  params.put_bool("IsReleaseBranch", build_metadata.release_channel, block=True)
  params.put("HardwareSerial", serial, block=True)

  # NAP: Pre-AP recognition is explicit opt-in only (audit S1-1).
  # Guided setup sets NAPForcePreAP persistently after the driver confirms
  # this is a pre-AP car; manager must never force it on by default, or a
  # wrong car (e.g. HW1) would get pre-AP steering/stalk TX.
  # Guided setup stores the hardware choice persistently; the driving-stack
  # enable is clear-on-manager-start, so re-apply it only after calibration.
  params.put_bool("NAPPedalEnabled", params.get("NAPSetupPedalChoice") == "pedal" and params.get_bool("NAPPedalCalibDone"))

  # set dongle id
  _diag("Registering this device (first time needs internet)",
        hint="Wait. If this stays over 2 minutes, check the wireless internet connection.")
  # No second spinner window while the diagnostics screen owns the display.
  reg_res = register(show_spinner=not diag_screen_running())
  if reg_res:
    dongle_id = reg_res
  else:
    raise Exception(f"Registration failed for device {serial}")
  os.environ['DONGLE_ID'] = dongle_id  # Needed for swaglog
  os.environ['GIT_ORIGIN'] = build_metadata.openpilot.git_normalized_origin # Needed for swaglog
  os.environ['GIT_BRANCH'] = build_metadata.channel # Needed for swaglog
  os.environ['GIT_COMMIT'] = build_metadata.openpilot.git_commit # Needed for swaglog

  if not build_metadata.openpilot.is_dirty:
    os.environ['CLEAN'] = '1'

  # init logging
  cloudlog.bind_global(dongle_id=dongle_id,
                       version=build_metadata.openpilot.version,
                       origin=build_metadata.openpilot.git_normalized_origin,
                       branch=build_metadata.channel,
                       commit=build_metadata.openpilot.git_commit,
                       dirty=build_metadata.openpilot.is_dirty,
                       device=HARDWARE.get_device_type())

def manager_cleanup() -> None:
  # send signals to kill all procs
  for p in managed_processes.values():
    p.stop(block=False)

  # ensure all are killed
  for p in managed_processes.values():
    p.stop(block=True)

  cloudlog.info("everything is dead")


def manager_thread() -> None:
  cloudlog.bind(daemon="manager")
  cloudlog.info("manager start")
  cloudlog.info({"environ": os.environ})

  params = Params()
  keeper = SettingsKeeper(params)

  ignore: list[str] = []
  if params.get("DongleId") in (None, UNREGISTERED_DONGLE_ID):
    ignore += ["manage_athenad", "uploader"]
  if os.getenv("NOBOARD") is not None:
    ignore.append("pandad")
  ignore += [x for x in os.getenv("BLOCK", "").split(",") if len(x) > 0]

  sm = messaging.SubMaster(['deviceState', 'carParams', 'pandaStates', *while_on.SERVICES], poll='deviceState')
  pm = messaging.PubMaster(['managerState'])

  # Hand the screen to the main user interface: "done" makes diag.py
  # exit. Wait (bounded) for it to actually go before starting services,
  # so the main interface and the diagnostics screen never draw at once.
  # Trade-off, stated plainly: a few seconds of plain screen while the
  # main interface starts, instead of two windows fighting.
  _diag("Starting services - main screen next", phase="done")
  _wait_deadline = time.monotonic() + 3.0
  while diag_screen_running() and time.monotonic() < _wait_deadline:
    time.sleep(0.1)

  params.put_bool("IsOffroad", True, block=True)
  ensure_running(managed_processes.values(), False, params=params, CP=sm['carParams'], not_run=ignore)

  # Fully started once: this boot is good. Clear the launcher's boot-loop
  # counter so the next normal restart is not treated as a loop.
  try:
    os.remove("/data/.teslaopen_boot_count")
  except OSError:
    pass
  try:
    with open("/data/.teslaopen_manager_ready", "w") as _f:
      _f.write(str(time.time()))
  except OSError:
    pass

  started_prev = False
  ignition_prev = False

  while True:
    sm.update(1000)

    started = sm['deviceState'].started

    if started and not started_prev:
      params.clear_all(ParamKeyFlag.CLEAR_ON_ONROAD_TRANSITION)
    elif not started and started_prev:
      params.clear_all(ParamKeyFlag.CLEAR_ON_OFFROAD_TRANSITION)

    ignition = any(ps.ignitionLine or ps.ignitionCan for ps in sm['pandaStates'] if ps.pandaType != log.PandaState.PandaType.unknown)
    if ignition and not ignition_prev:
      params.clear_all(ParamKeyFlag.CLEAR_ON_IGNITION_ON)

    # update offroad state for services that don't subscribe to deviceState
    if started != started_prev:
      params.put_bool("IsOffroad", not started, block=True)

    started_prev = started
    ignition_prev = ignition

    if params.get_bool("UpdateWhileOn") and while_on.driving(sm):
      cloudlog.warning("the car moves: no updates any more")
      params.put_bool("UpdateWhileOn", False, block=True)

    # When a NAP script is running (e.g. pedal calibration), stop conflicting processes
    # so the script can access hardware directly without conflicts.
    nap_ignore = []
    if params.get_bool("NAPScriptRunning"):
      nap_ignore = ["pandad", "card", "controlsd", "selfdrived", "plannerd", "radard",
                     "calibrationd", "torqued", "locationd", "modeld", "dmonitoringmodeld", "updated"]

    ensure_running(managed_processes.values(), started, params=params, CP=sm['carParams'], not_run=ignore + nap_ignore)

    running = ' '.join("{}{}\u001b[0m".format("\u001b[32m" if p.proc.is_alive() else "\u001b[31m", p.name)
                       for p in managed_processes.values() if p.proc)
    print(running)
    cloudlog.debug(running)

    # send managerState
    msg = messaging.new_message('managerState', valid=True)
    msg.managerState.processes = [p.get_process_state_msg() for p in managed_processes.values()]
    pm.send('managerState', msg)

    # kick AGNOS power monitoring watchdog
    try:
      if sm.all_checks(['deviceState']):
        with atomic_write("/var/tmp/power_watchdog", "w", overwrite=True) as f:
          f.write(str(time.monotonic()))
    except Exception:
      pass

    keeper.update(time.monotonic())

    # Exit main loop when uninstall/shutdown/reboot is needed
    shutdown = False
    for param in ("DoUninstall", "DoShutdown", "DoReboot"):
      if params.get_bool(param):
        shutdown = True
        params.put("LastManagerExitReason", f"{param} {datetime.datetime.now()}", block=True)
        cloudlog.warning(f"Shutting down manager - {param} set")

    if shutdown:
      keeper.save()
      break


def main() -> int:
  manager_init()
  if os.getenv("PREPAREONLY") is not None:
    return 0

  # SystemExit on sigterm
  signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(1))

  crashed = False
  try:
    manager_thread()
  except Exception:
    # Before this, a manager-thread crash was swallowed here, cleanup
    # ran, exit code was 0, and the launch script slept forever behind
    # the boot logo. Now: failed screen + nonzero exit, and the launch
    # script restarts it (bounded, announced on screen) or stays failed.
    crashed = True
    traceback.print_exc()
    cloudlog.exception("crash")
  finally:
    manager_cleanup()

  params = Params()
  if params.get_bool("DoUninstall"):
    cloudlog.warning("uninstalling")
    HARDWARE.uninstall()
  elif params.get_bool("DoReboot"):
    cloudlog.warning("reboot")
    HARDWARE.reboot()
  elif params.get_bool("DoShutdown"):
    cloudlog.warning("shutdown")
    HARDWARE.shutdown()
  elif crashed:
    _diag("The software stopped while running", phase="failed")
    return 1
  return 0


if __name__ == "__main__":
  unblock_stdout()

  try:
    exit_code = main()
  except KeyboardInterrupt:
    print("got CTRL-C, exiting")
    exit_code = 0
  except Exception:
    add_file_handler(cloudlog)
    cloudlog.exception("Manager failed to start")

    try:
      managed_processes['ui'].stop()
    except Exception:
      pass

    # Plain words first, technical detail under them. With the
    # diagnostics screen up, it shows this (plus log tail + Reboot) and
    # the launch script announces the bounded restart; TextWindow would
    # block that restart waiting for a tap, so it is fallback only.
    error_lines = traceback.format_exc(-3).strip().splitlines()
    for _line in error_lines:
      append_log(f"manager failed to start: {_line}")
    _diag("The software failed to start", phase="failed",
          hint="Take a photo of this screen. It will restart by itself a few times; "
               "if it keeps failing, check wireless internet, then tap Reboot.")
    # detail after hint: write_diag_state keeps detail across same-phase
    # updates, so set the plain step first, then the technical line.
    write_diag_state("failed", "The software failed to start",
                     detail=error_lines[-1][:160] if error_lines else "")
    if not diag_screen_running():
      error = ("The software failed to start\n"
               "Take a photo of this screen, then tap Reboot.\n\n"
               + "\n".join(error_lines))
      with TextWindow(error) as t:
        t.wait_for_exit()

    raise

  # manual exit because we are forked
  sys.exit(exit_code)
