#!/usr/bin/env bash

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null && pwd )"

source "$DIR/launch_env.sh"

# Tesla Open installer debug: plain step names + timestamps, screen + log.
# Disable with TESLAOPEN_INSTALL_DEBUG=0. Log: /data/install-debug.log
install_step() {
  echo "[$(date +%H:%M:%S)] $*"
  [ "${TESLAOPEN_INSTALL_DEBUG:-1}" != "0" ] && echo "[$(date +%H:%M:%S)] $*" >> /data/install-debug.log 2>/dev/null
  return 0
}
install_step "launch: starting (branch install/first boot debug on)"

function agnos_init {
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
    return 0
  fi

  # Check if AGNOS update is required. Bounded attempts only: the old
  # infinite updater loop is what stranded devices on "Finishing install..."
  # for minutes with no error shown. After 3 failed attempts, log plainly
  # and continue to build/start so the user sees the real state.
  if [ "$(< /VERSION)" != "$AGNOS_VERSION" ]; then
    AGNOS_PY="$DIR/openpilot/common/hardware/comma/agnos.py"
    MANIFEST="$DIR/openpilot/system/hardware/comma/agnos.json"
    install_step "launch: AGNOS update needed $CURRENT_AGNOS -> $AGNOS_VERSION"
    # Bound staged-reboot: if verify keeps succeeding after reboot, do not
    # loop forever on "Finishing install...". One reboot per version pair.
    REBOOT_MARK="/data/.agnos_staged_reboot_${CURRENT_AGNOS}_to_${AGNOS_VERSION}"
    if "$AGNOS_PY" --verify "$MANIFEST" && [ ! -f "$REBOOT_MARK" ]; then
      touch "$REBOOT_MARK" 2>/dev/null
      install_step "launch: AGNOS already staged, rebooting to apply"
      sudo reboot
    fi
    for attempt in 1 2 3; do
      install_step "launch: AGNOS updater attempt $attempt of 3"
      if "$DIR/openpilot/common/hardware/comma/updater" "$AGNOS_PY" "$MANIFEST"; then
        install_step "launch: AGNOS updater finished, rebooting"
        sudo reboot
        break
      fi
      install_step "launch: AGNOS updater attempt $attempt failed"
      sleep 5
    done
    install_step "launch: AGNOS update did not complete - continuing unflashed, check /data/install-debug.log"
  fi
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
      echo "${DIR} has been modified, skipping overlay update installation"
    else
      if [ -f "${STAGING_ROOT}/finalized/.overlay_consistent" ]; then
        if [ ! -d /data/safe_staging/old_openpilot ]; then
          echo "Valid overlay update found, installing"
          LAUNCHER_LOCATION="${BASH_SOURCE[0]}"

          mv "$DIR" /data/safe_staging/old_openpilot
          mv "${STAGING_ROOT}/finalized" "$DIR"
          cd "$DIR"
          # releases before the openpilot/ move can't swap AGNOS on newer AGNOS, use ours
          [ ! -L system/hardware/tici/agnos.json ] && /data/safe_staging/old_openpilot/openpilot/common/hardware/comma/agnos.py --verify system/hardware/tici/agnos.json && sudo reboot

          echo "Restarting launch script ${LAUNCHER_LOCATION}"
          unset AGNOS_VERSION
          exec "${LAUNCHER_LOCATION}"
        else
          echo "openpilot backup found, not updating"
          # TODO: restore backup? This means the updater didn't start after swapping
        fi
      fi
    fi
  fi

  # handle pythonpath
  ln -sfn "$(pwd)" /data/pythonpath
  export PYTHONPATH="$PWD"

  # submodule package symlinks for PYTHONPATH imports on device.
  # on PC these come from editable installs via pyproject.toml / uv.
  ln -sfn msgq_repo/msgq msgq
  ln -sfn opendbc_repo/opendbc opendbc
  ln -sfn rednose_repo/rednose rednose
  ln -sfn teleoprtc_repo/teleoprtc teleoprtc
  ln -sfn tinygrad_repo/tinygrad tinygrad

  # hardware specific init
  install_step "launch: hardware init / AGNOS check"
  if [ -f /AGNOS ]; then
    agnos_init
  fi

  # NotAutopilot: block comma 3 (tici) — this build requires comma 3X (tizi) or newer
  if [ -f /sys/firmware/devicetree/base/model ]; then
    DEVICE_TYPE=$(cat /sys/firmware/devicetree/base/model | tr -d '\0' | awk -F'comma ' '{print $2}')
    if [ "$DEVICE_TYPE" = "tici" ]; then
      echo "============================================="
      echo "NotAutopilot does not support comma 3 (tici)."
      echo "Please use a comma 3X or newer device."
      echo "============================================="
      sleep 30
      exit 1
    fi
  fi

  # write tmux scrollback to a file
  tmux capture-pane -pq -S-1000 > /tmp/launch_log

  # start manager
  cd openpilot/system/manager
  if [ ! -f "$DIR/prebuilt" ]; then
    install_step "launch: building (scons) - each file shown next"
    ./build.py
    install_step "launch: build done"
  fi
  install_step "launch: starting manager"
  ./manager.py

  # if broken, keep on screen error
  while true; do sleep 1; done
}

launch
