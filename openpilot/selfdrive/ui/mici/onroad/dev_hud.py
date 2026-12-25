import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.dev_hud import collect_hud_lines
from openpilot.selfdrive.ui.onroad.alert_renderer import is_banner
from openpilot.selfdrive.ui.lib.calm import ACCENT, PLATE, SOFT, Palette
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

AlertSize = log.SelfdriveState.AlertSize

FONT_SIZE = 24
LINE_HEIGHT = 30
PADDING = 10
MARGIN = 12
C = Palette(
  BACKGROUND=(rl.Color(0, 0, 0, 170), PLATE),
  WHITE=(rl.Color(255, 255, 255, 235), SOFT),
  GREEN=(rl.Color(128, 216, 166, 255), ACCENT),
)


class DeveloperHud(Widget):
  """Small-screen twin of the developer heads-up display. Off by default.

  Same lines as the large screen, compact at the bottom left of the
  camera area. Hides under full-screen alerts; drawn before alerts.
  """

  def __init__(self):
    super().__init__()
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(self._should_show)

  @staticmethod
  def _should_show() -> bool:
    return bool(getattr(ui_state, "developer_hud", False)) and \
      ui_state.sm['selfdriveState'].alertSize != AlertSize.full and \
      not is_banner(ui_state.sm['selfdriveState'].alertType)  # drawn where these lines are

  def _render(self, rect: rl.Rectangle):
    lines = collect_hud_lines(ui_state.sm, ui_state.params, ui_state.is_metric)
    if not lines:
      return
    font_size, line_height = FONT_SIZE, LINE_HEIGHT
    width = max(measure_text_cached(self._font, line, font_size).x for line in lines) + 2 * PADDING
    if width > rect.width * 0.92:
      font_size, line_height = 19, 24
      width = min(rect.width * 0.92,
                  max(measure_text_cached(self._font, line, font_size).x for line in lines) + 2 * PADDING)
    height = len(lines) * line_height + 2 * PADDING - (line_height - font_size)
    box = rl.Rectangle(rect.x + MARGIN, rect.y + rect.height - MARGIN - height, width, height)
    rl.draw_rectangle_rounded(box, 0.25, 10, C.BACKGROUND)
    for i, line in enumerate(lines):
      color = C.GREEN if i == 0 and line != "Off" else C.WHITE
      rl.draw_text_ex(self._font, line,
                      rl.Vector2(box.x + PADDING, box.y + PADDING + i * line_height),
                      font_size, 0, color)
