#!/usr/bin/env bash
# Never fail the AGNOS installer: it assert-aborts on nonzero exit and
# restarts setup at ~79% with no error shown. Log, mark incomplete so
# first boot retries, and exit 0. A degraded install beats an abort loop.
log() { echo "[$(date +%H:%M:%S)] lfs.sh: $*" >> /data/install-debug.log 2>/dev/null; echo "lfs.sh: $*"; }

# Runs this checkout's LFS client. Setup, updates, and branch switches run the
# copy in the checkout they switch to.
cd "$(dirname "$0")/.."
log "start: $* (pwd=$PWD)"
df -h /data 2>/dev/null | tail -1 | while read -r line; do log "disk: $line"; done
if ./lfs.py "$@" >> /data/install-debug.log 2>&1; then
  log "done: $* ok"
  [ "$1" = "pull" ] && rm -f /data/.lfs_incomplete
else
  rc=$?
  log "FAILED: $* exit=$rc - install continues, first boot will retry (see /data/install-debug.log)"
  [ "$1" = "pull" ] && touch /data/.lfs_incomplete 2>/dev/null
fi
exit 0
