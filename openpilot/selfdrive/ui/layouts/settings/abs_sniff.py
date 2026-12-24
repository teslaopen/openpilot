"""ABS CAN sniff test, comma 3X. Opened from Settings > Developer.

Staged 1-5 mph listen-only recorder. Each stage starts only on an
explicit tap, and the next stage unlocks only after the user confirms
the previous stage completed safely. Logic lives in ui/lib/abs_sniff.py
(shared with comma 4); this page only draws and forwards taps.
"""
import raylib_nb as rl

from openpilot.selfdrive.ui.lib.abs_sniff import MS_TO_MPH, SAFETY_LINES, STAGES, AbsSniffTest
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle

MARGIN = 50
LEFT_WIDTH = 640
GAP = 50
BACKGROUND = rl.Color(0, 0, 0, 255)
CARD = rl.Color(41, 41, 41, 255)
WHITE = rl.Color(255, 255, 255, 255)
MUTED = rl.Color(170, 170, 170, 255)
GREEN = rl.Color(80, 200, 110, 255)
AMBER = rl.Color(255, 180, 60, 255)
RED = rl.Color(240, 80, 80, 255)
STATUS_COLORS = {"done": GREEN, "current": WHITE, "locked": MUTED, "aborted": AMBER, "not safe": RED}
STATUS_MARKS = {"done": "done", "current": "next", "locked": "locked", "aborted": "aborted", "not safe": "stopped"}


def live_speed_mph() -> float:
  if ui_state.started and ui_state.sm.alive["carState"]:
    return ui_state.sm["carState"].vEgoRaw * MS_TO_MPH
  return 0.0


