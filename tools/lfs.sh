#!/usr/bin/env bash
# Never fail the AGNOS installer: it assert-aborts on nonzero exit and
# restarts setup at ~79% with no error shown. Log, mark incomplete so
# first boot retries, and exit 0. A degraded install beats an abort loop.
# The updater is the opposite case: the car still has a working version, so a
# failed download must fail the update instead of replacing that version with
# one that has no driving model and can't build.
LOG="${TESLAOPEN_INSTALL_LOG:-/data/install-debug.log}"
{ : >> "$LOG"; } 2>/dev/null || LOG=/dev/null  # an unwritable log must not count as a failed download
log() { echo "[$(date +%H:%M:%S)] lfs.sh: $*" >> "$LOG"; echo "lfs.sh: $*"; }

# Runs this checkout's LFS client. Setup, updates, and branch switches run the
# copy in the checkout they switch to.
cd "$(dirname "$0")/.."
log "start: $* (pwd=$PWD)"
df -h /data 2>/dev/null | tail -1 | while read -r line; do log "disk: $line"; done
if ./lfs.py "$@" >> "$LOG" 2>&1; then
  log "done: $* ok"
  [ "$1" = "pull" ] && rm -f /data/.lfs_incomplete
else
  rc=$?
  case "$(pwd -P)/" in
    "${STAGING_ROOT:-/data/safe_staging}"/*)
      log "FAILED: $* exit=$rc - update not installed, keeping the current version"
      exit "$rc"
      ;;
  esac
  log "FAILED: $* exit=$rc - install continues, first boot will retry (see /data/install-debug.log)"
  [ "$1" = "pull" ] && touch /data/.lfs_incomplete 2>/dev/null
fi
exit 0
