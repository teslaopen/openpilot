"""The quick controls on the comma 4: pages between the home page and the road. Swipe right on the road for the first one.
The same settings, limits and warnings as on the comma 3X (ui/lib/quick_controls.py). Off by default (NAPQuickControls)."""
import raylib_nb as rl
from openpilot.common.options import is_maverick
from openpilot.selfdrive.ui.lib.quick_controls import Item, QuickControls
from openpilot.selfdrive.ui.lib.warning_gate import driving_alert
from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
from openpilot.selfdrive.ui.lib.calm import ACCENT, KEY, LINE, PLATE, SOFT, TEXT, Palette
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, MousePos, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

MARGIN_X, MARGIN_TOP, GAP = 8, 6, 8
ROW_HEIGHT = 104
ARROW_WIDTH = 140
DOTS_Y = 231

C = Palette(
  WHITE=(rl.WHITE, TEXT),
  BACKGROUND=(rl.Color(24, 24, 24, 255), PLATE),
  KEY=(rl.Color(255, 255, 255, 30), KEY),
  PRESSED=(rl.Color(255, 255, 255, 60), KEY),
  DIM=(rl.Color(255, 255, 255, 70), LINE),
  GREY=(rl.Color(166, 166, 166, 255), SOFT),
  LABEL=(rl.Color(255, 255, 255, 200), SOFT),
  GREEN=(rl.Color(128, 216, 166, 255), ACCENT),
)


def pages(items: tuple[Item, ...]) -> list[list[list[Item]]]:
  """Two rows to a page. A stepper takes a row, two switches share one."""
  rows: list[list[Item]] = []
  steppers = [[item] for item in items if item.step is not None]
  switches = [item for item in items if item.step is None]
  pairs = [switches[i:i + 2] for i in range(0, len(switches), 2)]
  rows += steppers[:2]
  for stepper in steppers[2:]:  # one of each, so that the most used switches come early
    rows.append(stepper)
    if pairs:
      rows.append(pairs.pop(0))
  rows += pairs
  return [rows[i:i + 2] for i in range(0, len(rows), 2)]


