#!/usr/bin/env bash

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null && pwd )"

source "$DIR/launch_env.sh"

# Tesla Open diagnostics: plain step names + timestamps, ON SCREEN + log.
# Why nobody saw this before: install_step only echoed to stdout, which
# goes to a tmux pane the device screen never shows. The steps were in
# /data/install-debug.log (SSH only) and nowhere else. Now every step
# also writes /data/diag-state.json, rendered by system/ui/diag.py, the
# first screen the repo draws. Disable screen: TESLAOPEN_DIAG_SCREEN=0.
# Disable with TESLAOPEN_INSTALL_DEBUG=0. Log: /data/install-debug.log
DIAG_PHASE=launch
diag_state() {
  PYTHONPATH="$DIR" python3 "$DIR/openpilot/common/diag_state.py" "$@" >/dev/null 2>&1 || true
}
start_diag_screen() {
  [ -f /AGNOS ] || return 0
  [ "${TESLAOPEN_DIAG_SCREEN:-1}" != "0" ] || return 0
  if [ -f /data/diag-screen.pid ] && kill -0 "$(cat /data/diag-screen.pid 2>/dev/null)" 2>/dev/null; then
    return 0
  fi
  (cd "$DIR/openpilot/system/ui" && PYTHONPATH="$DIR" nohup ./diag.py >>/data/diag-screen.log 2>&1 & echo $! >/data/diag-screen.pid)
  sleep 1
  if ! kill -0 "$(cat /data/diag-screen.pid 2>/dev/null)" 2>/dev/null; then
    echo "[$(date +%H:%M:%S)] diagnostics screen died; last log lines:" >> /data/install-debug.log 2>/dev/null
    tail -20 /data/diag-screen.log >> /data/install-debug.log 2>/dev/null
    rm -f /data/diag-screen.pid
  fi
}
install_log() {
  # Log only. Use after a diag_state/status_write/fail_screen call so the
  # plain screen state (percent, detail, failed) is not overwritten.
  echo "[$(date +%H:%M:%S)] $*"
  [ "${TESLAOPEN_INSTALL_DEBUG:-1}" != "0" ] && echo "[$(date +%H:%M:%S)] $*" >> /data/install-debug.log 2>/dev/null
  return 0
}
install_step() {
  install_log "$*"
  diag_state --phase "$DIAG_PHASE" --step "$*"
  return 0
}
# Earliest takeover the repo has: state first, screen immediately after.
# (The AGNOS installer percent and boot logo before this point are drawn
# by the device operating system; no repo code is running yet.)
diag_state --phase launch --step "Starting up - first step" --trim-log
start_diag_screen
install_step "launch: starting (branch install/first boot debug on)"

# Boot guard: never reboot in a loop, never sit on a silent logo.
# See launch_boot_guard.sh for the rules. It writes through the same
# diagnostics state/screen above -- one diagnostics system, one window.
cd "$DIR" || { echo "cannot enter $DIR"; while true; do sleep 5; done; }
# shellcheck source=launch_boot_guard.sh
source "$DIR/launch_boot_guard.sh"
boot_guard_check

