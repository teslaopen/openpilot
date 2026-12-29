import math

import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.calm import PLATE, SOFT, TEXT, Palette
from openpilot.selfdrive.ui.lib.can_signals import BY_KEY, can_signals
from openpilot.selfdrive.ui.onroad.dev_hud import LEFT_CLEARANCE, MARGIN
from openpilot.selfdrive.ui.onroad.quick_controls import BOTTOM as SMALL_ALERT_TOP
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

AlertSize = log.SelfdriveState.AlertSize
AlertStatus = log.SelfdriveState.AlertStatus

C = Palette(
  PLATE=(rl.Color(0, 0, 0, 150), PLATE),
  LABEL=(rl.Color(255, 255, 255, 170), SOFT),
  WHITE=(rl.Color(255, 255, 255, 235), TEXT),
)


class CanSignalsView(Widget):
  """Up to six of the car's signals in small text, at the bottom (NAPCanSignals, off by default). The columns keep their width, so
  that a changing number doesn't move its neighbors."""

  size, line_height, column, columns, padding, roundness = 32, 42, 335, 3, 16, 0.25
  left, margin, between = LEFT_CLEARANCE, MARGIN, 14
  small_alert: float | None = SMALL_ALERT_TOP

  def __init__(self, reader=can_signals):
    super().__init__()
    self._reader = reader
    self._label_font = gui_app.font(FontWeight.MEDIUM)
    self._value_font = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(self._should_show)

  @staticmethod
  def _should_show() -> bool:
    """Only a quiet, small alert leaves them there. Anything the driver has to act on has the screen for itself."""
    alert = ui_state.sm['selfdriveState']
    return bool(ui_state.can_signals) and (alert.alertSize == AlertSize.none or
                                           (alert.alertSize == AlertSize.small and alert.alertStatus == AlertStatus.normal))

  def place(self, content: rl.Rectangle, bottom: float | None = None) -> rl.Rectangle:
    """In the lower left corner, or above what is there already: the developer display, a small alert."""
    if ui_state.sm['selfdriveState'].alertSize == AlertSize.small and self.small_alert is not None:
      bottom = min(bottom or math.inf, content.y + self.small_alert)
    count = len(ui_state.can_signals)
    columns = min(self.columns, count)
    rows = -(-count // self.columns)
    width, height = columns * self.column + 2 * self.padding, rows * self.line_height + 2 * self.padding - (self.line_height - self.size)
    end = content.y + content.height - self.margin if bottom is None else bottom - self.between
    return rl.Rectangle(content.x + self.left, end - height, width, height)

  def _render(self, rect: rl.Rectangle) -> None:
    self._reader.update()
    rl.draw_rectangle_rounded(rect, self.roundness, 10, C.PLATE)
    for i, key in enumerate(ui_state.can_signals):
      x = rect.x + self.padding + (i % self.columns) * self.column
      y = rect.y + self.padding + (i // self.columns) * self.line_height
      label, (value, real) = tr(BY_KEY[key].label), self._reader.text(key)
      space, room = self.size * 0.3, self.column - self.size * 0.4
      wide = measure_text_cached(self._label_font, label, self.size).x + space + measure_text_cached(self._value_font, value, self.size).x
      size = self.size if wide <= room else int(self.size * room / wide)
      y += (self.size - size) / 2
      rl.draw_text_ex(self._label_font, label, rl.Vector2(x, y), size, 0, C.LABEL)
      x += measure_text_cached(self._label_font, label, size).x + space
      rl.draw_text_ex(self._value_font if real else self._label_font, value, rl.Vector2(x, y), size, 0, C.WHITE if real else C.LABEL)
