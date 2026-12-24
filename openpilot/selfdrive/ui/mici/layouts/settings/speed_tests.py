"""Speed tests and tuning, comma 4. Opened from settings > developer."""
import raylib_nb as rl

from openpilot.selfdrive.ui.lib.speed_tests import FIVE_DOWN, HAS_TUNE, MEASURED, MEASURED_LABELS, PRESETS, TASTE, SpeedTests
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigMultiToggle, BigToggle, GreyBigButton
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.nav_widget import NavWidget
from openpilot.system.ui.widgets.scroller import NavScroller
from opendbc.car.tesla.preap.speed_test import TESTS as ALL_TESTS

WHITE = rl.Color(255, 255, 255, int(255 * 0.9))
MUTED = rl.Color(0xAA, 0xAA, 0xAA, 255)
GREEN = rl.Color(80, 200, 110, 255)
AMBER = rl.Color(255, 180, 60, 255)
STATE_COLORS = {"waiting": AMBER, "ready": GREEN, "starting": GREEN, "running": GREEN, "ended": AMBER, "done": GREEN}


class LiveSpeed(NavWidget):
  """Exact speed over the whole screen, what the test is doing, and stop. Swipe down to close."""
  def __init__(self, tests: SpeedTests):
    super().__init__()
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))
    self._tests = tests
    self._bold, self._roman = gui_app.font(FontWeight.BOLD), gui_app.font(FontWeight.ROMAN)
    self._stop_btn = self._child(Button("stop", tests.stop, font_size=40, font_weight=FontWeight.BOLD, button_style=ButtonStyle.DANGER, border_radius=30))
    self._stop_btn.set_visible(lambda: tests.busy)

  def _text(self, text, x, y, size, color=WHITE, font=None, max_width=None):
    font = font or self._roman
    width = measure_text_cached(font, text, size).x
    if max_width and width > max_width:
      size = int(size * max_width / width)
    rl.draw_text_ex(font, text, rl.Vector2(x, y), size, 0, color)

  def _render(self, _):
    tests, x, y = self._tests, self._rect.x + 24, self._rect.y
    rl.draw_rectangle_rec(self._rect, rl.BLACK)
    self._text(tests.speed_text(), x, y + 12, 116, font=self._bold, max_width=310)
    self._text(tests.units, self._rect.x + 350, y + 16, 32, MUTED)
    self._text(f"cruise {tests.cruise_text()}", self._rect.x + 350, y + 48, 32, max_width=170)
    self._text(f"max {tests.max_text()}", self._rect.x + 350, y + 80, 32, max_width=170)
    self._text(f"motor {tests.torque_text()} Nm", self._rect.x + 350, y + 112, 32, max_width=170)
    title, detail = tests.status()
    width = 340 if tests.busy else self._rect.width - 48
    self._text(title.lower(), x, y + 146, 40, STATE_COLORS.get(tests.state, WHITE), self._bold, max_width=width)
    self._text(detail.lower(), x, y + 188, 30, MUTED, max_width=width)
    self._stop_btn.render(rl.Rectangle(self._rect.x + 384, y + 150, 132, 74))