function agnos_init {
  DIAG_PHASE=agnos
  # TODO: move this to agnos
  sudo rm -f /data/etc/NetworkManager/system-connections/*.nmmeta
  rm -f /data/scons_cache/config.lock

  # set success flag for current boot slot
  sudo abctl --set_success


  # Tesla Open: comma 4 (mici) must never flash an older/tici AGNOS manifest.
  # AGNOS 20.4+ cannot downgrade without a reflash; attempting it in
  # agnos_init kills first boot (black screen, back to setup). If the device
  # AGNOS is newer than this branch expects, log it and continue unflashed.
  DEVICE_MODEL=$(cat /sys/firmware/devicetree/base/model 2>/dev/null | tr -d '\0')
  CURRENT_AGNOS=$(cat /VERSION 2>/dev/null)
  install_step "launch: device=$DEVICE_MODEL AGNOS=$CURRENT_AGNOS branch expects $AGNOS_VERSION"
  df -h /data 2>/dev/null | tail -1 | while read -r line; do install_step "launch: disk $line"; done
  rm -rf /data/tmppilot 2>/dev/null
  # Never downgrade AGNOS (device operating system) on any device:
  # comma 4 (mici) or comma 3X (tici/tizi). A downgrade attempt after
  # "Finishing install..." leaves the installer screen up forever and can
  # break Wi-Fi (wireless internet) drivers. Log and continue unflashed.
  NEWER=$(printf '%s\n%s\n' "$AGNOS_VERSION" "$CURRENT_AGNOS" | sort -V | tail -1)
  if [ -n "$CURRENT_AGNOS" ] && [ "$CURRENT_AGNOS" != "$AGNOS_VERSION" ] && [ "$NEWER" = "$CURRENT_AGNOS" ]; then
    install_step "launch: AGNOS $CURRENT_AGNOS newer than branch $AGNOS_VERSION - NOT flashing/downgrading, continuing"
    DIAG_PHASE=launch
    return 0
  fi

  # Operating-system (AGNOS) update: upgrade only, bounded, and at most ONE
  # reboot per version pair across BOTH paths below. The old code guarded
  # only the already-staged path with a mark file; the updater-finished
  # path rebooted unguarded, so an update that succeeded but did not take
  # effect rebooted every boot forever. reboot_once() also never falls
  # through after asking for a reboot, and refuses to reboot if its mark
  # file cannot be persisted.
  if [ "$TESLAOPEN_BOOTLOOP" = "1" ]; then
    status_write "Skipping operating-system update" "Repeated restarts detected, so nothing that can restart the device runs this boot"
  elif [ -z "$CURRENT_AGNOS" ]; then
    status_write "Operating-system version unknown" "Continuing without updating it"
  elif [ "$CURRENT_AGNOS" != "$AGNOS_VERSION" ]; then
    AGNOS_PY="$DIR/openpilot/common/hardware/comma/agnos.py"
    MANIFEST="$DIR/openpilot/system/hardware/comma/agnos.json"
    REBOOT_MARK="/data/.agnos_reboot_once_${CURRENT_AGNOS}_to_${AGNOS_VERSION}"
    if [ -f "$REBOOT_MARK" ]; then
      status_write "Operating-system update already tried once" "It did not take effect, so it will not restart again. Continuing on $CURRENT_AGNOS."
    else
      status_write "Checking operating-system update" "$CURRENT_AGNOS to $AGNOS_VERSION"
      # --verify also swaps the boot slot when staged; bound it so a hung
      # check cannot sit on the logo (swap itself is bounded in agnos.py).
      if timeout 180 "$AGNOS_PY" --verify "$MANIFEST" >>/data/install-debug.log 2>&1; then
        reboot_once "$REBOOT_MARK" "apply the staged operating-system update $CURRENT_AGNOS to $AGNOS_VERSION" \
          || status_write "Restart already used once" "Continuing without the operating-system update"
      elif ! is_elf_binary "$DIR/openpilot/common/hardware/comma/updater"; then
        # The updater program is a large file: on a fresh install it may
        # still be a placeholder text file. Never try to run a placeholder.
        status_write "Updater program not downloaded yet" "Continuing; large files are downloaded later in startup and the update can run next boot"
      else
        for attempt in 1 2; do
          status_write "Updating operating system" "Attempt $attempt of 2: $CURRENT_AGNOS to $AGNOS_VERSION. Do not unplug."
          status_stop  # the updater has its own screen; do not fight it
          if timeout 1500 "$DIR/openpilot/common/hardware/comma/updater" "$AGNOS_PY" "$MANIFEST"; then
            status_start
            reboot_once "$REBOOT_MARK" "finish the operating-system update $CURRENT_AGNOS to $AGNOS_VERSION" \
              || status_write "Restart already used once" "Continuing without restarting again"
            break
          fi
          status_start
          status_write "Operating-system update attempt $attempt did not finish" "Bounded retries only; the device will not loop"
          sleep 5
        done
        if [ "$CURRENT_AGNOS" != "$AGNOS_VERSION" ]; then
          status_write "Operating-system update did not finish" "Continuing on $CURRENT_AGNOS so you can see the real state. Log: /data/install-debug.log"
        fi
      fi
    fi
  fi
  DIAG_PHASE=launch
}

function launch {
  # Remove orphaned git lock if it exists on boot
  [ -f "$DIR/.git/index.lock" ] && rm -f "$DIR/.git/index.lock"

  # Check to see if there's a valid overlay-based update available. Conditions
  # are as follows:
  #
  # 1. The DIR init file has to exist, with a newer modtime than anything in
  #    the DIR Git repo. This checks for local development work or the user
  #    switching branches/forks, which should not be overwritten.
  # 2. The FINALIZED consistent file has to exist, indicating there's an update
  #    that completed successfully and synced to disk.

  if [ -f "${DIR}/.overlay_init" ]; then
    find "${DIR}/.git" -newer "${DIR}/.overlay_init" | grep -q '.' 2> /dev/null
    if [ $? -eq 0 ]; then
      install_step "launch: local changes found, skipping downloaded update"
    else
      if [ -f "${STAGING_ROOT}/finalized/.overlay_consistent" ]; then
        if [ ! -d /data/safe_staging/old_openpilot ]; then
          OVERLAY_MARK=$(stat -c %Y "${STAGING_ROOT}/finalized/.overlay_consistent" 2>/dev/null || echo unknown)
          DIAG_PHASE=overlay install_step "launch: installing downloaded update"
          LAUNCHER_LOCATION="${BASH_SOURCE[0]}"

          mv "$DIR" /data/safe_staging/old_openpilot
          mv "${STAGING_ROOT}/finalized" "$DIR"
          cd "$DIR"
          # releases before the openpilot/ move can't swap AGNOS on newer AGNOS, use ours
          if [ ! -L system/hardware/tici/agnos.json ] && timeout 180 /data/safe_staging/old_openpilot/openpilot/common/hardware/comma/agnos.py --verify system/hardware/tici/agnos.json; then
            # Only reboot path is reboot_once (mark first, never falls
            # through). Mark is keyed to this staged update so a later
            # update can still restart once. Already-used mark: just
            # restart startup in place below instead of rebooting.
            sync
            reboot_once "/data/.staged_update_reboot_once_${OVERLAY_MARK:-unknown}" \
              "apply the staged update" || true
          fi

          install_step "launch: update installed, restarting startup"
          unset AGNOS_VERSION
          exec "${LAUNCHER_LOCATION}"
        else
          install_step "launch: old backup found, not installing downloaded update"
          # TODO: restore backup? This means the updater didn't start after swapping
        fi
      fi
    fi
  fi

  # handle pythonpath: absolute paths only. Relative links silently broke
  # every import (silent logo, then manager crash) whenever the launcher
  # was started from a different working directory.
  cd "$DIR" || fail_screen "Cannot enter the install folder $DIR"
  ln -sfn "$DIR" /data/pythonpath
  export PYTHONPATH="$DIR"

  # vendored package links for imports on device (absolute targets).
  # on PC these come from editable installs via pyproject.toml / uv.
  ln -sfn "$DIR/msgq_repo/msgq" "$DIR/msgq"
  ln -sfn "$DIR/opendbc_repo/opendbc" "$DIR/opendbc"
  ln -sfn "$DIR/rednose_repo/rednose" "$DIR/rednose"
  ln -sfn "$DIR/teleoprtc_repo/teleoprtc" "$DIR/teleoprtc"
  ln -sfn "$DIR/tinygrad_repo/tinygrad" "$DIR/tinygrad"
  for pkg in msgq opendbc rednose teleoprtc tinygrad; do
    [ -e "$DIR/$pkg/__init__.py" ] || status_write "Warning: $pkg files missing" "Startup will likely fail; the error screen will show the log"
  done

  # Screen retry now that imports/symlinks exist, in case the very first
  # attempt (before symlinks) could not start. No-op if already running.
  start_diag_screen

  # hardware specific init
  install_step "launch: hardware init / AGNOS check"
  if [ -f /AGNOS ]; then
    agnos_init
  fi

  # Tesla Open: block comma 3 (tici) — this build requires comma 3X (tizi) or newer
  if [ -f /sys/firmware/devicetree/base/model ]; then
    DEVICE_TYPE=$(cat /sys/firmware/devicetree/base/model | tr -d '\0' | awk -F'comma ' '{print $2}')
    if [ "$DEVICE_TYPE" = "tici" ]; then
      start_diag_screen
      diag_state --phase failed --step "This software needs a comma 3X or comma 4. This is a comma 3." \
        --hint "Install a branch that supports comma 3, or use a comma 3X or comma 4."
      install_log "launch: unsupported comma 3 (tici)"
      # Never exit the launcher: the operating system may restart it in
      # a loop. Stop on the plain error screen instead.
      fail_screen "This software needs a comma 3X or comma 4. This device is a comma 3, which is not supported."
    fi
  fi

  # write tmux scrollback to a file
  tmux capture-pane -pq -S-1000 > /tmp/launch_log 2>/dev/null || true

  # Large files (driving models, fonts, updater program) are placeholders
  # after the small installer download. Pull them once, bounded, on
  # screen, through tools/lfs.sh (our lfs.py: skips the model this device
  # never loads, only critical objects can fail it, always exits 0 and
  # marks /data/.lfs_incomplete). Failure is a warning, never a reboot:
  # the main program / error screen must still appear.
  NEED_LFS=0
  for f in openpilot/common/hardware/comma/updater \
           openpilot/selfdrive/modeld/models/driving_supercombo.onnx \
           openpilot/selfdrive/modeld/models/dmonitoring_model.onnx \
           openpilot/selfdrive/assets/fonts/Inter-Regular.ttf \
           openpilot/selfdrive/assets/fonts/Inter-Bold.ttf; do
    is_lfs_pointer "$DIR/$f" && NEED_LFS=1
  done
  if [ "$NEED_LFS" = "1" ] || [ -f /data/.lfs_incomplete ]; then
    status_write "Downloading large files" "Driving models, fonts and the updater program. One time; needs Wi-Fi (wireless internet)."
    if ! timeout 1200 "$DIR/tools/lfs.sh" pull; then
      status_write "Large-file download did not finish" "Continuing anyway; check Wi-Fi and restart by hand to retry. Nothing will loop."
    elif [ -f /data/.lfs_incomplete ]; then
      status_write "Large-file download still incomplete" "Continuing anyway; check Wi-Fi and /data/install-debug.log. The driving model may be missing."
    else
      status_write "Large-file download complete" ""
    fi
  fi

  # Build, then manager. Exit codes are checked: before this, a failed
  # build still started the manager on a broken tree, and a crashed
  # manager fell into a silent sleep loop behind the boot logo.
  cd "$DIR/openpilot/system/manager" || fail_screen "Cannot enter the manager folder. The install looks incomplete; reinstall from the setup screen."
  if [ ! -f "$DIR/prebuilt" ]; then
    install_step "launch: building (scons) - each file shown next"
    if ! ./build.py; then
      start_diag_screen
      diag_state --phase failed --step "Building the software failed" \
        --hint "Take a photo of this screen, then tap Reboot. If it comes back, send the photo for help."
      install_log "launch: BUILD FAILED - staying on diagnostics screen"
      while true; do sleep 5; done
    fi
    install_step "launch: build done"
  fi
  # Import probe before starting the manager. Device report
  # 2026-12-22 (both devices): build passed, then manager exited
  # code 1 in 0-1 seconds, 3 times, and the screen showed only
  # launch lines - the real error went to a terminal nobody sees.
  # Manager imports sit outside its own error handling, so a native
  # library that fails to load (stale build-cache artifact is the
  # leading suspect) kills it before any plain-words step. Probe the
  # exact imports here, on screen and in the log; on failure, delete
  # the suspect built artifacts and the build cache and rebuild once.
  probe_manager() {
    (cd "$DIR" && PYTHONUNBUFFERED=1 python3 -c "import openpilot.system.manager.manager; print('manager imports ok')" >>/data/install-debug.log 2>&1)
  }
  if ! probe_manager; then
    LAST_ERR="$(tail -5 /data/install-debug.log 2>/dev/null | tail -1)"
    status_write "A built part failed to load - rebuilding it once" "$LAST_ERR"
    install_log "launch: manager import probe failed: $LAST_ERR"
    rm -f "$DIR/openpilot/common/libparams_c.so" "$DIR"/msgq_repo/msgq/_ipc*.so 2>/dev/null
    rm -rf /data/scons_cache 2>/dev/null
    if ! ./build.py; then
      start_diag_screen
      diag_state --phase failed --step "Building the software failed" \
        --hint "Take a photo of this screen, then tap Reboot. If it comes back, send the photo for help."
      install_log "launch: REBUILD FAILED - staying on diagnostics screen"
      while true; do sleep 5; done
    fi
    if ! probe_manager; then
      LAST_ERR="$(tail -5 /data/install-debug.log 2>/dev/null | tail -1)"
      start_diag_screen
      diag_state --phase failed --step "The software failed to start" \
        --detail "$LAST_ERR" \
        --hint "Take a photo of this screen, then tap Reboot. If it comes back, send the photo for help."
      install_log "launch: manager import probe still failing: $LAST_ERR"
      while true; do sleep 5; done
    fi
    install_log "launch: manager import probe ok after rebuild"
  fi
  attempt=0
  while true; do
    attempt=$((attempt + 1))
    start_diag_screen
    install_step "launch: starting manager (attempt $attempt of 3)"
    manager_started="$(date +%s)"
    # Foreground on purpose (signals/reboot requests reach the manager
    # directly). manager.py clears the boot-loop counter once fully
    # started, so no background timer is needed here.
    # Capture everything the manager prints into the install log, so
    # the diagnostics screen log tail shows the real error (traceback
    # included) instead of only launch lines. PIPESTATUS keeps the
    # manager exit code, not the log writer's.
    PYTHONUNBUFFERED=1 ./manager.py 2>&1 | tee -a /data/install-debug.log >/dev/null
    code=${PIPESTATUS[0]}
    manager_ran=$(( $(date +%s) - manager_started ))
    install_step "launch: manager exited code=$code after ${manager_ran}s (attempt $attempt of 3)"
    if [ "$manager_ran" -gt 300 ] && [ "$code" -ne 0 ]; then
      # Long run then a nonzero exit: a crash mid-drive, or a shutdown
      # that did not complete. Never restart/reboot from here (loop
      # risk), but never sit silent either: plain failed screen + log.
      start_diag_screen
      diag_state --phase failed --step "The software stopped after running $((manager_ran / 60)) minutes (code $code)" \
        --hint "If you did not ask it to shut down, take a photo of this screen, then tap Reboot. Send the photo for help if it comes back."
      install_log "launch: manager ran ${manager_ran}s then exited code=$code; staying on failed screen, not restarting"
      while true; do sleep 5; done
    fi
    if [ "$code" -eq 0 ]; then
      # Clean exit: reboot / shutdown / uninstall already requested.
      start_diag_screen
      diag_state --phase manager --step "Rebooting, shutting down, or uninstalling..."
      install_log "launch: manager exited cleanly"
      while true; do sleep 5; done
    fi
    install_step "launch: manager stopped with code $code (attempt $attempt of 3)"
    if [ "$attempt" -ge 3 ]; then
      start_diag_screen
      diag_state --phase failed --step "The software stopped 3 times (last code $code)" \
        --hint "Take a photo of this screen, then tap Reboot. If it comes back, send the photo for help."
      while true; do sleep 5; done
    fi
    start_diag_screen
    diag_state --phase restarting \
      --step "Software stopped (code $code). Restarting in 10 seconds, attempt $((attempt + 1)) of 3"
    sleep 10
  done
}

launch
