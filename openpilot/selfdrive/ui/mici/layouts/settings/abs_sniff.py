"""ABS CAN sniff test, comma 4 (536x240). Opened from settings > developer.

Same staged, gated, listen-only test as the comma 3X page; logic is
shared in ui/lib/abs_sniff.py. Swipe down to close (closing while
recording aborts the stage and unlocks nothing).
"""
import raylib_nb as rl

from openpilot.selfdrive.ui.lib.abs_sniff import STAGES, AbsSniffTest
from openpilot.selfdrive.ui.layouts.settings.abs_sniff import live_speed_mph
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.nav_widget import NavWidget

WHITE = rl.Color(255, 255, 255, 230)
MUTED = rl.Color(0xAA, 0xAA, 0xAA, 255)
GREEN = rl.Color(80, 200, 110, 255)
AMBER = rl.Color(255, 180, 60, 255)
RED = rl.Color(240, 80, 80, 255)
MARGIN = 20
BUTTON_Y = 164
BUTTON_H = 62
SHORT_TITLES = {
  "parked_baseline": "parked baseline",
  "parked_brake": "parked brake sweep",
  "brake_1mph": "1 mph brake",
  "brake_2mph": "2 mph brake",
  "brake_3mph": "3 mph brake",
  "brake_4mph": "4 mph brake",
  "brake_5mph": "5 mph brake",
  "control_3mph": "control 3 mph, no brake",
}
SHORT_INSTRUCTIONS = {
  "parked_baseline": "parked, foot off brake, touch nothing. auto-ends at 30s.",
  "parked_brake": "parked: slow press, hold hard, slow release, twice. tap brake on/off markers.",
  "control_3mph": "roll 3 mph, no brake pedal. coast/regen to stop.",
}