class TuneLayoutMici(NavScroller):
  def __init__(self, tests: SpeedTests):
    super().__init__()
    self._tests = tests
    off = ui_state.is_offroad
    self._read_btn = BigButton("read results", "car off first")
    self._read_btn.set_click_callback(tests.read_results)
    self._read_btn.set_enabled(lambda: off() and not tests.reading)
    self._note = GreyBigButton("", " ")
    self._timing = GreyBigButton("", " ")
    self._timing.set_visible(lambda: tests.summary()[1] and bool(tests.timing_text()))
    self._cards = {name: GreyBigButton(MEASURED_LABELS[name][0].lower(), " ") for name in MEASURED}
    self._torque_note = GreyBigButton("", " ")
    self._torque_cards = {t.id: GreyBigButton(f"motor: {t.name.lower()}", " ") for t in ALL_TESTS}
    self._accept_btn = BigButton("use new values", "from the next drive")
    self._accept_btn.set_click_callback(self._confirm)
    self._accept_btn.set_enabled(lambda: off() and bool(tests.proposed()))

    self._taste = {}
    for name, (title, _, what) in TASTE.items():
      options = self._options(name)
      toggle = BigMultiToggle(title.lower(), options, description=what,
                              select_callback=lambda label, n=name: tests.set_value(n, PRESETS[n][self._options(n).index(label)]))
      toggle.set_enabled(off)
      self._taste[name] = toggle
    self._five = BigToggle("5 mph steps", "for larger slowdowns", tests.five_down, toggle_callback=tests.set_five_down)
    self._five.set_enabled(off)
    self._five.set_visible(HAS_TUNE and FIVE_DOWN)
    reset_btn = BigButton("back to default", "all tuning values")
    reset_btn.set_click_callback(self._reset)
    reset_btn.set_enabled(off)
    for item in (self._accept_btn, *self._taste.values(), reset_btn):
      item.set_visible(HAS_TUNE)
    self._scroller.add_widgets([self._read_btn, self._note, self._timing, *self._cards.values(), self._accept_btn,
                                *self._taste.values(), self._five, reset_btn, self._torque_note, *self._torque_cards.values()])

  @staticmethod
  def _options(name: str) -> list[str]:
    return [f"{word}, {value:.2f}" for word, value in zip(("softer", "normal", "firmer"), PRESETS[name], strict=True)]

  def show_event(self):
    super().show_event()
    self._refresh_taste()

  def _refresh_taste(self):
    if not HAS_TUNE:
      return
    now = self._tests.tune()
    for name, toggle in self._taste.items():
      value = getattr(now, name)
      nearest = min(range(3), key=lambda i, n=name, v=value: abs(PRESETS[n][i] - v))
      toggle.set_value(self._options(name)[nearest])
    self._five.set_checked(self._tests.five_down)

  def _confirm(self):
    icon = gui_app.texture("icons_mici/setup/driver_monitoring/dm_check.png", 64, 64)
    gui_app.push_widget(BigConfirmationDialog("slide to use\nnew values", icon, self._tests.accept))

  def _reset(self):
    self._tests.reset_tune()
    self._refresh_taste()

  def _update_state(self):
    super()._update_state()
    tests = self._tests
    result, new = tests.result(), tests.proposed()
    self._read_btn.set_value("reading..." if tests.reading else ("from the logs" if ui_state.is_offroad() else "car off first"))
    self._note.set_value(tests.summary()[0])
    self._timing.set_value(tests.timing_text())
    rows = {r["test"]: r for r in tests.torque_rows()}
    self._torque_note.set_visible(result is not None)
    self._torque_note.set_value(tests.torque_note())
    for test_id, card in self._torque_cards.items():
      card.set_visible(test_id in rows)
      if test_id in rows:
        r = rows[test_id]
        uneven = r.get("torque_uneven")
        card.set_value(f"jump {r['torque_jump']:.1f} Nm, {r['torque_rate']:.0f} Nm/s" + ("" if uneven is None else f", uneven {uneven:.0f}")
                       + (", noisy" if r.get("noisy", "none") != "none" else ""))
    values = result["values"] if result else {}
    for name, card in self._cards.items():
      if name in new:
        measured = f"new {new[name]:.2f}"
      else:
        measured = f"measured {values[name]:.2f}" if name in values else ("not reached" if result else "not measured")
      card.set_value(f"now {tests.now_text(name)}, {measured}" if HAS_TUNE else measured)


class SpeedTestsLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._tests = SpeedTests()
    self._live = LiveSpeed(self._tests)
    self._tune = TuneLayoutMici(self._tests)

    self._live_btn = BigButton("exact speed", "--")
    self._live_btn.set_click_callback(lambda: gui_app.push_widget(self._live))
    self._all_btn = BigButton("start missing", "")
    self._all_btn.set_click_callback(lambda: self._start(0))
    buttons = [self._live_btn, self._all_btn]
    self._test_btns = []
    for test in self._tests.tests:
      btn = BigButton(f"{test.id}: {test.name.lower()}", "", description=f"{test.what}, {test.seconds} s.")
      btn.set_click_callback(lambda i=test.id: self._start(i))
      buttons.append(btn)
      self._test_btns.append((test, btn))
    tune_btn = BigButton("results and tuning", "")
    tune_btn.set_click_callback(lambda: gui_app.push_widget(self._tune))
    self._scroller.add_widgets([*buttons, tune_btn])

  def _start(self, test_id: int):
    why = self._tests.unavailable()
    if why:
      gui_app.push_widget(BigDialog("not ready", why))
      return
    if not self._tests.busy:
      if test_id:
        self._tests.start(test_id)
      else:
        self._tests.start_missing()
    gui_app.push_widget(self._live)

  def _update_state(self):
    super()._update_state()
    tests = self._tests
    self._live_btn.set_value(f"{tests.speed_text()} {tests.units}")
    left = len(tests.missing)
    self._all_btn.set_text("start missing" if left else "start all again")
    self._all_btn.set_value(f"{left} to do, one by one" if left else "all done")
    for test, btn in self._test_btns:
      btn.set_value(f"{tests.saved_text(test)}, {tests.road_text(test)}")
