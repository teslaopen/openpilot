#!/usr/bin/env python3
"""Tesla Open diagnostics screen: the first thing the repo draws on boot.

Started in the background by launch_chffrplus.sh before anything else the
repo controls, so install / first-boot / manager startup are never a
silent logo or a bare percent. It renders the state file written by
openpilot/common/diag_state.py and exits when the phase becomes "done"
(manager hands the screen to the main user interface), or stays up on
"failed" with a Reboot button instead of looping silently.

What this cannot do: the AGNOS (device operating system) installer
download percent and the boot logo happen before any repo code runs.
This screen is the earliest takeover the repo has; see README-diagnostics
notes in the patch that added this file.

Layout is mirrored: comma 3X large screen (2160x1080, big_ui) and
comma 4 small screen (536x240) show the same words, sized per screen,
with fewer log lines on the small screen.
"""
import os
import time

import raylib_nb as rl

from openpilot.common.diag_state import (PID_PATH, format_elapsed, last_log_lines,
                                         read_diag_state, stale_level)
from openpilot.common.hardware import HARDWARE, PC
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle

BIG = gui_app.big_ui()
MARGIN = 80 if BIG else 24
TITLE_SIZE = 96 if BIG else 36
STEP_SIZE = 72 if BIG else 30
META_SIZE = 54 if BIG else 23
LOG_SIZE = 42 if BIG else 18
LOG_LINES = 6 if BIG else 3
BAR_HEIGHT = 28 if BIG else 12
BUTTON_SIZE = rl.Vector2(340, 150) if BIG else rl.Vector2(150, 64)

WHITE = rl.Color(255, 255, 255, 255)
GRAY = rl.Color(170, 170, 170, 255)
AMBER = rl.Color(255, 190, 60, 255)
RED = rl.Color(255, 90, 80, 255)
TRACK = rl.Color(55, 55, 55, 255)

PHASE_TITLES = {
  "launch": "Starting up",
  "agnos": "Updating device system",
  "overlay": "Installing update",
  "build": "Building software",
  "manager": "Starting software",
  "restarting": "Restarting",
  "failed": "Something stopped",
  "done": "Starting software",
}


class DiagScreen(Widget):
  def __init__(self):
    super().__init__()
    self._started = time.time()
    self._state: dict | None = None
    self._state_mtime = 0.0
    self._button = Button("Reboot", click_callback=self._reboot,
                          button_style=ButtonStyle.TRANSPARENT_WHITE_BORDER,
                          font_size=STEP_SIZE)

  @staticmethod
  def _reboot():
    gui_app.request_close()
    if not PC:
      HARDWARE.reboot()

  def _poll_state(self):
    from openpilot.common.diag_state import STATE_PATH
    try:
      mtime = os.stat(STATE_PATH).st_mtime
    except OSError:
      return
    if mtime != self._state_mtime:
      self._state_mtime = mtime
      state = read_diag_state()
      if state is not None:
        self._state = state

  @property
  def done(self) -> bool:
    return self._state is not None and self._state.get("phase") == "done"

  def _draw(self, text: str, x: float, y: float, size: int, color=WHITE) -> float:
    """Draw wrapped text, return y below it."""
    for line in wrap_text(text, size, gui_app.width - 2 * MARGIN):
      rl.draw_text_ex(gui_app.font(), line, rl.Vector2(x, y), size, 0.0, color)
      y += size * 1.18
    return y

  def _render(self, rect: rl.Rectangle):
    self._poll_state()
    now = time.time()
    state = self._state or {}
    phase = state.get("phase", "launch")
    failed = phase == "failed"
    started_at = state.get("started_at") or self._started
    updated_at = state.get("updated_at") or self._started
    age = now - updated_at
    level = "red" if failed else stale_level(age)

    y = MARGIN * 0.7
    y = self._draw(PHASE_TITLES.get(phase, "Starting up"), MARGIN, y,
                   TITLE_SIZE, RED if failed else WHITE)

    step = state.get("step") or "Waiting for the first step..."
    y = self._draw(step, MARGIN, y + 8, STEP_SIZE)
    detail = state.get("detail") or ""
    if detail:
      y = self._draw(detail, MARGIN, y, META_SIZE, GRAY)

    percent = state.get("percent")
    if percent is not None:
      y += 14 if BIG else 6
      bar_w = gui_app.width - 2 * MARGIN
      rl.draw_rectangle_rounded(rl.Rectangle(MARGIN, y, bar_w, BAR_HEIGHT), 1, 10, TRACK)
      rl.draw_rectangle_rounded(rl.Rectangle(MARGIN, y, bar_w * percent / 100.0, BAR_HEIGHT), 1, 10, WHITE)
      y += BAR_HEIGHT + (10 if BIG else 4)
      label = f"{percent:.0f}%"
      if phase == "build":
        label += " (estimate - big files can sit at one percent)"
      y = self._draw(label, MARGIN, y, META_SIZE)

    # The ticking clock is the point: even with no new step, the screen
    # proves it is alive and says how long since anything changed.
    meta = f"Elapsed {format_elapsed(now - started_at)}  -  last update {format_elapsed(age)} ago"
    meta_color = {"ok": GRAY, "amber": AMBER, "red": RED}[level]
    y = self._draw(meta, MARGIN, y + 6, META_SIZE, meta_color)
    if level == "amber":
      y = self._draw("No new step for a while. It may still be working - keep power connected.", MARGIN, y, META_SIZE, AMBER)
    elif level == "red" and not failed:
      y = self._draw("No new step for over 10 minutes. Take a photo of this screen, then hold power to restart.", MARGIN, y, META_SIZE, RED)

    hint = state.get("hint") or ""
    if hint:
      y = self._draw(hint, MARGIN, y + 6, META_SIZE)

    # Last log lines, bottom-anchored above the button on failure.
    lines = last_log_lines(LOG_LINES)
    log_y = gui_app.height - MARGIN * 0.6 - len(lines) * LOG_SIZE * 1.18
    if failed:
      log_y -= BUTTON_SIZE.y + 16
    log_y = max(log_y, y + 10)
    for line in lines:
      clipped = line
      while clipped and measure_text_cached(gui_app.font(), clipped, LOG_SIZE).x > gui_app.width - 2 * MARGIN:
        clipped = clipped[:-4]
      rl.draw_text_ex(gui_app.font(), clipped, rl.Vector2(MARGIN, log_y), LOG_SIZE, 0.0, GRAY)
      log_y += LOG_SIZE * 1.18

    if failed:
      bounds = rl.Rectangle(gui_app.width - MARGIN - BUTTON_SIZE.x,
                            gui_app.height - MARGIN * 0.6 - BUTTON_SIZE.y,
                            BUTTON_SIZE.x, BUTTON_SIZE.y)
      self._button.render(bounds)


def main():
  try:
    with open(PID_PATH, "w") as f:
      f.write(str(os.getpid()))
  except OSError:
    pass
  gui_app.init_window("Tesla Open diagnostics")
  screen = DiagScreen()
  for _ in gui_app.render():
    if screen.done:
      break
    screen.render(rl.Rectangle(0, 0, gui_app.width, gui_app.height))


if __name__ == "__main__":
  main()
