import raylib_nb as rl
from openpilot.cereal import log
from openpilot.common.options import is_maverick
from openpilot.selfdrive.ui.lib.calm import ACCENT, KEY, Palette, calm, with_alpha
from openpilot.selfdrive.ui.lib.speed_limit import is_held, limit_number, offset_text, road_limit, toggle_assist
from openpilot.selfdrive.ui.onroad.hud_renderer import LIVE_COLORS as COLORS, UI_CONFIG
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

AlertSize = log.SelfdriveState.AlertSize

# Right under the MAX box, and as large
MARGIN_LEFT = 60
MARGIN_TOP = 45
GAP = 24
WIDTH = UI_CONFIG.set_speed_width_imperial
HEIGHT = UI_CONFIG.set_speed_height
TOUCH_PADDING = 24  # near misses must not reach the road view, which opens the sidebar
PILL_HEIGHT = 44

C = Palette(
  BLUE=(rl.Color(120, 190, 255, 255), ACCENT),
  AMBER=(rl.Color(255, 180, 60, 255), ACCENT),
  PRESSED=(rl.Color(255, 255, 255, 60), KEY),
)


class SpeedLimitButton(Widget):
  """The road's speed limit. With the truck's own cruise it only shows the number, and only while "Speed limit assist" is on.

  While openpilot controls the speed, a tap switches following it on or off: the same saved setting.

  Green: cruise follows this road's limit. Blue, HELD: the map has none here, so it is the last one, or the speed the
  driver went on to. Amber: switched on, but the limit isn't known, so cruise goes by the driver's MAX.
  Grey: off."""

  def __init__(self):
    super().__init__()
    self._font_bold = gui_app.font(FontWeight.BOLD)
    self._font_semi_bold = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(self._should_show)

  @staticmethod
  def _should_show() -> bool:
    # a full screen alert covers the corner
    return (is_maverick(ui_state.CP) and (ui_state.has_longitudinal_control or ui_state.speed_limit_assist) and
            ui_state.sm['selfdriveState'].alertSize != AlertSize.full)

  def place(self, content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(content_rect.x + MARGIN_LEFT, content_rect.y + MARGIN_TOP + UI_CONFIG.set_speed_height + GAP, WIDTH, HEIGHT)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect
    return rl.Rectangle(r.x - TOUCH_PADDING, r.y - TOUCH_PADDING, r.width + 2 * TOUCH_PADDING, r.height + 2 * TOUCH_PADDING)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(mouse_pos.x, mouse_pos.y), self._hit_rect)

  def _handle_mouse_release(self, _):
    if not ui_state.has_longitudinal_control:
      return  # nothing to switch
    ui_state.speed_limit_assist = not ui_state.speed_limit_assist
    toggle_assist(ui_state.params, ui_state.speed_limit_assist)

  def _text(self, font: rl.Font, text: str, size: int, y: float, color: rl.Color):
    width = measure_text_cached(font, text, size).x
    rl.draw_text_ex(font, text, rl.Vector2(self._rect.x + (self._rect.width - width) / 2, y), size, 0, color)

  def _render_number(self, rect: rl.Rectangle, limit: float, why: tuple[str, str]):
    """Nothing follows the limit: no switch and no color that says so."""
    rl.draw_rectangle_rounded(rect, 0.35, 10, COLORS.BLACK_TRANSLUCENT)
    rl.draw_rectangle_rounded_lines_ex(rect, 0.35, 10, 6, COLORS.BORDER_TRANSLUCENT)
    self._text(self._font_semi_bold, tr("LIMIT"), 36, rect.y + 24, COLORS.GREY)
    if limit > 0:
      self._text(self._font_bold, limit_number(limit, ui_state.is_metric), 90, rect.y + 78, COLORS.WHITE)
    else:
      for i, line in enumerate(why):
        self._text(self._font_semi_bold, tr(line), 38, rect.y + 82 + 40 * i, COLORS.GREY)

  def _render(self, rect: rl.Rectangle):
    limit, why = road_limit(ui_state.sm)
    if not ui_state.has_longitudinal_control:
      self._render_number(rect, limit, why)
      return
    on = ui_state.speed_limit_assist
    held = on and is_held(ui_state.sm)
    accent = COLORS.GREY if not on else C.BLUE if held else COLORS.ENGAGED if limit > 0 else C.AMBER

    rl.draw_rectangle_rounded(rect, 0.35, 10, COLORS.BLACK_TRANSLUCENT)
    if self.is_pressed:
      rl.draw_rectangle_rounded(rect, 0.35, 10, C.PRESSED)
    rl.draw_rectangle_rounded_lines_ex(rect, 0.35, 10, 6, accent if on else COLORS.BORDER_TRANSLUCENT)

    self._text(self._font_semi_bold, tr("HELD") if held else tr("LIMIT"), 36, rect.y + 14, accent)
    if limit > 0:
      self._text(self._font_bold, limit_number(limit, ui_state.is_metric), 80, rect.y + 50, COLORS.WHITE if on else COLORS.GREY)
    else:
      for i, line in enumerate(why):
        self._text(self._font_semi_bold, tr(line), 38, rect.y + 56 + 38 * i, COLORS.WHITE if on else COLORS.GREY)

    pill = rl.Rectangle(rect.x + 18, rect.y + rect.height - PILL_HEIGHT - 12, rect.width - 36, PILL_HEIGHT)
    if on and calm.on:  # no filled bright area
      rl.draw_rectangle_rounded(pill, 1.0, 10, with_alpha(accent, 0.22))
      rl.draw_rectangle_rounded_lines_ex(pill, 1.0, 10, 3, with_alpha(accent, 0.70))
    elif on:
      rl.draw_rectangle_rounded(pill, 1.0, 10, accent)
    else:
      rl.draw_rectangle_rounded_lines_ex(pill, 1.0, 10, 3, COLORS.DARK_GREY)
    offset = offset_text(ui_state.speed_limit_offset, ui_state.is_metric)
    text = f"{tr('ON')} {offset}".strip() if on else tr("OFF")
    self._text(self._font_bold, text, 34, pill.y + 5, accent if on and calm.on else rl.BLACK if on else COLORS.GREY)
