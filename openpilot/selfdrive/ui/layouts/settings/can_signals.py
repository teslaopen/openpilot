"""Which of the car's signals the driving screen shows, comma 3X. Opened from Settings > Developer."""
import raylib_nb as rl

from openpilot.common.params import Params
from openpilot.selfdrive.ui.lib.can_signals import FAVORITES, MOST, SIGNALS, bus_note, can_signals, read_choice, toggle_choice, write_choice
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle

MARGIN = 60
TOP = 250
GAP = 24
BOTTOM = 160
WHITE = rl.Color(255, 255, 255, 255)
MUTED = rl.Color(170, 170, 170, 255)
NO_READING = rl.Color(200, 200, 200, 255)


class SignalButton(Button):
  """Name on the left, what the car says right now on the right."""

  def __init__(self, signal, choose, chosen, reader):
    super().__init__("", lambda: choose(signal.key))
    self._signal, self._chosen, self._reader = signal, chosen, reader
    self._font, self._bold = gui_app.font(FontWeight.MEDIUM), gui_app.font(FontWeight.SEMI_BOLD)

  def _render(self, rect):
    self.set_button_style(ButtonStyle.PRIMARY if self._signal.key in self._chosen() else ButtonStyle.NORMAL)
    super()._render(rect)
    value, real = self._reader.text(self._signal.key)
    y = rect.y + (rect.height - 40) / 2
    rl.draw_text_ex(self._font, tr(self._signal.name), rl.Vector2(rect.x + 32, y), 40, 0, WHITE)
    width = measure_text_cached(self._bold, value, 38).x
    rl.draw_text_ex(self._bold, value, rl.Vector2(rect.x + rect.width - 32 - width, y + 1), 38, 0, WHITE if real else NO_READING)


class CanSignalsPage(Widget):
  def __init__(self, params=None, reader=can_signals):
    super().__init__()
    self._params = params or Params()
    self._reader = reader
    self._choice = read_choice(self._params)
    self._full = False
    self._bold, self._normal = gui_app.font(FontWeight.BOLD), gui_app.font(FontWeight.NORMAL)
    self._buttons = [self._child(SignalButton(s, self._tap, lambda: self._choice, reader)) for s in SIGNALS]
    self._favorites_btn = self._child(Button(lambda: tr("Favorites"), self._favorites, font_size=48))
    self._favorites_btn.set_enabled(lambda: self._choice != FAVORITES)
    self._close_btn = self._child(Button(lambda: tr("Close"), gui_app.pop_widget, font_size=48, button_style=ButtonStyle.PRIMARY))

  @property
  def covers_screen(self) -> bool:
    return True

  def _tap(self, key: str):
    self._full = not toggle_choice(self._params, key)
    self._choice = read_choice(self._params)

  def _favorites(self):
    write_choice(self._params, FAVORITES)
    self._choice, self._full = read_choice(self._params), False

  def note(self) -> str:
    return tr("Six is the most. Tap one of the blue ones first.") if self._full else tr(bus_note(self._reader))

  def _render(self, _):
    self._reader.update()
    r = self._rect
    rl.draw_rectangle_rec(r, rl.BLACK)
    x, width = r.x + MARGIN, r.width - 2 * MARGIN
    rl.draw_text_ex(self._bold, tr("Car signals on the driving screen"), rl.Vector2(x, r.y + 44), 70, 0, WHITE)
    count = f"{len(self._choice)} / {MOST}"
    rl.draw_text_ex(self._bold, count, rl.Vector2(x + width - measure_text_cached(self._bold, count, 70).x, r.y + 44), 70, 0, WHITE)
    rl.draw_text_ex(self._normal, self.note(), rl.Vector2(x, r.y + 140), 42, 0, WHITE if self._full else MUTED)

    rows = -(-len(self._buttons) // 2)
    column = (width - GAP) / 2
    step = (r.height - TOP - BOTTOM) / rows
    for i, button in enumerate(self._buttons):
      button.render(rl.Rectangle(x + (i // rows) * (column + GAP), r.y + TOP + (i % rows) * step, column, step - 12))
    y = r.y + r.height - 135
    self._favorites_btn.render(rl.Rectangle(x, y, 420, 105))
    self._close_btn.render(rl.Rectangle(x + width - 420, y, 420, 105))
