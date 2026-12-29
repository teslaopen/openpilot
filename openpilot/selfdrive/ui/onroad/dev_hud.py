import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.calm import ACCENT, PLATE, SOFT, Palette
from openpilot.selfdrive.ui.lib.dev_hud import collect_hud_lines
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

AlertSize = log.SelfdriveState.AlertSize

FONT_SIZE = 36
LINE_HEIGHT = 46
PADDING = 18
MARGIN = 40
LEFT_CLEARANCE = 280  # driver-monitoring icon owns the bottom corner; it is tap-to-toggle
C = Palette(
  BACKGROUND=(rl.Color(0, 0, 0, 170), PLATE),
  WHITE=(rl.Color(255, 255, 255, 235), SOFT),
  GREEN=(rl.Color(128, 216, 166, 255), ACCENT),
)


class DeveloperHud(Widget):
  """Opt-in developer heads-up display, bottom, clear of the driver icon. Off by default.

  Shows engagement state, lead distance/speed, set vs actual gap and
  the current blocker in plain words. Hides under full-screen alerts
  and draws before the alert renderer, so warnings always win.
  """

  def __init__(self):
    super().__init__()
    self.top: float | None = None  # where its box starts, while it is drawn
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(self._should_show)

  @staticmethod
  def _should_show() -> bool:
    return bool(getattr(ui_state, "developer_hud", False)) and \
      ui_state.sm['selfdriveState'].alertSize != AlertSize.full

  def _render(self, rect: rl.Rectangle):
    self.top = None
    lines = collect_hud_lines(ui_state.sm, ui_state.params, ui_state.is_metric)
    if not lines:
      return
    width = max(measure_text_cached(self._font, line, FONT_SIZE).x for line in lines) + 2 * PADDING
    height = len(lines) * LINE_HEIGHT + 2 * PADDING - (LINE_HEIGHT - FONT_SIZE)
    box = rl.Rectangle(rect.x + LEFT_CLEARANCE, rect.y + rect.height - MARGIN - height, width, height)
    self.top = box.y
    rl.draw_rectangle_rounded(box, 0.18, 10, C.BACKGROUND)
    for i, line in enumerate(lines):
      color = C.GREEN if i == 0 and line != "Off" else C.WHITE
      rl.draw_text_ex(self._font, line,
                      rl.Vector2(box.x + PADDING, box.y + PADDING + i * LINE_HEIGHT),
                      FONT_SIZE, 0, color)