class AbsSniffLayoutMici(NavWidget):
  def __init__(self):
    super().__init__()
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))
    self._test = AbsSniffTest(speed_mph_fn=live_speed_mph)
    self._restart_armed = False
    self._bold = gui_app.font(FontWeight.BOLD)
    self._roman = gui_app.font(FontWeight.ROMAN)

    self._primary_btn = self._child(Button(lambda: self._primary_label(), self._on_primary,
                                           font_size=24, font_weight=FontWeight.BOLD,
                                           button_style=ButtonStyle.PRIMARY, border_radius=18))
    self._not_safe_btn = self._child(Button("not safe — stop", self._on_not_safe,
                                            font_size=26, button_style=ButtonStyle.DANGER, border_radius=18))
    self._abort_btn = self._child(Button("abort", self._on_abort, font_size=26,
                                         font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=18))
    self._marker_on_btn = self._child(Button("brake on", lambda: self._test.marker("brake_pressed"),
                                             font_size=24, border_radius=18))
    self._marker_off_btn = self._child(Button("brake off", lambda: self._test.marker("brake_released"),
                                              font_size=24, border_radius=18))

  def hide_event(self):
    self._test.close()
    super().hide_event()

  def _primary_label(self) -> str:
    state = self._test.state
    if state == "safety":
      return "i understand — stage 1 setup"
    if state == "ready":
      return "start: " + SHORT_TITLES.get(self._test.stage.id, self._test.stage.title.lower())
    if state == "recording":
      return "end stage"
    if state == "confirm":
      return "safe — unlock next"
    return "tap again to restart" if self._restart_armed else "restart whole test"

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

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None, max_lines=None):
    font = font or self._roman
    lines = wrap_text(font, text, size, int(width)) if width else [text]
    if max_lines:
      lines = lines[:max_lines]
    for line in lines:
      rl.draw_text_ex(font, line, rl.Vector2(x, y), size, 0, color)
      y += measure_text_cached(font, line, size).y
    return y

  def _render(self, _):
    self._test.update()
    rl.draw_rectangle_rec(self._rect, rl.BLACK)
    width = self._rect.width - 2 * MARGIN
    state = self._test.state
    if state == "safety":
      self._render_safety(width)
    elif state in ("done", "stopped"):
      self._render_summary(width)
    else:
      self._render_stage(width)
    self._render_buttons(width)

  def _render_safety(self, width):
    y = self._text("abs sniff test — listen-only", MARGIN, 8, 32, WHITE, self._bold, width=width)
    text = ("closed private area. passenger taps, driver drives, foot ready. records only, never sends. "
            "each stage unlocks only after you confirm the last was safe.")
    self._text(text, MARGIN, y + 2, 23, MUTED, width=width, max_lines=4)

  def _render_stage(self, width):
    test = self._test
    stage = test.stage
    done = sum(1 for i in range(len(STAGES)) if test.stage_status(i) == "done")
    title = f"{test.stage_index + 1}/{len(STAGES)} {SHORT_TITLES.get(stage.id, stage.title.lower())} · {done} done"
    y = self._text(title, MARGIN, 8, 25, WHITE, self._bold, width=width, max_lines=1)
    short = SHORT_INSTRUCTIONS.get(stage.id)
    if short is None:
      short = f"roll about {stage.target_mph:.0f} mph, brake gently to a full stop."
    y = self._text(short, MARGIN, y, 24, MUTED, width=width, max_lines=2)

    speed = test.speed_mph()
    speed_state = test.speed_state()
    color = GREEN if speed_state == "in band" else (RED if speed_state == "too fast" else AMBER)
    self._text(f"{speed:.1f} mph", MARGIN, 104, 52, color, self._bold)
    low, high = stage.band
    band = f"target {low:.1f}–{high:.1f}" if stage.target_mph is not None else "stay parked"
    status = "RECORDING" if test.recording else "not recording"
    if test.recording and speed_state == "too fast":
      status = "TOO FAST — slow down or abort"
      color = RED
    self._text(f"{band}  •  {status}", MARGIN + 235, 112, 25, color, width=width - 235, max_lines=2)
    result = test.results[test.stage_index]
    self._text(f"{test.elapsed_s():.0f}s  •  {result.frames} frames  •  total {test.total_frames}",
               MARGIN + 235, 140, 23, MUTED, width=width - 235, max_lines=1)

  def _render_summary(self, width):
    test = self._test
    summary = test.summary()
    title = "test complete" if test.state == "done" else "test stopped"
    y = self._text(title, MARGIN, 8, 34, GREEN if test.state == "done" else RED, self._bold, width=width)
    present = ", ".join(summary["present"]) or "none"
    absent = ", ".join(summary["absent"]) or "none"
    y = self._text(f"{summary['total_frames']} frames in {summary['session_seconds']:.0f}s. present: {present}",
                   MARGIN, y + 2, 24, WHITE, width=width, max_lines=2)
    y = self._text(f"absent: {absent}", MARGIN, y, 24, MUTED, width=width, max_lines=2)
    if summary["expected_absent_seen"]:
      y = self._text("expected-absent seen: " + ", ".join(summary["expected_absent_seen"]),
                     MARGIN, y, 24, AMBER, width=width, max_lines=1)
    self._text(f"log: {summary['session_path']}", MARGIN, y, 22, WHITE, width=width, max_lines=2)

  def _render_buttons(self, width):
    state = self._test.state
    if state == "recording":
      w = (width - 3 * 12) / 4
      self._marker_on_btn.render(rl.Rectangle(MARGIN, BUTTON_Y, w, BUTTON_H))
      self._marker_off_btn.render(rl.Rectangle(MARGIN + w + 12, BUTTON_Y, w, BUTTON_H))
      self._primary_btn.render(rl.Rectangle(MARGIN + 2 * (w + 12), BUTTON_Y, w, BUTTON_H))
      self._abort_btn.render(rl.Rectangle(MARGIN + 3 * (w + 12), BUTTON_Y, w, BUTTON_H))
    elif state == "confirm":
      w = (width - 12) / 2
      self._primary_btn.render(rl.Rectangle(MARGIN, BUTTON_Y, w, BUTTON_H))
      self._not_safe_btn.render(rl.Rectangle(MARGIN + w + 12, BUTTON_Y, w, BUTTON_H))
    else:
      self._primary_btn.render(rl.Rectangle(MARGIN, BUTTON_Y, width, BUTTON_H))


