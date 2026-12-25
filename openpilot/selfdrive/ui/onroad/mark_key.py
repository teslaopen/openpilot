from collections.abc import Callable

import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.calm import KEY, LINE, SOFT, TEXT, Palette
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, MousePos, gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

WIDTH, HEIGHT = 230, 120
MARGIN = 30
NEAR = 30  # a near miss still counts
C = Palette(
  KEY=(rl.Color(0, 0, 0, 150), KEY), PRESSED=(rl.Color(255, 255, 255, 60), KEY), LINE=(rl.Color(255, 255, 255, 75), LINE),
  WHITE=(rl.WHITE, TEXT), GREY=(rl.Color(255, 255, 255, 190), SOFT),
)


class MarkKey(Widget):
  """MARK, in the lower right corner of the road (NAPMarkKey, off by default). One tap saves a bookmark in the drive log, as
  the flag in the side bar does. An alert says so and covers the key for a moment."""

  def __init__(self):
    super().__init__()
    self._mark: Callable[[], None] | None = None
    self._bold = gui_app.font(FontWeight.BOLD)
    self._medium = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(lambda: ui_state.mark_key and self._mark is not None and
                     ui_state.sm['selfdriveState'].alertSize == log.SelfdriveState.AlertSize.none)

  def set_callback(self, mark: Callable[[], None]) -> None:
    self._mark = mark

  @staticmethod
  def place(road: rl.Rectangle, face_at_the_right: bool) -> rl.Rectangle:
    x = road.x + MARGIN if face_at_the_right else road.x + road.width - MARGIN - WIDTH
    return rl.Rectangle(x, road.y + road.height - MARGIN - HEIGHT, WIDTH, HEIGHT)

  def owns_touch(self, pos: MousePos) -> bool:
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), self._hit_rect)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect
    return rl.Rectangle(r.x - NEAR, r.y - NEAR, r.width + 2 * NEAR, r.height + 2 * NEAR)

  def _handle_mouse_release(self, _):
    if self._mark is not None:
      self._mark()

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rounded(rect, 0.3, 10, C.KEY)
    if self.is_pressed:
      rl.draw_rectangle_rounded(rect, 0.3, 10, C.PRESSED)
    rl.draw_rectangle_rounded_lines_ex(rect, 0.3, 10, 4, C.LINE)
    for font, text, size, y, color in ((self._bold, tr("MARK"), 46, 18, C.WHITE), (self._medium, tr("in the log"), 30, 72, C.GREY)):
      width = measure_text_cached(font, text, size).x
      rl.draw_text_ex(font, text, rl.Vector2(rect.x + (rect.width - width) / 2, rect.y + y), size, 0, color)