class QuickPage(Widget):
  def __init__(self, rows: list[list[Item]], number: int, count: int):
    super().__init__()
    self.rows, self.number, self._count = rows, number, count
    self._pressed: tuple[Item, int] | None = None
    self._bold = gui_app.font(FontWeight.BOLD)
    self._semi_bold = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))

  def set_rows(self, rows: list[list[Item]], count: int) -> None:
    self.rows, self._count = rows, count

  def cells(self) -> list[tuple[Item, rl.Rectangle]]:
    r, cells = self._rect, []
    for i, row in enumerate(self.rows):
      width = (r.width - 2 * MARGIN_X - GAP * (len(row) - 1)) / len(row)
      for j, item in enumerate(row):
        cells.append((item, rl.Rectangle(r.x + MARGIN_X + j * (width + GAP), r.y + MARGIN_TOP + i * (ROW_HEIGHT + GAP), width, ROW_HEIGHT)))
    return cells

  def _key_at(self, pos: MousePos) -> tuple[Item, int] | None:
    """The item, and for a stepper -1 or 1. Its middle does nothing."""
    for item, rect in self.cells():
      if rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), rect):
        if item.step is None:
          return item, 0
        return (item, -1) if pos.x < rect.x + ARROW_WIDTH else (item, 1) if pos.x >= rect.x + rect.width - ARROW_WIDTH else None
    return None

  def _handle_mouse_press(self, mouse_pos: MousePos):
    self._pressed = self._key_at(mouse_pos)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    key, pressed, self._pressed = self._key_at(mouse_pos), self._pressed, None
    if key is None or pressed is None or key[0] is not pressed[0] or key[1] != pressed[1]:
      return  # slid off, not a tap
    item, way = key
    if item.step is not None:
      if item.can_step(way):
        item.step(way)
    elif item.tap is not None:
      item.tap()

  @staticmethod
  def _text(font: rl.Font, text: str, size: int, room: float, cx: float, cy: float, color: rl.Color):
    while size > 14 and measure_text_cached(font, text, size).x > room:
      size -= 2
    measured = measure_text_cached(font, text, size)
    rl.draw_text_ex(font, text, rl.Vector2(round(cx - measured.x / 2), round(cy - measured.y / 2)), size, 0, color)

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rec(rect, rl.BLACK)
    for item, r in self.cells():
      self._draw(item, r)
    for i in range(self._count):  # the road is to the right, so the first page is the last dot
      here = i == self._count - 1 - self.number
      rl.draw_circle(int(rect.x + rect.width / 2 + (i - (self._count - 1) / 2) * 16), int(rect.y + DOTS_Y), 4 if here else 3, C.WHITE if here else C.DIM)

  def _draw(self, item: Item, r: rl.Rectangle):
    pressed = self._pressed if self.is_pressed and self._pressed is not None and self._pressed[0] is item else None
    rl.draw_rectangle_rounded(r, 0.24, 10, C.BACKGROUND)
    on, room = item.on(), r.width - 20
    if item.step is not None:
      room = r.width - 2 * ARROW_WIDTH - 12
      for way, x in ((-1, r.x), (1, r.x + r.width - ARROW_WIDTH)):
        key = rl.Rectangle(x + 5, r.y + 5, ARROW_WIDTH - 10, r.height - 10)
        rl.draw_rectangle_rounded(key, 0.24, 10, C.KEY)
        if pressed is not None and pressed[1] == way:
          rl.draw_rectangle_rounded(key, 0.24, 10, C.PRESSED)
        self._arrow(key.x + key.width / 2, key.y + key.height / 2, way, C.WHITE if item.can_step(way) else C.DIM)
    else:
      if pressed is not None:
        rl.draw_rectangle_rounded(r, 0.24, 10, C.PRESSED)
      if on:
        rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(r.x + 1, r.y + 1, r.width - 2, r.height - 2), 0.24, 10, 3, C.GREEN)
    cx, lines = r.x + r.width / 2, item.label.split("\n")
    for i, line in enumerate(lines):
      self._text(self._semi_bold, line, 24 if len(lines) == 1 else 21, room, cx, r.y + (28 if len(lines) == 1 else 20 + 22 * i),
                 C.LABEL)
    self._text(self._bold, item.value(), 42 if len(lines) == 1 else 38, room, cx, r.y + (67 if len(lines) == 1 else 74),
               C.GREEN if on else C.GREY if on is False else C.WHITE)

  @staticmethod
  def _arrow(cx: float, cy: float, direction: int, color: rl.Color):
    tip, top, bottom = rl.Vector2(cx + direction * 18, cy), rl.Vector2(cx - direction * 14, cy - 21), rl.Vector2(cx - direction * 14, cy + 21)
    rl.draw_triangle_fan([tip, bottom, top] if direction < 0 else [tip, top, bottom], 3, color)


class QuickPages:
  def __init__(self):
    self.controls = QuickControls(ui_state.params, lambda warning, why, accept: gui_app.push_widget(RedWarning(accept, warning, why)))
    # the road is to the right of them, so the first page is the last one. One page more or less when it turns out, once the car
    # is on, who controls the speed: the pages are as many as there can be, the ones left over stay hidden
    self._items: tuple[Item, ...] = ()
    self.pages: list[QuickPage] = [QuickPage([], i, 0) for i in range(len(pages((self.controls.lane_position, *self.controls.every_item))))][::-1]
    self._shown = False
    for page in self.pages:
      page.set_visible(lambda page=page: self._shown and bool(page.rows))
    self.look_what_counts()

  def look_what_counts(self) -> None:
    """Not while they are open."""
    items = (self.controls.lane_position, *self.controls.items)
    if self._shown or items == self._items:
      return
    self._items = items
    rows = pages(items)
    for page in self.pages:
      page.set_rows(rows[page.number] if page.number < len(rows) else [], len(rows))

  @property
  def width(self) -> float:
    return sum(page.rect.width for page in self.pages if page.rows)

  @staticmethod
  def allowed() -> bool:
    return ui_state.quick_controls and not ui_state.is_body and is_maverick(ui_state.CP)

  @property
  def shown(self) -> bool:
    return self._shown

  def set_shown(self, shown: bool) -> None:
    self._shown = shown

  def must_leave(self) -> bool:
    """An alert the driver has to see: it is drawn on the road view."""
    page_is_open = self._shown and any(abs(page.rect.x) < page.rect.width / 2 for page in self.pages)
    return page_is_open and ui_state.started and driving_alert()