DISC_WIPE_SHORT_MARKERS = (
  ("wipers_continuous", "wipers hi"),
  ("wipers_intermittent", "wipers int"),
  ("wipers_off", "wipers off"),
  ("rain_heavier", "rain +"),
  ("rain_lighter", "rain -"),
  ("driver_braked", "braked"),
  ("felt_or_heard", "felt/heard"),
)


class DiscWipeLayoutMici(NavWidget):
  """Disc-wipe passive log, comma 4 (536x240). Independent of the
  staged 1-5 mph test locks. Listen-only; swipe down to close."""

  def __init__(self):
    super().__init__()
    from openpilot.selfdrive.ui.lib.abs_sniff import DiscWipePassiveRun
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))
    self._run = DiscWipePassiveRun(speed_mph_fn=live_speed_mph)
    self._bold = gui_app.font(FontWeight.BOLD)
    self._roman = gui_app.font(FontWeight.ROMAN)
    self._primary_btn = self._child(Button(lambda: self._primary_label(), self._on_primary,
                                           font_size=26, font_weight=FontWeight.BOLD,
                                           button_style=ButtonStyle.PRIMARY, border_radius=18))
    self._abort_btn = self._child(Button("abort", lambda: self._run.abort(), font_size=26,
                                         font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=18))
    self._marker_btns = [self._child(Button(label, (lambda name: lambda: self._run.marker(name))(name),
                                            font_size=21, border_radius=14))
                         for name, label in DISC_WIPE_SHORT_MARKERS]

  def hide_event(self):
    self._run.close()
    super().hide_event()

  def _primary_label(self) -> str:
    if self._run.state == "instructions":
      return "start disc-wipe log"
    if self._run.recording:
      return "end run"
    return "close"

  def _on_primary(self):
    if self._run.state == "instructions":
      self._run.start()
    elif self._run.recording:
      self._run.end()
    else:
      self._run.close()
      gui_app.pop_widget()

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None, max_lines=None):
    font = font or self._roman
    lines = wrap_text(font, text, size, int(width)) if width else [text]
    if max_lines:
      lines = lines[:max_lines]
    for line in lines:
      rl.draw_text_ex(font, line, rl.Vector2(x, y), size, 0, color)
      y += measure_text_cached(font, line, size).y
    return y

  def _render(self, _):
    self._run.update()
    rl.draw_rectangle_rec(self._rect, rl.BLACK)
    width = self._rect.width - 2 * MARGIN
    run = self._run
    if run.state == "instructions":
      y = self._text("disc wipe log — wet highway", MARGIN, 8, 30, WHITE, self._bold, width=width, max_lines=1)
      text = ("rain/wet road, wipers continuous, steady above about 45 mph where legal, little braking. "
              "passenger taps markers, driver drives. listen-only, never sends, cannot start a wipe. "
              "about 20 min or 3 wipes. dry wipers-off run = control.")
      self._text(text, MARGIN, y + 2, 23, MUTED, width=width, max_lines=5)
      self._primary_btn.render(rl.Rectangle(MARGIN, BUTTON_Y, width, BUTTON_H))
    elif run.recording:
      elapsed = int(run.elapsed_s())
      counts = run.counts
      self._text(f"REC {elapsed // 60}:{elapsed % 60:02d} · {run.speed_mph():.0f} mph · {run.total_frames} fr",
                 MARGIN, 6, 27, RED, self._bold, width=width, max_lines=1)
      self._text(f"208 x{counts[0x208]} · 135 x{counts[0x135]} · 145 x{counts[0x145]} · markers {len(run.markers)}",
                 MARGIN, 38, 24, AMBER, width=width, max_lines=1)
      # Marker grid 4 + 3, then end/abort. Small screen: short labels.
      w = (width - 3 * 8) / 4
      for i, btn in enumerate(self._marker_btns):
        row, col = divmod(i, 4)
        btn.render(rl.Rectangle(MARGIN + col * (w + 8), 68 + row * 48, w, 42))
      bw = (width - 12) / 2
      self._primary_btn.render(rl.Rectangle(MARGIN, 168, bw, 56))
      self._abort_btn.render(rl.Rectangle(MARGIN + bw + 12, 168, bw, 56))
    else:
      title = "disc-wipe log done" if run.state == "done" else "disc-wipe log aborted"
      y = self._text(title, MARGIN, 8, 32, GREEN if run.state == "done" else RED, self._bold, width=width, max_lines=1)
      summary = run.summary()
      decoded = summary["decoded_unity_layout_unproven"]
      y = self._text(f"{summary['duration_s']:.0f}s · {summary['total_frames']} frames · max {summary['max_speed_mph']} mph · "
                     f"mean {summary['mean_speed_mph']} mph", MARGIN, y + 2, 23, WHITE, width=width, max_lines=2)
      y = self._text(f"present: {', '.join(summary['present']) or 'none'}", MARGIN, y, 23, WHITE, width=width, max_lines=2)
      y = self._text(f"requests {len(decoded['request_events'])} · wipe-active {len(decoded['wipe_active_events'])} "
                     f"(decoded layout unproven)", MARGIN, y, 23, AMBER, width=width, max_lines=2)
      self._text(f"log: {summary['session_path']}", MARGIN, y, 21, MUTED, width=width, max_lines=2)
      self._primary_btn.render(rl.Rectangle(MARGIN, BUTTON_Y, width, BUTTON_H))