class AbsSniffPage(Widget):
  def __init__(self):
    super().__init__()
    self._test = AbsSniffTest(speed_mph_fn=live_speed_mph)
    self._restart_armed = False
    self._bold = gui_app.font(FontWeight.BOLD)
    self._medium = gui_app.font(FontWeight.MEDIUM)
    self._normal = gui_app.font(FontWeight.NORMAL)

    self._primary_btn = self._child(Button(lambda: self._primary_label(), self._on_primary,
                                           font_size=46, font_weight=FontWeight.BOLD,
                                           button_style=ButtonStyle.PRIMARY, border_radius=20))
    self._not_safe_btn = self._child(Button("Not safe — stop test", self._on_not_safe,
                                            font_size=44, button_style=ButtonStyle.DANGER, border_radius=20))
    self._abort_btn = self._child(Button("Abort", self._on_abort, font_size=52,
                                         font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=20))
    self._marker_on_btn = self._child(Button("Brake pressed", lambda: self._test.marker("brake_pressed"),
                                             font_size=40, border_radius=20))
    self._marker_off_btn = self._child(Button("Brake released", lambda: self._test.marker("brake_released"),
                                              font_size=40, border_radius=20))
    self._close_btn = self._child(Button("Close", self._on_close, font_size=48, border_radius=20))

  @property
  def covers_screen(self) -> bool:
    return True

  def hide_event(self):
    # Leaving the page stops recording and unlocks nothing.
    self._test.close()
    super().hide_event()

  # ----- actions -----
  def _primary_label(self) -> str:
    state = self._test.state
    if state == "safety":
      return "I understand — start Stage 1 setup"
    if state == "ready":
      return f"Start: {self._test.stage.title}"
    if state == "recording":
      return "End stage"
    if state == "confirm":
      return "Completed safely — unlock next"
    if self._restart_armed:
      return "Tap again to restart whole test"
    return "Restart whole test"

  def _on_primary(self):
    test = self._test
    if test.state == "safety":
      test.accept_safety()
    elif test.state == "ready":
      test.start_stage()
    elif test.state == "recording":
      test.end_stage()
    elif test.state == "confirm":
      test.confirm_safe()
    elif self._restart_armed:
      self._restart_armed = False
      test.restart()
    else:
      self._restart_armed = True

  def _on_not_safe(self):
    self._test.confirm_not_safe()

  def _on_abort(self):
    self._test.abort()

  def _on_close(self):
    self._test.close()
    gui_app.pop_widget()

  # ----- drawing -----
  def _text(self, text, x, y, size, color=WHITE, font=None, width=None, right=False):
    font = font or self._normal
    for line in (wrap_text(font, text, size, int(width)) if width else [text]):
      extent = measure_text_cached(font, line, size)
      rl.draw_text_ex(font, line, rl.Vector2(x - extent.x if right else x, y), size, 0, color)
      y += extent.y
    return y

  def _render(self, _):
    self._test.update()
    rl.draw_rectangle_rec(self._rect, BACKGROUND)
    x, y = self._rect.x + MARGIN, self._rect.y + MARGIN - 10
    self._render_checklist(x, y)
    right = x + LEFT_WIDTH + GAP
    width = self._rect.x + self._rect.width - MARGIN - right
    if self._test.state in ("done", "stopped"):
      self._render_summary(right, y, width)
    elif self._test.state == "safety":
      self._render_safety(right, y, width)
    else:
      self._render_stage(right, y, width)
    self._render_buttons(right, width)

  def _render_checklist(self, x, y):
    y = self._text("ABS sniff test", x, y, 64, font=self._bold)
    y = self._text("Listen-only. Records, never sends.", x, y + 4, 36, MUTED, width=LEFT_WIDTH)
    y += 26
    for index, stage in enumerate(STAGES):
      status = self._test.stage_status(index)
      if status == "current":
        rl.draw_rectangle_rounded(rl.Rectangle(x - 16, y - 6, LEFT_WIDTH + 32, 86), 0.18, 10, CARD)
      self._text(f"{index + 1}. {stage.title}", x, y, 42,
                 STATUS_COLORS.get(status, WHITE), self._medium, width=LEFT_WIDTH - 150)
      self._text(STATUS_MARKS.get(status, status), x + LEFT_WIDTH, y + 4, 36,
                 STATUS_COLORS.get(status, MUTED), right=True)
      y += 92

  def _render_safety(self, x, y, width):
    y = self._text("Before you start", x, y, 74, font=self._bold)
    y += 24
    for line in SAFETY_LINES:
      y = self._text("•  " + line, x, y, 42, width=width)
      y += 12
    self._text("Stages: parked baseline, parked brake sweep, 1-5 mph brake tests, 3 mph no-brake control.",
               x, y + 8, 38, MUTED, width=width)

  def _render_stage(self, x, y, width):
    test = self._test
    stage = test.stage
    y = self._text(f"Stage {test.stage_index + 1} of {len(STAGES)}: {stage.title}", x, y, 60, font=self._bold, width=width)
    y = self._text(stage.instruction, x, y + 8, 42, MUTED, width=width)
    y += 18
    speed = test.speed_mph()
    state = test.speed_state()
    color = GREEN if state == "in band" else (RED if state == "too fast" else AMBER)
    self._text(f"{speed:.1f}", x, y, 210, color, self._bold)
    low, high = stage.band
    band = f"target {low:.1f}–{high:.1f} mph" if stage.target_mph is not None else "stay parked (under 0.5 mph)"
    self._text("mph", x + 430, y + 128, 64, MUTED, self._medium)
    y += 228
    if test.recording and state == "too fast":
      y = self._text("TOO FAST for this stage — slow down, or Abort. Frames are flagged over-speed.",
                     x, y, 52, RED, self._bold, width=width)
    else:
      y = self._text(band + ("  •  RECORDING" if test.recording else "  •  not recording yet"),
                     x, y, 48, color if test.recording else MUTED, self._medium, width=width)
    y += 14
    result = test.results[test.stage_index]
    details = f"Stage time {test.elapsed_s():.0f} s   •   frames this stage {result.frames}   •   total {test.total_frames}"
    if stage.duration_s is not None and test.recording:
      details += f"   •   auto-ends at {stage.duration_s:.0f} s"
    y = self._text(details, x, y, 40, MUTED, width=width)
    if test.note:
      self._text(test.note, x, y + 10, 42, AMBER, width=width)

  def _render_summary(self, x, y, width):
    test = self._test
    title = "Test complete" if test.state == "done" else "Test stopped"
    y = self._text(title, x, y, 68, GREEN if test.state == "done" else RED, self._bold)
    summary = test.summary()
    y = self._text(f"Total frames {summary['total_frames']}   •   session {summary['session_seconds']:.0f} s",
                   x, y + 6, 42, MUTED, width=width)
    y += 12
    for line in test.summary_lines()[len(STAGES) + 1:]:
      y = self._text(line, x, y, 36, AMBER if "EXPECTED ABSENT" in line and "PRESENT" in line else WHITE, width=width)
      y += 4

  def _render_buttons(self, x, width):
    state = self._test.state
    bottom = self._rect.y + self._rect.height - MARGIN
    if state == "recording":
      # Marker / end / abort row, all big, abort always visible.
      w = (width - 3 * 24) / 4
      self._marker_on_btn.render(rl.Rectangle(x, bottom - 130, w, 130))
      self._marker_off_btn.render(rl.Rectangle(x + w + 24, bottom - 130, w, 130))
      self._primary_btn.render(rl.Rectangle(x + 2 * (w + 24), bottom - 130, w, 130))
      self._abort_btn.render(rl.Rectangle(x + 3 * (w + 24), bottom - 130, w, 130))
    elif state == "confirm":
      # Stacked full-width: both choices big and fully readable.
      self._primary_btn.render(rl.Rectangle(x, bottom - 248, width, 112))
      self._not_safe_btn.render(rl.Rectangle(x, bottom - 120, width, 112))
    else:
      self._primary_btn.render(rl.Rectangle(x, bottom - 130, width - 274, 130))
      self._close_btn.render(rl.Rectangle(x + width - 250, bottom - 130, 250, 130))


