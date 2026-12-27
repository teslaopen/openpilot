import time

import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.ui.layouts.settings.nap_content import SHORT_GAP_WARNING
from openpilot.selfdrive.ui.lib.calm import ALARM, KEY, LINE, Palette, calm
from openpilot.selfdrive.ui.lib.live_tune import LiveTune
from openpilot.selfdrive.ui.lib.quick_controls import Item, QuickControls
from openpilot.selfdrive.ui.onroad.alert_renderer import is_banner
from openpilot.selfdrive.ui.onroad.hud_renderer import LIVE_COLORS as COLORS
from openpilot.selfdrive.ui.onroad.lane_position import HEIGHT as LANE_POSITION_HEIGHT, MARGIN_RIGHT, MARGIN_TOP, WIDTH
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.driving_feel import draw_stepper_arrow
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import DialogResult, Widget

AlertSize = log.SelfdriveState.AlertSize

GAP = 16
ROW_HEIGHT = 176
ROWS = 3
BOTTOM = 785  # where the small alerts start
ARROW_WIDTH = 132
MORE_WIDTH = 136        # beside a whole row, when only one fits
BACK_AFTER_S = 20.0     # to the first page

C = Palette(
  KEY=(rl.Color(255, 255, 255, 30), KEY),
  PRESSED=(rl.Color(255, 255, 255, 60), KEY),
  DIM=(rl.Color(255, 255, 255, 70), LINE),
  OFF_RED=(rl.Color(190, 0, 16, 230), ALARM),
)
MORE = Item("MORE", lambda: "")


def _contains(rect: rl.Rectangle, pos: MousePos) -> bool:
  return rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), rect)


def pages(items: tuple[Item, ...], rows: int) -> list[list[list[Item]]]:
  """Pages of `rows` rows. A stepper takes a row, two switches share one, and the last half row of a page is MORE."""
  result: list[list[list[Item]]] = []
  todo = list(items)
  while todo:
    page: list[list[Item]] = []
    for i in range(rows):
      last = i == rows - 1
      if not todo:
        row = []
      elif todo[0].step is not None:
        if last and rows > 1:  # no half row left for it: a switch goes first
          switch = next((item for item in todo if item.step is None), None)
          row = [switch] if switch is not None else []
        else:
          row = [todo[0]]
      else:
        row = [todo[0]]
        if not last and len(todo) > 1 and todo[1].step is None:
          row.append(todo[1])
      for item in row:
        todo.remove(item)
      if last:
        row.append(MORE)
      if row:
        page.append(row)
    result.append(page)
  return result


