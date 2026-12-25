import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.calm import TEXT, Palette
from openpilot.selfdrive.ui.lib.side_view import speed_text
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

SIZE, UNIT_SIZE = 64, 24
RIGHT = 56  # the confidence ball
TOP = 6
C = Palette(WHITE=(rl.WHITE, TEXT), GREY=(rl.Color(255, 255, 255, 190), TEXT), SHADOW=(rl.Color(0, 0, 0, 130), TEXT))


class OwnSpeed(Widget):
  """The comma 4: the car's speed, and how long it has been standing, in the upper right corner (NAPOwnSpeed, NAPStandstillTimer,
  both off by default). MAX has the upper left one, alerts come instead of it."""

  def __init__(self, hud):
    super().__init__()
    self._hud = hud
    self._bold = gui_app.font(FontWeight.BOLD)
    self._medium = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(lambda: (ui_state.own_speed or self._hud.standing is not None) and
                     not ui_state.developer_hud and
                     ui_state.sm['selfdriveState'].alertSize == log.SelfdriveState.AlertSize.none)

  def lines(self) -> tuple[str, str]:
    if self._hud.standing is not None:
      return self._hud.standing, tr("standing")
    return speed_text(self._hud.speed_known, self._hud.speed), tr("km/h") if ui_state.is_metric else tr("mph")

  def _render(self, rect: rl.Rectangle):
    y = rect.y + TOP
    for font, text, size, color in zip((self._bold, self._medium), self.lines(), (SIZE, UNIT_SIZE), (C.WHITE, C.GREY), strict=True):
      width = measure_text_cached(font, text, size).x
      x = rect.x + rect.width - RIGHT - width
      rl.draw_text_ex(font, text, rl.Vector2(x + 2, y + 2), size, 0, C.SHADOW)
      rl.draw_text_ex(font, text, rl.Vector2(x, y), size, 0, color)
      y += size - 4