class DiscWipePage(Widget):
  """Disc-wipe passive log, comma 3X. Separate from the staged test:
  natural wipe needs wet highway driving, so this run is not locked
  behind the 1-5 mph stages and unlocks nothing. Listen-only."""

  def __init__(self):
    super().__init__()
    from openpilot.selfdrive.ui.lib.abs_sniff import DISC_WIPE_INSTRUCTION_LINES, DISC_WIPE_MARKERS, DiscWipePassiveRun
    self._lines = DISC_WIPE_INSTRUCTION_LINES
    self._run = DiscWipePassiveRun(speed_mph_fn=live_speed_mph)
    self._bold = gui_app.font(FontWeight.BOLD)
    self._medium = gui_app.font(FontWeight.MEDIUM)
    self._normal = gui_app.font(FontWeight.NORMAL)
    self._primary_btn = self._child(Button(lambda: self._primary_label(), self._on_primary,
                                           font_size=48, font_weight=FontWeight.BOLD,
                                           button_style=ButtonStyle.PRIMARY, border_radius=20))
    self._abort_btn = self._child(Button("Abort", lambda: self._run.abort(), font_size=48,
                                         font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=20))
    self._close_btn = self._child(Button("Close", self._on_close, font_size=48, border_radius=20))
    self._marker_btns = [self._child(Button(label, (lambda name: lambda: self._run.marker(name))(name),
                                            font_size=40, border_radius=20))
                         for name, label in DISC_WIPE_MARKERS]

  @property
  def covers_screen(self) -> bool:
    return True

  def hide_event(self):
    self._run.close()
    super().hide_event()

  def _primary_label(self) -> str:
    if self._run.state == "instructions":
      return "Start disc-wipe passive log"
    if self._run.recording:
      return "End run"
    return "Close"

  def _on_primary(self):
    if self._run.state == "instructions":
      self._run.start()
    elif self._run.recording:
      self._run.end()
    else:
      self._on_close()

  def _on_close(self):
    self._run.close()
    gui_app.pop_widget()

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None):
    font = font or self._normal
    for line in (wrap_text(font, text, size, int(width)) if width else [text]):
      extent = measure_text_cached(font, line, size)
      rl.draw_text_ex(font, line, rl.Vector2(x, y), size, 0, color)
      y += extent.y
    return y

  def _render(self, _):
    self._run.update()
    rl.draw_rectangle_rec(self._rect, BACKGROUND)
    x, y = self._rect.x + MARGIN, self._rect.y + MARGIN - 10
    width = self._rect.width - 2 * MARGIN
    bottom = self._rect.y + self._rect.height - MARGIN
    run = self._run
    if run.state == "instructions":
      y = self._text("Disc wipe passive log (wet highway)", x, y, 68, font=self._bold, width=width)
      y += 20
      for line in self._lines:
        y = self._text("•  " + line, x, y, 42, width=width)
        y += 14
      self._primary_btn.render(rl.Rectangle(x, bottom - 130, width - 274, 130))
      self._close_btn.render(rl.Rectangle(x + width - 250, bottom - 130, 250, 130))
    elif run.recording:
      y = self._text("RECORDING disc-wipe passive log", x, y, 64, RED, self._bold, width=width)
      elapsed = int(run.elapsed_s())
      counts = run.counts
      y = self._text(f"Elapsed {elapsed // 60}:{elapsed % 60:02d}   •   speed {run.speed_mph():.0f} mph   •   "
                     f"frames {run.total_frames}   •   markers {len(run.markers)}",
                     x, y + 10, 56, WHITE, self._medium, width=width)
      y = self._text(f"0x208 wipe request x{counts[0x208]}   •   0x135 wipe-active/flags x{counts[0x135]}   •   "
                     f"0x145 pressure x{counts[0x145]}",
                     x, y + 8, 48, AMBER, self._medium, width=width)
      y = self._text("Passenger: tap a marker when conditions change. Driver only drives. "
                     "Suggested about 20 minutes or 3 wipe events.",
                     x, y + 8, 42, MUTED, width=width)
      # Marker grid: 4 + 3, then End / Abort row. All big targets.
      grid_y = bottom - 130 - 24 - 2 * 118 - 20
      w = (width - 3 * 24) / 4
      for i, btn in enumerate(self._marker_btns):
        row, col = divmod(i, 4)
        btn.render(rl.Rectangle(x + col * (w + 24), grid_y + row * 118, w, 104))
      self._primary_btn.render(rl.Rectangle(x, bottom - 130, width - 424, 130))
      self._abort_btn.render(rl.Rectangle(x + width - 400, bottom - 130, 400, 130))
    else:
      title = "Disc-wipe log complete" if run.state == "done" else "Disc-wipe log aborted"
      y = self._text(title, x, y, 68, GREEN if run.state == "done" else RED, self._bold, width=width)
      y += 16
      for line in run.summary_lines():
        y = self._text(line, x, y, 40, width=width)
        y += 6
      self._primary_btn.render(rl.Rectangle(x, bottom - 130, width, 130))



