import time
from collections.abc import Callable

import raylib_nb as rl
from openpilot.selfdrive.ui.lib.speed_limit import LimitEditor, can_correct, is_corrected, road_limit, toggle_assist
from openpilot.selfdrive.ui.onroad.alert_renderer import is_banner
from openpilot.selfdrive.ui.onroad.hud_renderer import LIVE_COLORS as COLORS
from openpilot.selfdrive.ui.onroad.live_tune import C, PANEL_WIDTH, PANEL_X, AlertStatus
from openpilot.selfdrive.ui.onroad.speed_limit import MARGIN_TOP, AlertSize, shown_on_this_car
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.driving_feel import draw_stepper_arrow
from openpilot.system.ui.lib.application import FontWeight, MousePos, gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

HEIGHT = 470
PAD, ROW = 16, 14
STEP_WIDTH, STEP_HEIGHT = 170, 170
KEY_HEIGHT = 136
CLOSE_AFTER_S = 15.0


class SpeedLimitPanel(Widget):
  """The driver's own limit for this road: less, more, SAVE. MAP goes back to the map's number, OFF switches following the limit off.
  A tap on the LIMIT box opens it, next to the box. It closes by itself, and nothing changes without SAVE."""

  def __init__(self, covered: Callable[[], bool] = lambda: False):
    super().__init__()
    self.editor = LimitEditor(ui_state.params)
    self._covered = covered  # another panel has opened in the same place
    self._open = False
    self._touched = 0.0
    self._pressed: str | None = None
    self._bold = gui_app.font(FontWeight.BOLD)
    self._semi_bold = gui_app.font(FontWeight.SEMI_BOLD)
    self._medium = gui_app.font(FontWeight.MEDIUM)
    self.set_visible(self._should_show)

  @property
  def is_open(self) -> bool:
    return self._open

  def open(self) -> None:
    self._open, self._pressed, self._touched = True, None, time.monotonic()
    self.editor.begin(road_limit(ui_state.sm)[0], ui_state.sm['carState'].vEgo, ui_state.is_metric)

  def close(self) -> None:
    self._open = False

  def _should_show(self) -> bool:
    if self._open and (self._covered() or (time.monotonic() - self._touched > CLOSE_AFTER_S and not self.is_pressed)):
      self._open = False
    if not self._open or not shown_on_this_car():
      return False
    ss = ui_state.sm['selfdriveState']
    # a warning gets the whole screen's attention
    return not (ss.alertStatus == AlertStatus.critical and ss.alertSize != AlertSize.none) and not is_banner(ss.alertType)

  def show_event(self):
    super().show_event()
    self._open = False

  def place(self, content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(content_rect.x + PANEL_X, content_rect.y + MARGIN_TOP, PANEL_WIDTH, HEIGHT)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(mouse_pos.x, mouse_pos.y), self._hit_rect)

  def _keys(self) -> dict[str, rl.Rectangle]:
    r = self._rect
    left, right, bottom = r.x + PAD, r.x + r.width - PAD, r.y + r.height - PAD
    steps, width = bottom - KEY_HEIGHT - ROW - STEP_HEIGHT, (right - left - 2 * ROW) / 3
    keys = {"less": rl.Rectangle(left, steps, STEP_WIDTH, STEP_HEIGHT), "more": rl.Rectangle(right - STEP_WIDTH, steps, STEP_WIDTH, STEP_HEIGHT)}
    for i, name in enumerate(("off", "map", "save")):
      keys[name] = rl.Rectangle(left + i * (width + ROW), bottom - KEY_HEIGHT, width, KEY_HEIGHT)
    return keys

  @staticmethod
  def _key_works(name: str, editor: LimitEditor) -> bool:
    if name in ("less", "more"):
      return editor.can_step(1 if name == "more" else -1)
    return name == "off" or (can_correct(ui_state.sm) and (name == "save" or is_corrected(ui_state.sm)))

  def _key_at(self, pos: MousePos) -> str | None:
    return next((name for name, rect in self._keys().items() if rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), rect)), None)

  def _handle_mouse_press(self, mouse_pos: MousePos):
    self._touched = time.monotonic()
    self._pressed = self._key_at(mouse_pos)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    key, pressed, self._pressed = self._key_at(mouse_pos), self._pressed, None
    if key is None or key != pressed or not self._key_works(key, self.editor):
      return  # slid off, or nothing to do
    if key in ("less", "more"):
      self.editor.step(1 if key == "more" else -1)
      return
    if key == "save":
      self.editor.save()
    elif key == "map":
      self.editor.use_map()
    else:
      ui_state.speed_limit_assist = False
      toggle_assist(ui_state.params, False)
    self._open = False

  def _text(self, font: rl.Font, text: str, size: int, cx: float, y: float, color: rl.Color):
    width = measure_text_cached(font, text, size).x
    rl.draw_text_ex(font, text, rl.Vector2(cx - width / 2, y), size, 0, color)

  def _render(self, rect: rl.Rectangle):
    keys, cx = self._keys(), rect.x + rect.width / 2
    rl.draw_rectangle_rounded(rect, 0.08, 10, C.BACKGROUND)
    self._text(self._bold, tr("Limit on this road"), 42, cx, rect.y + 20, COLORS.WHITE)
    sure = can_correct(ui_state.sm)
    self._text(self._medium, tr("Kept for your next drives here") if sure else tr("Not sure which road this is"), 30, cx, rect.y + 72,
               COLORS.WHITE_TRANSLUCENT if sure else COLORS.WHITE)
    for name, k in keys.items():
      enabled = self._key_works(name, self.editor)
      rl.draw_rectangle_rounded(k, 0.25, 10, C.KEY if enabled else C.KEY_OFF)
      if self.is_pressed and self._pressed == name:
        rl.draw_rectangle_rounded(k, 0.25, 10, C.PRESSED)
      color = COLORS.WHITE if enabled else C.DIM
      if name in ("less", "more"):
        draw_stepper_arrow(k.x + k.width / 2, k.y + k.height / 2, 1 if name == "more" else -1, color)
        continue
      lines = {"off": (tr("Limit"), tr("off")), "map": (tr("Map's"), tr("number")), "save": (tr("SAVE"),)}[name]
      if name == "save" and enabled:
        rl.draw_rectangle_rounded_lines_ex(k, 0.25, 10, 5, COLORS.ENGAGED)
      for i, line in enumerate(lines):
        self._text(self._bold, line, 34, k.x + k.width / 2, k.y + (k.height - 38 * len(lines)) / 2 + 38 * i, color)
    y = keys["less"].y
    self._text(self._bold, str(self.editor.number), 100, cx, y + 20, COLORS.WHITE)
    self._text(self._semi_bold, tr("km/h") if self.editor.is_metric else tr("mph"), 34, cx, y + 122, COLORS.WHITE_TRANSLUCENT)
