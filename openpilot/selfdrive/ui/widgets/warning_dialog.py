"""The safety warning of an option, on the 3X. The comma 4 has RedWarning."""
from collections.abc import Callable

import raylib_nb as rl

from openpilot.selfdrive.ui.lib.warning_gate import WarningGate, may_accept, moving_text
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import DialogResult
from openpilot.system.ui.widgets.confirm_dialog import RICH_OUTER_MARGIN, ConfirmDialog

SPEED_SIZE = 90


class WarningDialog(ConfirmDialog):
  def __init__(self, warning: str, why: str, decline: str, callback: Callable[[DialogResult], None], accept: str = "I accept",
               gate: WarningGate | None = None):
    def answered(result: DialogResult):
      callback(result if may_accept() else DialogResult.CANCEL)
    super().__init__(f"<h1>{warning}</h1><br><p>{why}</p>", accept, cancel_text=decline, rich=True, callback=answered)
    self._gate = gate or WarningGate()
    self._speed_font = gui_app.font(FontWeight.BOLD)

  def _update_state(self):
    super()._update_state()
    if self._gate.must_close(touching=len(gui_app.mouse_events) > 0) and gui_app.get_active_widget() is self:
      self._cancel_button_callback()

  def _render(self, rect: rl.Rectangle):
    super()._render(rect)
    if speed := moving_text():
      size = measure_text_cached(self._speed_font, speed, SPEED_SIZE)
      x, y = (gui_app.width - size.x) / 2, (RICH_OUTER_MARGIN - size.y) / 2
      rl.draw_rectangle_rec(rl.Rectangle(x - 40, 0, size.x + 80, RICH_OUTER_MARGIN), rl.BLACK)
      rl.draw_text_ex(self._speed_font, speed, rl.Vector2(x, y), SPEED_SIZE, 0, rl.WHITE)
