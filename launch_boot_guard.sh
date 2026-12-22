# Tesla Open boot guard (sourced by launch_chffrplus.sh).
# Rules: never reboot in a loop, never exit silently to a logo, always show
# the step on the ONE diagnostics screen (openpilot/common/diag_state.py +
# openpilot/system/ui/diag.py), fail to a plain-language error screen.
# There is deliberately only one diagnostics system: this file writes state
# through diag_state()/install_step()/start_diag_screen() from the launcher
# and draws nothing itself, so two windows can never fight for the display.
# Every function here is fail-open except reboot_once/fail_screen, which are
# deliberately terminal: they never return to code that could reboot again.
#
# Requires (defined by launch_chffrplus.sh before sourcing):
#   DIR, install_step, install_log, diag_state, start_diag_screen

TESLAOPEN_BOOTLOOP=0
TESLAOPEN_DATA_DIR="${TESLAOPEN_DATA_DIR:-/data}"

# status_write "stage" "detail" [percent]
# Plain step on the diagnostics screen + install log.
status_write() {
  local stage="$1" detail="${2:-}" pct="${3:-}"
  if [ -n "$pct" ]; then
    diag_state --phase "${DIAG_PHASE:-launch}" --step "$stage" --detail "$detail" --percent "$pct"
  else
    diag_state --phase "${DIAG_PHASE:-launch}" --step "$stage" --detail "$detail"
  fi
  install_log "$stage${detail:+ - $detail}"
  return 0
}

status_start() {
  start_diag_screen
  return 0
}

# Hand the display to a program with its own screen (the operating-system
# updater, later the main interface): "done" makes diag.py exit; wait
# (bounded) for it to actually go so windows never draw at once.
status_stop() {
  diag_state --phase done --step "Handing over the screen"
  local i pid
  pid="$(cat /data/diag-screen.pid 2>/dev/null)"
  for i in $(seq 1 30); do
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null || break
    sleep 0.1
  done
  return 0
}

# Terminal error: plain error + log tail on the diagnostics screen forever.
# No automatic reboot, no exit (exiting the launcher can make the operating
# system restart it in a loop). The screen's Reboot button / power button
# is the human's choice.
fail_screen() {
  start_diag_screen
  diag_state --phase failed --step "Stopped - not rebooting on its own" \
    --detail "$1" \
    --hint "Photograph this screen, then hold power to restart by hand, or tap Reboot. Send the photo for help if it comes back."
  install_log "FAIL-SCREEN: $1"
  sync 2>/dev/null
  while true; do sleep 5; done
}

# Count boots that never reached a running manager. More than 3 in 30 minutes
# means something is rebooting us: skip every optional step that can reboot
# (operating-system update) and say so on screen, but still try to start.
boot_guard_check() {
  local f="$TESLAOPEN_DATA_DIR/.teslaopen_boot_count" count=0 epoch=0 now
  now="$(date +%s)"
  if [ -f "$f" ]; then read -r count epoch < "$f" 2>/dev/null || true; fi
  case "$count" in ''|*[!0-9]*) count=0 ;; esac
  case "$epoch" in ''|*[!0-9]*) epoch=0 ;; esac
  if [ $((now - epoch)) -gt 1800 ]; then count=0; epoch="$now"; fi
  count=$((count + 1))
  printf '%s %s\n' "$count" "$epoch" > "$f" 2>/dev/null && sync 2>/dev/null
  install_step "boot guard: start attempt $count in this 30-minute window"
  if [ "$count" -gt 3 ]; then
    TESLAOPEN_BOOTLOOP=1
    status_write "Repeated restarts detected" "Skipping the operating-system update this time so the device cannot loop. Trying to start normally."
  fi
  return 0
}

boot_guard_clear() {
  rm -f "$TESLAOPEN_DATA_DIR/.teslaopen_boot_count" 2>/dev/null
  return 0
}

# reboot_once MARK_FILE REASON
# The ONLY path in the launcher allowed to reboot. Guarantees:
#  - at most one reboot per mark file, across BOTH the already-staged path
#    and the updater-finished path (the old code only guarded the first,
#    so an update that succeeded but did not take effect rebooted every
#    boot forever);
#  - the mark is written, synced, and read back BEFORE rebooting; if it
#    cannot be persisted (full/read-only disk) we do not reboot at all,
#    because an unrecorded reboot is exactly how a loop starts;
#  - it never returns after asking for reboot: it waits on the status
#    screen instead of falling through into build/manager code (a delayed
#    reboot landing mid-build looks like a random second reboot).
# Returns 1 (without rebooting) if this reboot already happened once or
# the mark cannot persist.
reboot_once() {
  local mark="$1" reason="$2"
  if [ -f "$mark" ]; then
    install_step "reboot guard: already rebooted once for '$reason' - not rebooting again"
    return 1
  fi
  if ! printf '%s %s\n' "$(date +%s)" "$reason" > "${mark}.tmp" 2>/dev/null \
     || ! mv -f "${mark}.tmp" "$mark" 2>/dev/null; then
    install_step "reboot guard: cannot write $mark - refusing to reboot unrecorded"
    return 1
  fi
  sync 2>/dev/null
  if [ ! -s "$mark" ]; then
    install_step "reboot guard: mark $mark did not persist - refusing to reboot"
    return 1
  fi
  status_write "Restarting once" "$reason. This restart happens only once; if it does not fix things the device will stop on an error screen instead of looping."
  sync 2>/dev/null
  sudo reboot
  # Reboot is asynchronous and can be delayed or refused. Never fall through.
  local waited=0
  while [ "$waited" -lt 120 ]; do sleep 5; waited=$((waited + 5)); done
  fail_screen "Asked the device to restart ($reason) but it did not restart within 2 minutes. Restart by hand with the power button."
}

# True if $1 is a Git LFS (large-file storage) placeholder text file rather
# than the real binary/model/font. The installer clone excludes large files,
# so on first boot these are ~130-byte pointers until pulled.
is_lfs_pointer() {
  [ -f "$1" ] || return 1
  local size
  size="$(wc -c < "$1" 2>/dev/null || echo 0)"
  [ "$size" -lt 1024 ] || return 1
  head -n 1 "$1" 2>/dev/null | grep -q "git-lfs.github.com/spec"
}

# True only if $1 is a real executable binary (ELF header), never a pointer.
is_elf_binary() {
  [ -f "$1" ] || return 1
  [ "$(head -c 4 "$1" 2>/dev/null | tail -c 3)" = "ELF" ]
}