class QuickControlsPanel(Widget):
  """The settings that get changed most, one tap each, under the lane position control. Three rows, MORE for the rest.
  Off by default (NAPQuickControls). The side view (NAPNewLook) always has it."""

  def __init__(self, tune: LiveTune, tap_face_icon):
    super().__init__()
    self._controls = QuickControls(ui_state.params, tune, tap_face_icon, self._ask)
    self._pages = {rows: pages(self._controls.items, rows) for rows in range(1, ROWS + 1)}
    self._rows = ROWS
    self._page = 0
    self._touched = 0.0
    self._pressed: tuple[Item, int] | None = None
    self._bold = gui_app.font(FontWeight.BOLD)
    self._semi_bold = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(self._should_show)

  @staticmethod
  def _ask(warning: str, why: str, accept) -> None:
    decline = "Leave as it was" if warning == SHORT_GAP_WARNING else "Keep it off"
    gui_app.push_widget(WarningDialog(warning, why, decline, lambda result: accept() if result == DialogResult.CONFIRM else None))

  @staticmethod
  def _should_show() -> bool:
    if not (ui_state.quick_controls or ui_state.new_look) or ui_state.CP is None or ui_state.CP.carFingerprint != 'TESLA_MODEL_S_PREAP':
      return False
    ss = ui_state.sm['selfdriveState']
    return ss.alertSize in (AlertSize.none, AlertSize.small) and not is_banner(ss.alertType)  # the larger ones cover it

  def _update_state(self):
    super()._update_state()
    self._controls.see_calm_traffic()

  def show_event(self):
    super().show_event()
    self._page = 0

  def place(self, content_rect: rl.Rectangle, navigation: rl.Rectangle | None, bottom: float = BOTTOM) -> rl.Rectangle:
    """Below the lane position control, or below the route while there is one. As many rows as fit."""
    y = MARGIN_TOP + LANE_POSITION_HEIGHT + GAP if navigation is None else navigation.y + navigation.height - content_rect.y + GAP
    rows = max(1, min(ROWS, int((bottom - y + GAP) // (ROW_HEIGHT + GAP))))
    if rows != self._rows:
      self._rows, self._page = rows, 0
    return rl.Rectangle(content_rect.x + content_rect.width - MARGIN_RIGHT - WIDTH, content_rect.y + y, WIDTH, rows * (ROW_HEIGHT + GAP) - GAP)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect  # nothing on top, there the lane position control takes the near misses
    return rl.Rectangle(r.x - 30, r.y, r.width + 60, r.height + 24)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return self.is_visible and _contains(self._hit_rect, mouse_pos)

  def _cells(self) -> list[tuple[Item, rl.Rectangle]]:
    r, cells = self._rect, []
    for i, row in enumerate(self._pages[self._rows][self._page]):
      y = r.y + i * (ROW_HEIGHT + GAP)
      if row[0].step is not None:
        width = r.width - (MORE_WIDTH + GAP if len(row) > 1 else 0)
        cells.append((row[0], rl.Rectangle(r.x, y, width, ROW_HEIGHT)))
        if len(row) > 1:
          cells.append((row[1], rl.Rectangle(r.x + width + GAP, y, MORE_WIDTH, ROW_HEIGHT)))
        continue
      half = (r.width - GAP) / 2
      for j, item in enumerate(row):
        side = 1 if item is MORE else j
        cells.append((item, rl.Rectangle(r.x + side * (half + GAP), y, half, ROW_HEIGHT)))
    return cells

  def _key_at(self, pos: MousePos) -> tuple[Item, int] | None:
    """The item, and for a stepper -1 or 1. Its middle does nothing."""
    for item, rect in self._cells():
      if _contains(rect, pos):
        if item.step is None:
          return item, 0
        arrow = self._arrow_width(rect)
        return (item, -1) if pos.x < rect.x + arrow else (item, 1) if pos.x >= rect.x + rect.width - arrow else None
    return None

  @staticmethod
  def _arrow_width(rect: rl.Rectangle) -> float:
    return min(ARROW_WIDTH, rect.width * 0.32)

  def _handle_mouse_press(self, mouse_pos: MousePos):
    self._touched = time.monotonic()
    self._pressed = self._key_at(mouse_pos)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    key, pressed, self._pressed = self._key_at(mouse_pos), self._pressed, None
    if key is None or pressed is None or key[0] is not pressed[0] or key[1] != pressed[1]:
      return  # slid off, not a tap
    item, way = key
    if item is MORE:
      self._page = (self._page + 1) % len(self._pages[self._rows])
    elif item.step is not None:
      if item.can_step(way):
        item.step(way)
    elif item.tap is not None:
      item.tap()

  def _text(self, font: rl.Font, text: str, size: int, room: float, cx: float, cy: float, color: rl.Color):
    while size > 24 and measure_text_cached(font, text, size).x > room:
      size -= 2
    measured = measure_text_cached(font, text, size)
    rl.draw_text_ex(font, text, rl.Vector2(cx - measured.x / 2, cy - measured.y / 2), size, 0, color)

  def _render(self, rect: rl.Rectangle):
    if self._page and not self.is_pressed and time.monotonic() - self._touched > BACK_AFTER_S:
      self._page = 0
    for item, r in self._cells():
      if item.alarming():  # it says that something is off: never faded
        with calm.fading(1.0):
          self._draw(item, r)
      else:
        self._draw(item, r)

  def _draw(self, item: Item, r: rl.Rectangle):
    pressed = self._pressed if self.is_pressed and self._pressed is not None and self._pressed[0] is item else None
    cx, roundness = r.x + r.width / 2, 0.24 if r.width > ROW_HEIGHT * 1.5 else 0.2
    rl.draw_rectangle_rounded(r, roundness, 10, C.OFF_RED if item.alarming() else COLORS.BLACK_TRANSLUCENT)

    if item is MORE:
      self._press(r, roundness, pressed)
      self._text(self._bold, tr("MORE"), 44, r.width - 20, cx, r.y + 68, COLORS.WHITE)
      count = len(self._pages[self._rows])
      for i in range(count):
        rl.draw_circle(int(cx + (i - (count - 1) / 2) * min(26, (r.width - 30) / count)), int(r.y + 122), 7 if i == self._page else 5,
                       COLORS.WHITE if i == self._page else C.DIM)
      return

    on = item.on()
    room = r.width - 28
    if item.step is not None:
      arrow = self._arrow_width(r)
      room = r.width - 2 * arrow - 12
      for way, x in ((-1, r.x), (1, r.x + r.width - arrow)):
        key = rl.Rectangle(x + 8, r.y + 8, arrow - 16, r.height - 16)
        rl.draw_rectangle_rounded(key, 0.25, 10, C.KEY)
        if pressed is not None and pressed[1] == way:
          rl.draw_rectangle_rounded(key, 0.25, 10, C.PRESSED)
        draw_stepper_arrow(key.x + key.width / 2, key.y + key.height / 2, way, COLORS.WHITE if item.can_step(way) else C.DIM)
    else:
      self._press(r, roundness, pressed)
      if on:
        rl.draw_rectangle_rounded_lines_ex(r, roundness, 10, 5, COLORS.ENGAGED)
    lines = tr(item.label).split("\n")
    label_color = COLORS.WHITE if item.alarming() else COLORS.WHITE_TRANSLUCENT
    for i, line in enumerate(lines):
      self._text(self._semi_bold, line, 32 if len(lines) == 1 else 28, room, cx, r.y + (48 if len(lines) == 1 else 32 + 32 * i), label_color)
    value_color = COLORS.ENGAGED if on else COLORS.GREY if on is False and not item.alarming() else COLORS.WHITE
    self._text(self._bold, tr(item.value()), 58, room, cx, r.y + (112 if len(lines) == 1 else 122), value_color)

  def _press(self, r: rl.Rectangle, roundness: float, pressed):
    if pressed is not None:
      rl.draw_rectangle_rounded(r, roundness, 10, C.PRESSED)