class AbsEventLayoutMici(NavWidget):
  """One gated ABS/stability pressure-event test, comma 4 (536x240).

  Hill hold / traction / diagnostic bleed sniff / true ABS stop.
  Same gated listen-only logic as comma 3X (AbsEventTest in
  ui/lib/abs_sniff.py); short labels only. Swipe down to close
  (closing while recording aborts and unlocks nothing).
  """

  def __init__(self, sequence_id: str):
    super().__init__()
    from openpilot.selfdrive.ui.lib.abs_sniff import AbsEventTest
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))
    self._test = AbsEventTest(sequence_id, speed_mph_fn=live_speed_mph)
    self._restart_armed = False
    self._bold = gui_app.font(FontWeight.BOLD)
    self._roman = gui_app.font(FontWeight.ROMAN)
    self._primary_btn = self._child(Button(lambda: self._primary_label(), self._on_primary,
                                           font_size=24, font_weight=FontWeight.BOLD,
                                           button_style=ButtonStyle.PRIMARY, border_radius=18))
    self._not_safe_btn = self._child(Button("not safe — stop", lambda: self._test.confirm_not_safe(),
                                            font_size=24, button_style=ButtonStyle.DANGER, border_radius=18))
    self._abort_btn = self._child(Button("abort", lambda: self._test.abort(), font_size=26,
                                         font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=18))
    self._marker_btns = []
    for slot in range(6):
      btn = self._child(Button(lambda slot=slot: self._marker_label(slot),
                               (lambda slot: lambda: self._on_marker(slot))(slot),
                               font_size=20, border_radius=14))
      self._marker_btns.append(btn)

  def hide_event(self):
    self._test.close()
    super().hide_event()

  def _marker_label(self, slot: int) -> str:
    markers = self._test.stage.markers
    return markers[slot][2] if slot < len(markers) else ""

  def _on_marker(self, slot: int):
    markers = self._test.stage.markers
    if slot < len(markers):
      self._test.marker(markers[slot][0])

  def _primary_label(self) -> str:
    state = self._test.state
    if state == "safety":
      return "i understand — stage 1 setup"
    if state == "ready":
      return "start: " + self._test.stage.short_title
    if state == "recording":
      return "end stage"
    if state == "confirm":
      return "safe — unlock next"
    return "tap again to restart" if self._restart_armed else "restart whole test"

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

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None, max_lines=None):
    font = font or self._roman
    lines = wrap_text(font, text, size, int(width)) if width else [text]
    if max_lines:
      lines = lines[:max_lines]
    for line in lines:
      rl.draw_text_ex(font, line, rl.Vector2(x, y), size, 0, color)
      y += measure_text_cached(font, line, size).y
    return y

  def _render(self, _):
    self._test.update()
    rl.draw_rectangle_rec(self._rect, rl.BLACK)
    width = self._rect.width - 2 * MARGIN
    state = self._test.state
    if state == "safety":
      self._render_safety(width)
    elif state in ("done", "stopped"):
      self._render_summary(width)
    else:
      self._render_stage(width)
    self._render_buttons(width)

  def _render_safety(self, width):
    seq = self._test.sequence
    y = self._text(f"{seq.short_title} — listen-only", MARGIN, 8, 30, WHITE, self._bold, width=width, max_lines=1)
    self._text(seq.short_safety, MARGIN, y + 2, 21, MUTED, width=width, max_lines=5)

  def _render_stage(self, width):
    test = self._test
    stage = test.stage
    stages = test.sequence.stages
    done = sum(1 for i in range(len(stages)) if test.stage_status(i) == "done")
    title = f"{test.stage_index + 1}/{len(stages)} {stage.short_title} · {done} done"
    y = self._text(title, MARGIN, 6, 25, WHITE, self._bold, width=width, max_lines=1)
    # While recording the marker grid owns the lower half: one instruction
    # line only, so speed/status never overlap the marker buttons.
    y = self._text(stage.short_instruction, MARGIN, y, 21, MUTED, width=width,
                   max_lines=1 if test.recording else 2)
    speed = test.speed_mph()
    too_fast = test.speed_state() == "too fast"
    color = RED if too_fast else GREEN
    ceiling = f"max {stage.ceiling_mph:.0f}" if stage.ceiling_mph is not None else ""
    target = f"target {stage.target_mph:.0f} · " if stage.target_mph else ""
    status = "TOO FAST — slow/lift or abort" if (test.recording and too_fast) else (
      "RECORDING" if test.recording else "not recording")
    result = test.results[test.stage_index]
    self._text(f"{speed:.1f} mph", MARGIN, y + 2, 34 if test.recording else 40, color, self._bold)
    self._text(f"{target}{ceiling} · {status}", MARGIN + 190, y + 6, 22, color, width=width - 190, max_lines=1)
    self._text(f"{test.elapsed_s():.0f}s · {result.frames} fr · total {test.total_frames}",
               MARGIN + 190, y + 32, 21, MUTED, width=width - 190, max_lines=1)

  def _render_summary(self, width):
    test = self._test
    summary = test.summary()
    title = f"{test.sequence.short_title} complete" if test.state == "done" else f"{test.sequence.short_title} stopped"
    y = self._text(title, MARGIN, 8, 30, GREEN if test.state == "done" else RED, self._bold, width=width, max_lines=1)
    y = self._text(f"{summary['total_frames']} frames in {summary['session_seconds']:.0f}s. "
                   f"present: {', '.join(summary['present']) or 'none'}",
                   MARGIN, y + 2, 22, WHITE, width=width, max_lines=2)
    intervals = "; ".join(f"{i['from']}->{i['to']} {i['seconds']}s" for i in summary["marker_intervals"])
    if intervals:
      y = self._text(intervals, MARGIN, y, 21, AMBER, width=width, max_lines=2)
    if summary["expected_absent_seen"]:
      y = self._text("expected-absent seen: " + ", ".join(summary["expected_absent_seen"]),
                     MARGIN, y, 21, AMBER, width=width, max_lines=1)
    self._text(f"log: {summary['session_path']}", MARGIN, y, 20, MUTED, width=width, max_lines=2)

  def _render_buttons(self, width):
    state = self._test.state
    if state == "recording":
      markers = self._test.stage.markers
      cols = 3 if len(markers) > 2 else max(1, len(markers))
      w = (width - (cols - 1) * 8) / cols
      for slot in range(len(markers)):
        row, col = divmod(slot, cols)
        self._marker_btns[slot].render(rl.Rectangle(MARGIN + col * (w + 8), 100 + row * 36, w, 32))
      bw = (width - 12) / 2
      self._primary_btn.render(rl.Rectangle(MARGIN, 176, bw, 52))
      self._abort_btn.render(rl.Rectangle(MARGIN + bw + 12, 176, bw, 52))
    elif state == "confirm":
      w = (width - 12) / 2
      self._primary_btn.render(rl.Rectangle(MARGIN, BUTTON_Y, w, BUTTON_H))
      self._not_safe_btn.render(rl.Rectangle(MARGIN + w + 12, BUTTON_Y, w, BUTTON_H))
    else:
      self._primary_btn.render(rl.Rectangle(MARGIN, BUTTON_Y, width, BUTTON_H))
