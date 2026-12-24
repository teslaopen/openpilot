"""Speed tests and tuning, comma 3X. Opened from Settings > Developer."""
import raylib_nb as rl

from openpilot.selfdrive.ui.lib.speed_tests import FIVE_DOWN, HAS_TUNE, MEASURED, MEASURED_LABELS, TASTE, SpeedTests
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from opendbc.car.tesla.preap.speed_test import TESTS as ALL_TESTS

MARGIN = 60
LEFT_WIDTH = 660
GAP = 60
BACKGROUND = rl.Color(0, 0, 0, 255)
CARD = rl.Color(41, 41, 41, 255)
WHITE = rl.Color(255, 255, 255, 255)
MUTED = rl.Color(170, 170, 170, 255)
GREEN = rl.Color(80, 200, 110, 255)
AMBER = rl.Color(255, 180, 60, 255)
STATE_COLORS = {"waiting": AMBER, "ready": GREEN, "starting": GREEN, "running": GREEN, "ended": AMBER, "done": GREEN}


class SpeedTestsPage(Widget):
  def __init__(self):
    super().__init__()
    self._tests = SpeedTests()
    self._page = "tests"
    self._bold = gui_app.font(FontWeight.BOLD)
    self._medium = gui_app.font(FontWeight.MEDIUM)
    self._normal = gui_app.font(FontWeight.NORMAL)

    can_start = lambda: not self._tests.unavailable() and not self._tests.busy  # noqa: E731
    self._stop_btn = self._child(Button("Stop", self._tests.stop, font_size=80, font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=20))
    self._stop_btn.set_enabled(lambda: self._tests.busy)
    self._all_btn = self._child(Button(lambda: "Start missing tests" if self._tests.missing else "Start all again", self._tests.start_missing,
                                       font_size=48, button_style=ButtonStyle.PRIMARY))
    self._all_btn.set_enabled(can_start)
    self._start_btns = []
    for test in self._tests.tests:
      btn = self._child(Button(lambda t=test: "Again" if self._tests.is_done(t) else "Start", lambda i=test.id: self._tests.start(i),
                               font_size=46, button_style=ButtonStyle.PRIMARY))
      btn.set_enabled(can_start)
      self._start_btns.append((test, btn))
    self._page_btn = self._child(Button(lambda: "Results and tuning" if self._page == "tests" else "Back to tests", self._switch, font_size=48))
    self._torque_btn = self._child(Button(lambda: "Results and tuning" if self._page == "torque" else "Motor torque", self._switch_torque, font_size=48))
    self._close_btn = self._child(Button("Close", gui_app.pop_widget, font_size=48))

    off = ui_state.is_offroad
    self._read_btn = self._child(Button(lambda: "Reading the logs..." if self._tests.reading else "Read results", self._tests.read_results,
                                        font_size=46, button_style=ButtonStyle.PRIMARY))
    self._read_btn.set_enabled(lambda: off() and not self._tests.reading)
    self._accept_btn = self._child(Button("Use new values", self._tests.accept, font_size=46, button_style=ButtonStyle.PRIMARY))
    self._accept_btn.set_enabled(lambda: off() and bool(self._tests.proposed()))
    self._reset_btn = self._child(Button("Back to default", self._tests.reset_tune, font_size=46))
    self._reset_btn.set_enabled(off)
    self._nudge_btns = {}
    for name in TASTE:
      pair = tuple(self._child(Button(label, lambda n=name, d=direction: self._tests.nudge(n, d), font_size=60))
                   for label, direction in (("-", -1), ("+", 1)))
      for btn in pair:
        btn.set_enabled(off)
      self._nudge_btns[name] = pair
    self._five_btn = self._child(Button(lambda: "5 mph steps: " + ("on" if self._tests.five_down else "off"),
                                        lambda: self._tests.set_five_down(not self._tests.five_down), font_size=42))
    self._five_btn.set_enabled(off)

  @property
  def covers_screen(self) -> bool:
    return True

  def _switch(self):
    self._page = "tune" if self._page == "tests" else "tests"

  def _switch_torque(self):
    self._page = "tune" if self._page == "torque" else "torque"

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None, right=False):
    """Draws the text, wrapped to width. Returns the y under it."""
    font = font or self._normal
    for line in (wrap_text(font, text, size, int(width)) if width else [text]):
      extent = measure_text_cached(font, line, size)
      rl.draw_text_ex(font, line, rl.Vector2(x - extent.x if right else x, y), size, 0, color)
      y += extent.y
    return y

  def _render(self, _):
    rl.draw_rectangle_rec(self._rect, BACKGROUND)
    x, y = self._rect.x + MARGIN, self._rect.y + MARGIN - 10
    self._render_live(x, y)
    right = x + LEFT_WIDTH + GAP
    width = self._rect.x + self._rect.width - MARGIN - right
    if self._page == "tune":
      self._render_tune(right, y, width)
    elif self._page == "torque":
      self._render_torque(right, y, width)
    else:
      self._render_tests(right, y, width)
    button_y = self._rect.y + self._rect.height - 150
    self._page_btn.render(rl.Rectangle(right, button_y, 510, 105))
    self._torque_btn.render(rl.Rectangle(right + 535, button_y, 510, 105))
    self._close_btn.render(rl.Rectangle(right + width - 250, button_y, 250, 105))

  def _render_live(self, x, y):
    tests = self._tests
    self._text(tests.speed_text(), x, y, 230, font=self._bold)
    self._text(tests.units, x + 6, y + 235, 60, MUTED, self._medium)
    row = y + 318
    for label, value in (("Cruise set", tests.cruise_text()), ("Your max", tests.max_text()), ("Accel, m/s²", tests.accel_text()),
                         ("Motor, Nm", tests.torque_text())):
      self._text(label, x, row, 48, MUTED)
      self._text(value, x + LEFT_WIDTH, row, 52, font=self._medium, right=True)
      row += 60
    title, detail = tests.status()
    top = row + 14
    card = rl.Rectangle(x, top, LEFT_WIDTH, 200)
    rl.draw_rectangle_rounded(card, 0.12, 12, CARD)
    after = self._text(title, x + 30, top + 22, 60, STATE_COLORS.get(tests.state, WHITE), self._bold)
    self._text(detail, x + 30, after + 4, 40, MUTED, width=LEFT_WIDTH - 60)
    stop_y = top + 225
    self._stop_btn.render(rl.Rectangle(x, stop_y, LEFT_WIDTH, self._rect.y + self._rect.height - 45 - stop_y))

  def _render_tests(self, x, y, width):
    self._text("Speed tests", x, y, 74, font=self._bold)
    self._all_btn.render(rl.Rectangle(x + width - 560, y - 4, 560, 100))
    row = y + 118
    step = min(100, (self._rect.y + self._rect.height - 175 - row) / len(self._start_btns))
    for test, btn in self._start_btns:
      active = self._tests.busy and self._tests.current == test.id
      if active:
        rl.draw_rectangle_rounded(rl.Rectangle(x - 16, row - 2, width + 32, step - 6), 0.2, 10, CARD)
      self._text(f"{test.id}  {test.name}", x, row + 2, 46, GREEN if active else WHITE, self._medium)
      self._text(f"{test.what}. {test.seconds} s, {self._tests.road_text(test)}", x + 38, row + 50, 34, MUTED)
      saved = self._tests.saved_text(test)
      self._text(saved, x + width - 245, row + 6, 40, {"to do": MUTED, "part saved": AMBER}.get(saved, GREEN), self._medium, right=True)
      btn.render(rl.Rectangle(x + width - 220, row + 6, 220, step - 22))
      row += step

  def _render_torque(self, x, y, width):
    tests = self._tests
    self._text("Motor torque", x, y, 74, font=self._bold)
    self._read_btn.render(rl.Rectangle(x + width - 460, y - 4, 460, 100))
    row = max(self._text(tests.torque_note(), x, y + 108, 38, MUTED, width=width), y + 200)
    columns = ((x + 700, "mph"), (x + 900, "biggest"), (x + 1120, "fastest"), (x + width, "uneven"))
    under = ("from, to", "jump, Nm", "Nm/s", "Nm")
    for (right, title), unit in zip(columns, under, strict=True):
      self._text(title, right, row, 36, MUTED, right=True)
      self._text(unit, right, row + 38, 36, MUTED, right=True)
    row += 92
    for r in tests.torque_rows():
      name = next(t.name for t in ALL_TESTS if t.id == r["test"])
      self._text(f"{r['test']}  {name}", x, row, 42, AMBER if r.get("noisy", "none") != "none" else WHITE)
      uneven = r.get("torque_uneven")
      cells = (f"{r['speed_high']:.2f}, {r['speed_low']:.2f}", f"{r['torque_jump']:.1f}", f"{r['torque_rate']:.0f}",
               "--" if uneven is None else f"{uneven:.0f}")
      for (right, _), cell in zip(columns, cells, strict=True):
        self._text(cell, right, row, 42, font=self._medium, right=True)
      row += 58

  def _render_tune(self, x, y, width):
    tests = self._tests
    result, new = tests.result(), tests.proposed()
    self._text("Results and tuning", x, y, 74, font=self._bold)
    self._read_btn.render(rl.Rectangle(x + width - 460, y - 4, 460, 100))
    row = y + 108
    note, good = tests.summary()
    note = f"{note} {tests.timing_text()}" if good else note
    color = GREEN if good else (MUTED if result is None and not tests.read_error else AMBER)
    if not ui_state.is_offroad():
      note, color = "Turn the car off to read results or change values.", AMBER
    self._text(note, x, row, 38, color, width=width)
    row += 88
    now_x, new_x = x + width - 330, x + width
    self._text("now", now_x, row, 36, MUTED, right=True)
    self._text("measured", new_x, row, 36, MUTED, right=True)
    row += 44
    values = result["values"] if result else {}
    for name in MEASURED:
      label, unit = MEASURED_LABELS[name]
      self._text(label, x, row, 42)
      self._text(unit, x + 520, row + 5, 34, MUTED)
      self._text(tests.now_text(name), now_x, row, 42, font=self._medium, right=True)
      measured = f"{values[name]:.2f}" if name in values else ("not reached" if result else "--")
      self._text(measured, new_x, row, 42, GREEN if name in new else MUTED, self._medium, right=True)
      row += 52
    row += 14
    if not HAS_TUNE:
      self._text("Following in this version cannot use these values yet.", x, row + 10, 38, MUTED, width=width)
      return
    self._accept_btn.render(rl.Rectangle(x, row, 420, 90))
    self._reset_btn.render(rl.Rectangle(x + 450, row, 420, 90))
    if FIVE_DOWN:
      self._five_btn.render(rl.Rectangle(x + 900, row, width - 900, 90))
    row += 112
    for name, (title, _, _) in TASTE.items():
      minus, plus = self._nudge_btns[name]
      self._text(title, x, row + 18, 42)
      minus.render(rl.Rectangle(new_x - 440, row, 120, 80))
      self._text(tests.now_text(name), new_x - 165, row + 16, 46, font=self._medium, right=True)
      plus.render(rl.Rectangle(new_x - 120, row, 120, 80))
      row += 92