class AbsEventPage(Widget):
  """One gated ABS/stability pressure-event test, comma 3X.

  Used for hill hold, traction control, diagnostic bleed sniff, and
  true ABS stop. Same rules as the staged test: each stage starts only
  on an explicit tap, next stage unlocks only after the user confirms
  the previous completed safely, abort never unlocks. Listen-only;
  logic in ui/lib/abs_sniff.py (AbsEventTest), shared with comma 4.
  """

  def __init__(self, sequence_id: str):
    super().__init__()
    from openpilot.selfdrive.ui.lib.abs_sniff import AbsEventTest
    self._test = AbsEventTest(sequence_id, speed_mph_fn=live_speed_mph)
    self._restart_armed = False
    self._bold = gui_app.font(FontWeight.BOLD)
    self._medium = gui_app.font(FontWeight.MEDIUM)
    self._normal = gui_app.font(FontWeight.NORMAL)
    self._primary_btn = self._child(Button(lambda: self._primary_label(), self._on_primary,
                                           font_size=46, font_weight=FontWeight.BOLD,
                                           button_style=ButtonStyle.PRIMARY, border_radius=20))
    self._not_safe_btn = self._child(Button("Not safe — stop test", lambda: self._test.confirm_not_safe(),
                                            font_size=44, button_style=ButtonStyle.DANGER, border_radius=20))
    self._abort_btn = self._child(Button("Abort", lambda: self._test.abort(), font_size=52,
                                         font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=20))
    self._close_btn = self._child(Button("Close", self._on_close, font_size=48, border_radius=20))
    # Marker buttons are rebuilt per stage from the stage definition;
    # six slots cover the largest marker set (traction).
    self._marker_btns = []
    for slot in range(6):
      btn = self._child(Button(lambda slot=slot: self._marker_label(slot),
                               (lambda slot: lambda: self._on_marker(slot))(slot),
                               font_size=40, border_radius=20))
      self._marker_btns.append(btn)

  @property
  def covers_screen(self) -> bool:
    return True

  def hide_event(self):
    self._test.close()
    super().hide_event()

  def _marker_label(self, slot: int) -> str:
    markers = self._test.stage.markers
    return markers[slot][1] if slot < len(markers) else ""

  def _on_marker(self, slot: int):
    markers = self._test.stage.markers
    if slot < len(markers):
      self._test.marker(markers[slot][0])

  def _primary_label(self) -> str:
    state = self._test.state
    if state == "safety":
      return "I understand — stage 1 setup"
    if state == "ready":
      return f"Start: {self._test.stage.title}"
    if state == "recording":
      return "End stage"
    if state == "confirm":
      return "Completed safely — unlock next"
    if self._restart_armed:
      return "Tap again to restart whole test"
    return "Restart whole test"

  def _on_primary(self):
    test = self._test
    if test.state == "safety":
      test.accept_safety()
    elif test.state == "ready":
      test.start_stage()
    elif test.state == "recording":
      test.end_stage()
    elif test.state == "confirm":
      test.confirm_safe()
    elif self._restart_armed:
      self._restart_armed = False
      test.restart()
    else:
      self._restart_armed = True

  def _on_close(self):
    self._test.close()
    gui_app.pop_widget()

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None, right=False):
    font = font or self._normal
    for line in (wrap_text(font, text, size, int(width)) if width else [text]):
      extent = measure_text_cached(font, line, size)
      rl.draw_text_ex(font, line, rl.Vector2(x - extent.x if right else x, y), size, 0, color)
      y += extent.y
    return y

  def _render(self, _):
    self._test.update()
    rl.draw_rectangle_rec(self._rect, BACKGROUND)
    x, y = self._rect.x + MARGIN, self._rect.y + MARGIN - 10
    self._render_checklist(x, y)
    right = x + LEFT_WIDTH + GAP
    width = self._rect.x + self._rect.width - MARGIN - right
    if self._test.state in ("done", "stopped"):
      self._render_summary(right, y, width)
    elif self._test.state == "safety":
      self._render_safety(right, y, width)
    else:
      self._render_stage(right, y, width)
    self._render_buttons(right, width)

  def _render_checklist(self, x, y):
    seq = self._test.sequence
    y = self._text(seq.title, x, y, 56, font=self._bold, width=LEFT_WIDTH)
    y = self._text("Listen-only. Records, never sends.", x, y + 4, 36, MUTED, width=LEFT_WIDTH)
    y += 26
    for index, stage in enumerate(seq.stages):
      status = self._test.stage_status(index)
      if status == "current":
        rl.draw_rectangle_rounded(rl.Rectangle(x - 16, y - 6, LEFT_WIDTH + 32, 86), 0.18, 10, CARD)
      self._text(f"{index + 1}. {stage.title}", x, y, 38,
                 STATUS_COLORS.get(status, WHITE), self._medium, width=LEFT_WIDTH - 150)
      self._text(STATUS_MARKS.get(status, status), x + LEFT_WIDTH, y + 4, 36,
                 STATUS_COLORS.get(status, MUTED), right=True)
      y += 92

  def _render_safety(self, x, y, width):
    y = self._text("Before you start", x, y, 68, font=self._bold)
    y = self._text(self._test.sequence.purpose, x, y + 8, 40, AMBER, width=width)
    y += 14
    for line in self._test.sequence.safety_lines:
      y = self._text("•  " + line, x, y, 38, width=width)
      y += 10

  def _render_stage(self, x, y, width):
    test = self._test
    stage = test.stage
    stages = test.sequence.stages
    y = self._text(f"Stage {test.stage_index + 1} of {len(stages)}: {stage.title}",
                   x, y, 56, font=self._bold, width=width)
    y = self._text(stage.instruction, x, y + 8, 40, MUTED, width=width)
    y += 14
    speed = test.speed_mph()
    too_fast = test.speed_state() == "too fast"
    color = RED if too_fast else GREEN
    self._text(f"{speed:.1f}", x, y, 180, color, self._bold)
    self._text("mph", x + 380, y + 110, 60, MUTED, self._medium)
    ceiling = stage.ceiling_mph
    target = f"target about {stage.target_mph:.0f} mph  •  " if stage.target_mph else ""
    limit = f"ceiling {ceiling:.0f} mph" if ceiling is not None else "no speed ceiling"
    y += 196
    if test.recording and too_fast:
      y = self._text("TOO FAST for this stage — slow down / lift off, or Abort. Frames are flagged over-speed.",
                     x, y, 50, RED, self._bold, width=width)
    else:
      y = self._text(target + limit + ("  •  RECORDING" if test.recording else "  •  not recording yet"),
                     x, y, 46, color if test.recording else MUTED, self._medium, width=width)
    y += 12
    result = test.results[test.stage_index]
    counts = test.counts
    y = self._text(f"Stage time {test.elapsed_s():.0f} s  •  frames this stage {result.frames}  •  total {test.total_frames}  •  "
                   f"0x135 x{counts[0x135]}  0x145 x{counts[0x145]}  0x208 x{counts[0x208]}",
                   x, y, 38, MUTED, width=width)
    if test.note:
      self._text(test.note, x, y + 10, 42, AMBER, width=width)

  def _render_summary(self, x, y, width):
    test = self._test
    title = "Test complete" if test.state == "done" else "Test stopped"
    y = self._text(title, x, y, 68, GREEN if test.state == "done" else RED, self._bold)
    y += 10
    for line in test.summary_lines():
      if y > self._rect.y + self._rect.height - 210:
        y = self._text("... full summary is in the log file.", x, y, 36, MUTED, width=width)
        break
      y = self._text(line, x, y, 34, AMBER if "EXPECTED ABSENT" in line and "PRESENT" in line else WHITE, width=width)
      y += 4

  def _render_buttons(self, x, width):
    state = self._test.state
    bottom = self._rect.y + self._rect.height - MARGIN
    if state == "recording":
      markers = self._test.stage.markers
      cols = 3 if len(markers) > 2 else max(1, len(markers))
      rows = (len(markers) + cols - 1) // cols
      w = (width - (cols - 1) * 24) / cols
      grid_y = bottom - 130 - 24 - rows * 112
      for slot in range(len(markers)):
        row, col = divmod(slot, cols)
        self._marker_btns[slot].render(rl.Rectangle(x + col * (w + 24), grid_y + row * 112, w, 100))
      self._primary_btn.render(rl.Rectangle(x, bottom - 130, width - 424, 130))
      self._abort_btn.render(rl.Rectangle(x + width - 400, bottom - 130, 400, 130))
    elif state == "confirm":
      self._primary_btn.render(rl.Rectangle(x, bottom - 248, width, 112))
      self._not_safe_btn.render(rl.Rectangle(x, bottom - 120, width, 112))
    else:
      self._primary_btn.render(rl.Rectangle(x, bottom - 130, width - 274, 130))
      self._close_btn.render(rl.Rectangle(x + width - 250, bottom - 130, 250, 130))
