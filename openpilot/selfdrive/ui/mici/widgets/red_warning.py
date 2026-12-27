"""The safety warning of an option, on the comma 4. The 3X has WarningDialog."""
from collections.abc import Callable

import raylib_nb as rl

from openpilot.selfdrive.ui.lib.warning_gate import WarningGate, may_accept, moving_text
from openpilot.selfdrive.ui.mici.widgets.dialog import BigDialogBase
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets.label import UnifiedLabel
from openpilot.system.ui.widgets.slider import LargerSlider

WHY_SIZE, WHY_SIZE_MOVING, SPEED_SIZE = 24, 20, 26


class RedWarning(BigDialogBase):
  """Red page with a warning. Sliding accepts it, swiping down does not."""
  RED = rl.Color(190, 0, 16, 255)

  def __init__(self, accept: Callable[[], None], warning: str, why: str, gate: WarningGate | None = None):
    super().__init__()
    self._warning = self._child(UnifiedLabel(warning, font_size=38, font_weight=FontWeight.BOLD, text_color=rl.WHITE,
                                              line_height=0.9, elide=False))
    self._why = self._child(UnifiedLabel(why, font_size=WHY_SIZE, font_weight=FontWeight.MEDIUM, text_color=rl.WHITE))
    self._slider = self._child(LargerSlider("slide to accept", lambda: self.dismiss(accept if may_accept() else None), green=False))
    self._gate = gate or WarningGate()
    self._speed_font = gui_app.font(FontWeight.BOLD)
    self._slider.set_enabled(lambda: self.enabled and not self.is_dismissing)

  def _update_state(self):
    super()._update_state()
    if self.is_dismissing and not self._slider.confirmed:
      self._slider.reset()
    if not self.is_dismissing and self._gate.must_close(touching=len(gui_app.mouse_events) > 0):
      self.dismiss()

  def _render(self, _):
    x, y, w, h = self._rect.x, self._rect.y, self._rect.width, self._rect.height
    rl.draw_rectangle_rec(self._rect, self.RED)
    self._warning.render(rl.Rectangle(x + 20, y + 12, w - 40, 82))
    why_width = w - 40
    speed = moving_text()
    if speed:
      size = measure_text_cached(self._speed_font, speed, SPEED_SIZE)
      rl.draw_text_ex(self._speed_font, speed, rl.Vector2(round(x + w - 20 - size.x), round(y + 107 - size.y / 2)), SPEED_SIZE, 0, rl.WHITE)
      why_width -= size.x + 10
    self._why.set_font_size(WHY_SIZE_MOVING if speed else WHY_SIZE)
    self._why.render(rl.Rectangle(x + 20, y + 93, why_width, 28))
    slider = self._slider.rect
    self._slider.render(rl.Rectangle(x + (w - slider.width) / 2, y + h - slider.height - 2, slider.width, slider.height))
