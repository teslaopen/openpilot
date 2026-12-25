"""The 3X's settings in eight groups (NAPNewMenus). Which row is where and what it is called: ui/lib/settings_map.py.

The rows are the ones the old pages build, with their switches, limits and warnings. This only draws them in another place:
the name, one short line under it, and the control with the present value on the right. A tap on the name opens the explanation.
"""
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field

import raylib_nb as rl

from openpilot.selfdrive.ui.layouts.settings.menu_icons import draw_icon
from openpilot.selfdrive.ui.layouts.settings.menu_values import installed_value, is_changed
from openpilot.selfdrive.ui.lib.settings_map import BY_NAME, DEVELOPER, GROUP_OF, MENU, MOST_USED, OTHER, Setting, for_big, plain, search
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.driving_feel import StepperAction
from openpilot.selfdrive.ui.widgets.offroad_alerts import OffroadAlert
from openpilot.system.ui.lib.application import FontWeight, MousePos, gui_app
from openpilot.system.ui.lib.multilang import multilang, tr
from openpilot.system.ui.lib.scroll_panel import GuiScrollPanel
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import DialogResult, Widget
from openpilot.system.ui.widgets.keyboard import Keyboard
from openpilot.system.ui.widgets.network import PanelType as NetworkPanel
from openpilot.system.ui.widgets.list_view import DualButtonAction, ItemAction, ListItem, MultipleButtonAction, ToggleAction, button_item

RAIL = 510                  # the groups, always in sight
MARGIN = 20
GROUPS_TOP, GROUP_HEIGHT = 208, 106
CHIP_HEIGHT, CHIPS_HEIGHT = 84, 124
PART_HEIGHT, PART_GAP = 64, 26
ROW_HEIGHT, LINE_BELOW = 150, 38
PAD = 34
INDENT = 46
NAME_SIZE, NAME_SMALLEST, LINE_SIZE, MARK_SIZE, HELP_SIZE = 46, 36, 34, 25, 38
TOGGLE_REACH = 60           # a switch also takes a tap this far beside it, and above and below it
REMEMBER_S = 120.0          # coming back within this time opens the same page
REFRESH_S = 2.0
STANDING_M_S = 0.5

BACKGROUND = rl.BLACK
CARD = rl.Color(41, 41, 41, 255)
CARD_PRESSED = rl.Color(52, 52, 52, 255)
CHOSEN = rl.Color(62, 62, 62, 255)
KEY, KEY_PRESSED = rl.Color(38, 38, 38, 255), rl.Color(74, 74, 74, 255)
SEPARATOR = rl.Color(66, 66, 66, 255)
WHITE = rl.WHITE
SOFT = rl.Color(178, 178, 178, 255)
FAINT = rl.Color(138, 138, 138, 255)
HELP_COLOR = rl.Color(214, 214, 214, 255)
AMBER = rl.Color(255, 184, 77, 255)
RED = rl.Color(226, 44, 44, 255)
BLUE = rl.Color(54, 77, 239, 255)

FIND = "find"
FAULTS, WIFI, SHARE = "Faults and notices", "Wi-Fi and network", "Share drives for training"


def inside(rect: rl.Rectangle, pos) -> bool:
  return rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), rect)


@contextmanager
def english():
  """The titles as they are written in the code, whatever language is chosen now."""
  chosen, multilang._translations = multilang._translations, {}
  try:
    yield
  finally:
    multilang._translations = chosen


def as_installed(action: ItemAction | None, default) -> str:
  """The installed value in the words of the control, empty where the control has none."""
  if default is None:
    return ""
  if isinstance(action, ToggleAction):
    return tr("On") if default else tr("Off")
  if isinstance(action, MultipleButtonAction) and isinstance(default, int) and 0 <= default < len(action.buttons):
    label = action.buttons[default]
    return label() if callable(label) else label
  if isinstance(action, StepperAction) and isinstance(default, int):
    return action._label_fn(action._clamp(default))
  return ""


@dataclass
class Row:
  item: Widget               # the old page's row, or a block like the thanks at the end
  owner: Widget | None       # the page that built it and keeps it up to date
  setting: Setting | None
  line: str | None = None    # said instead of the setting's own line
  help_text: str = ""
  help_height: float = 0.0
  rect: rl.Rectangle = field(default_factory=lambda: rl.Rectangle(0, 0, 0, 0))

  @property
  def action(self) -> ItemAction | None:
    return getattr(self.item, "action_item", None)

  @property
  def name(self) -> str:
    title = getattr(self.item, "title", "")
    if self.setting is None:
      return plain(title)
    name = tr(self.setting.name)
    if name == self.setting.name and multilang.language != "en" and plain(title) != self.setting.big:
      return plain(title)  # the old page's title has a translation, the new name doesn't yet
    return name


@dataclass
class ShownPart:
  name: str
  rows: list[Row]
  top: float = 0.0           # where it starts in the page


class SettingsMenu(Widget):
  def __init__(self, params, owners: list[tuple[Widget, Callable[[], list[Widget]]]], network: Widget, wifi_name: Callable[[], str],
               firehose: Widget, on_close: Callable[[], None]):
    super().__init__()
    self._params = params
    self._owners = owners
    self._on_close = on_close
    self._fonts = {weight: gui_app.font(weight) for weight in (FontWeight.NORMAL, FontWeight.MEDIUM, FontWeight.SEMI_BOLD)}
    self._faults = OffroadAlert()
    self._faults.set_dismiss_callback(self._leave_page)
    self._fault_count = 0
    self._update_ready = False
    self._pages = {FAULTS: self._faults, WIFI: network, SHARE: firehose}
    self._page: str | None = None            # one of the pages above, in place of the rows
    self._page_shown = False
    own = [
      button_item(WIFI, lambda: tr("Open"), callback=lambda: self._open_page(WIFI)),
      button_item(SHARE, lambda: tr("Open"), callback=lambda: self._open_page(SHARE)),
      button_item(FAULTS, lambda: tr("Show"), callback=lambda: self._open_page(FAULTS), enabled=lambda: self._fault_count > 0),
    ]
    own[0].action_item.set_value(wifi_name)
    own[2].action_item.set_value(lambda: str(self._fault_count) if self._fault_count else tr("None"))
    self._own_items = own

    self._scroll = GuiScrollPanel()
    self._scroll_to: float | None = None
    self._group = MOST_USED
    self._opened: Row | None = None          # the row whose explanation shows
    self._chosen_part: tuple[int, float] | None = None
    self._pressed: tuple | None = None
    self._closed_at = -REMEMBER_S
    self._refreshed_at = 0.0
    self._query = ""
    self._keyboard = Keyboard(max_text_size=40)
    self._viewport = rl.Rectangle(0, 0, 0, 0)
    self._parts: list[ShownPart] = []
    self._content_height = 0.0
    with english():
      self._collect()
    self._choose(self._group)

  # ── The rows ──

  def _collect(self):
    self._rows: dict[str, Row] = {}
    self._unsorted: list[Row] = []
    listed = [(owner, item) for owner, items in self._owners for item in items()] + [(None, item) for item in self._own_items]
    for owner, item in listed:
      kind = type(item).__name__
      if kind in ("SectionHeader", "LineSeparator"):
        continue
      title = "Acknowledgments" if kind == "CreditsBlock" else "Reboot | Power Off" if kind == "ListItem" and not item.title else getattr(item, "title", "")
      setting = for_big(title)
      row = Row(item, owner, setting)
      if setting is None or setting.name in self._rows:
        row.setting = None
        self._unsorted.append(row)
      else:
        self._rows[setting.name] = row

  def _touch_ok(self) -> bool:
    """Rows also exist above and below what is seen: a tap there belongs to what is drawn there."""
    return self._scroll.is_touch_valid() and all(inside(self._viewport, e.pos) for e in gui_app.mouse_events if e.left_pressed)

  def adopt(self):
    """The rows listen to this page's scrolling from now on, so that a drag is not a tap."""
    for row in (*self._rows.values(), *self._unsorted):
      (row.action or row.item).set_touch_valid_callback(self._touch_ok)
      if hasattr(row.action, "sentence_case"):
        row.action.sentence_case = True

  def release(self):
    """Back to the pages that built them."""
    for row in (*self._rows.values(), *self._unsorted):
      if hasattr(row.action, "sentence_case"):
        row.action.sentence_case = False
    for owner, items in self._owners:
      if getattr(owner, "_in_tabs", False):
        owner._tabs.show()
        continue
      valid = owner._scroller.scroll_panel.is_touch_valid
      for item in items():
        item.set_touch_valid_callback(valid)

  @property
  def rows(self) -> list[Row]:
    """All rows of the shown page."""
    return [row for part in self._parts for row in part.rows]

  # ── Choosing a page ──

  def _choose(self, name: str, part: str = ""):
    self._leave_page()
    self._group = name
    self._opened, self._chosen_part, self._scroll_to = None, None, None
    self._scroll.set_offset(0)
    if name == FIND:
      self._parts = self._found_parts()
    else:
      group = next(g for g in MENU if g.name == name)
      self._parts = [ShownPart(p.name, [self._rows[s.name] for s in p.settings if s.name in self._rows]) for p in group.parts]
      if name == DEVELOPER and self._unsorted:
        self._parts.append(ShownPart(OTHER, self._unsorted))
    self._parts = [p for p in self._parts if p.rows]
    if part and self._rect.width:
      self._lay_out()
      self._go_to(next(i for i, p in enumerate(self._parts) if p.name == part))

  def _found_parts(self) -> list[ShownPart]:
    if self._query:
      rows = []
      for setting in search(self._query):
        if row := self._rows.get(setting.name):
          place = tr(GROUP_OF[setting.name].name)
          rows.append(Row(row.item, row.owner, setting, line=f"{place}. {tr(setting.line)}" if setting.line else place))
      return [ShownPart(tr("Nothing found") if not rows else tr("Found"), rows)] if rows else []
    changed = []
    for setting_name, row in self._rows.items():
      if row.setting is not None and is_changed(self._params, row.setting.key):
        before = as_installed(row.action, installed_value(self._params, row.setting.key))
        line = tr("As installed: {}").format(before) if before else tr(row.setting.line)
        changed.append(Row(row.item, row.owner, row.setting, line=f"{tr(GROUP_OF[setting_name].name)}. {line}"))
    order = {name: i for i, name in enumerate(BY_NAME)}
    changed.sort(key=lambda r: order[r.setting.name])
    return [ShownPart(tr("Changed by you"), changed)] if changed else []

  def _open_page(self, name: str):
    self._leave_page()
    self._page = name
    self._refresh(force=True)
    if self._shown:
      self._show_page()

  def _show_page(self):
    if self._page is not None and not self._page_shown:
      self._pages[self._page].show_event()
      self._page_shown = True

  def _hide_page(self):
    if self._page is not None and self._page_shown:
      self._pages[self._page].hide_event()
      self._page_shown = False

  def _leave_page(self):
    self._hide_page()
    self._page = None

  def open(self, group: str, part: str = "", page: str | None = None):
    """From outside the settings: a certain place in them."""
    self._closed_at = time.monotonic()  # stays when the settings open
    self._choose(group, part)
    if page is not None:
      self._open_page(page)

  _shown = False

  def show_event(self):
    super().show_event()
    self._shown = True
    if time.monotonic() - self._closed_at > REMEMBER_S:
      self._query = ""
      self._choose(MOST_USED)
    elif self._group == FIND:
      self._choose(FIND)
    self._refresh(force=True)
    self._show_page()

  def hide_event(self):
    super().hide_event()
    self._shown = False
    self._closed_at = time.monotonic()
    self._hide_page()

  def _refresh(self, force: bool = False):
    if force or time.monotonic() - self._refreshed_at > REFRESH_S:
      self._refreshed_at = time.monotonic()
      self._fault_count = self._faults.refresh()
      self._update_ready = self._params.get_bool("UpdateAvailable") or self._params.get_bool("UpdaterFetchAvailable")
      if self._page == FAULTS and not self._fault_count:
        self._leave_page()

  # ── Finding ──

  def _may_type(self) -> bool:
    if ui_state.is_offroad():
      return True
    sm = ui_state.sm
    return bool(sm.seen["carState"] and sm.valid["carState"] and abs(sm["carState"].vEgo) < STANDING_M_S)

  def _ask_for_words(self):
    if not self._may_type():
      return
    def answered(result: DialogResult):
      if result == DialogResult.CONFIRM:
        self._query = self._keyboard.text.strip()
        self._choose(FIND)
    self._keyboard.reset(min_text_size=0)
    self._keyboard.set_title(tr("Find a setting"), tr("A word like \"gap\", \"night\" or \"blinker\""))
    self._keyboard.set_text(self._query)
    self._keyboard.set_callback(answered)
    gui_app.push_widget(self._keyboard)

  # ── Where everything is ──

  def _text_width(self, text: str, size: int, weight=FontWeight.MEDIUM) -> float:
    return measure_text_cached(self._fonts[weight], text, size).x

  def _text(self, text: str, x: float, y: float, size: int, color: rl.Color, weight=FontWeight.MEDIUM):
    rl.draw_text_ex(self._fonts[weight], text, rl.Vector2(round(x), round(y)), size, 0, color)

  def _close_rect(self) -> rl.Rectangle:
    return rl.Rectangle(self._rect.x + 30, self._rect.y + 40, 210, 130)

  def _find_rect(self) -> rl.Rectangle:
    return rl.Rectangle(self._rect.x + 260, self._rect.y + 40, 210, 130)

  def _group_rect(self, i: int) -> rl.Rectangle:
    return rl.Rectangle(self._rect.x + 20, self._rect.y + GROUPS_TOP + i * GROUP_HEIGHT, RAIL - 40, GROUP_HEIGHT - 8)

  def _head_height(self) -> float:
    if self._page is not None or self._group == FIND:
      return CHIPS_HEIGHT + 10
    return CHIPS_HEIGHT if len(self._parts) > 1 else 24

  def _head_rect(self) -> rl.Rectangle:
    return rl.Rectangle(self._rect.x + RAIL, self._rect.y, self._rect.width - RAIL - MARGIN, self._head_height())

  def _chip_rects(self) -> tuple[int, list[rl.Rectangle]]:
    """As wide as the words need, the rest shared, smaller letters if they don't fit."""
    head, gap, size = self._head_rect(), 14, 40
    names = [tr(p.name) for p in self._parts]
    while size > 26 and sum(self._text_width(n, size) for n in names) > head.width - len(names) * (gap + 40):
      size -= 2
    widths = [self._text_width(n, size) for n in names]
    pad = min(90.0, (head.width - gap * (len(names) - 1) - sum(widths)) / len(names))
    rects, x = [], head.x
    for width in widths:
      rects.append(rl.Rectangle(x, head.y + 24, width + pad, CHIP_HEIGHT))
      x += width + pad + gap
    return size, rects

  def _row_height(self, row: Row, width: float) -> float:
    if not row.item.is_visible:
      return 0
    if not isinstance(row.item, ListItem):
      row.item.set_parent_rect(rl.Rectangle(0, 0, width, 0))
      return row.item.rect.height + 30
    height = ROW_HEIGHT + (LINE_BELOW if self._line_goes_below(row, width) else 0)
    if row is self._opened:
      row.item._update_state()
      row.help_height = row.item._html_renderer.get_total_height(int(width - 2 * PAD))
      height += row.help_height + (HELP_SIZE * 1.5 if row.help_text else 0) + 24
    return height

  def _action_width(self, row: Row) -> float:
    return row.action.get_width_hint() if row.action is not None else 0

  def _is_wide(self, row: Row) -> bool:
    return isinstance(row.action, DualButtonAction)  # two buttons over the whole width

  def _indent(self, row: Row) -> float:
    return INDENT if row.line is None and row.setting is not None and row.setting.needs and self._group != MOST_USED else 0

  def _line_of(self, row: Row) -> str:
    if row.line is not None:
      return row.line
    if row.setting is None or not row.setting.line:
      return ""
    if self._waits_for(row):
      return tr("Only with \"{}\" on.").format(tr(row.setting.needs))
    return tr(row.setting.line)

  def _waits_for(self, row: Row) -> bool:
    """Set, but without effect now: what it belongs to is off."""
    parent = self._rows.get(row.setting.needs) if row.setting is not None and row.setting.needs else None
    return parent is not None and isinstance(parent.action, ToggleAction) and not parent.action.get_state()

  def _line_goes_below(self, row: Row, width: float) -> bool:
    room = width - 2 * PAD - self._indent(row) - self._action_width(row) - 30
    return not self._is_wide(row) and self._text_width(self._line_of(row), LINE_SIZE, FontWeight.NORMAL) > room

  def _lay_out(self):
    head = self._head_rect()
    self._viewport = rl.Rectangle(head.x, head.y + head.height, head.width, self._rect.height - head.height)
    y = 0.0
    for i, part in enumerate(self._parts):
      part.top = y
      if self._has_title(i):
        y += PART_HEIGHT
      for row in part.rows:
        height = self._row_height(row, head.width)
        row.rect = rl.Rectangle(head.x, y, head.width, height)
        y += height
      y += PART_GAP
    self._content_height = y + 10

  def _has_title(self, part: int) -> bool:
    """The chip above already says where the page starts."""
    return bool(self._parts[part].name) and (part > 0 or self._group == FIND)

  def _most_scroll(self) -> float:
    return max(0.0, self._content_height - self._viewport.height)

  def _go_to(self, part: int):
    self._scroll_to = -min(self._parts[part].top, self._most_scroll())
    self._chosen_part = (part, self._scroll_to)

  def _current_part(self) -> int:
    offset = self._scroll.offset
    if self._chosen_part is not None and (self._scroll_to is not None or abs(offset - self._chosen_part[1]) < 4):
      return self._chosen_part[0]
    self._chosen_part = None
    if offset <= -self._most_scroll() + 4 and self._most_scroll() > 0:
      return len(self._parts) - 1
    return max((i for i, p in enumerate(self._parts) if p.top <= -offset + 80), default=0)

  # ── Touch ──

  def _target(self, pos: MousePos) -> tuple | None:
    """What is under the finger, outside of the controls, which listen for themselves."""
    if inside(self._close_rect(), pos):
      return ("close",)
    if inside(self._find_rect(), pos):
      return ("find",)
    for i, group in enumerate(MENU):
      if inside(self._group_rect(i), pos):
        return ("group", group.name)
    head = self._head_rect()
    if self._page is not None:
      if not inside(head, pos):
        return None
      return ("back",) if pos.x < head.x + 330 else ("advanced",) if self._page == WIFI and pos.x > head.x + head.width - 360 else None
    if self._group == FIND and inside(head, pos):
      return ("clear",) if self._query and pos.x > head.x + head.width - 150 else ("words",)
    if len(self._parts) > 1 and inside(head, pos):
      return next((("chip", i) for i, r in enumerate(self._chip_rects()[1]) if inside(rl.Rectangle(r.x, head.y, r.width, head.height), pos)), None)
    if inside(self._viewport, pos):
      for row in self.rows:
        at = self._on_screen(row)
        if row.rect.height and inside(at, pos):
          if row.action is not None and not self._is_wide(row):
            control = self._action_rect(row, at)
            if isinstance(row.action, ToggleAction):
              reach = rl.Rectangle(control.x - TOGGLE_REACH, at.y, control.width + TOGGLE_REACH + PAD, ROW_HEIGHT)
              if inside(row.action.toggle.rect, pos):
                return None
              if inside(reach, pos):
                return ("switch", row.item)
            elif inside(control, pos):
              return None
          return None if self._is_wide(row) else ("row", row.item)
    return None

  def _handle_mouse_press(self, mouse_pos: MousePos):
    self._pressed = self._target(mouse_pos)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    pressed, self._pressed = self._pressed, None
    if pressed is None or pressed != self._target(mouse_pos):
      return
    match pressed:
      case ("close",):
        self._on_close()
      case ("find",):
        self._query = ""
        self._choose(FIND)
      case ("group", str(name)):
        self._choose(name)
      case ("back",):
        if self._page == WIFI and self._pages[WIFI]._current_panel == NetworkPanel.ADVANCED:
          self._pages[WIFI]._set_current_panel(NetworkPanel.WIFI)
        else:
          self._leave_page()
      case ("advanced",):
        self._pages[WIFI]._set_current_panel(NetworkPanel.ADVANCED)
      case ("words",):
        self._ask_for_words()
      case ("clear",):
        self._query = ""
        self._choose(FIND)
      case ("chip", int(i)):
        self._go_to(i)
      case ("switch", item) if self._scroll.is_touch_valid():
        if item.action_item.enabled:
          item.action_item.toggle._handle_mouse_release(mouse_pos)
      case ("row", item) if self._scroll.is_touch_valid():
        self._open_help(next(r for r in self.rows if r.item is item))

  def _open_help(self, row: Row):
    if row is self._opened:
      self._opened = None
      return
    item = row.item
    notes = []
    if row.setting is not None:
      if row.setting.asks:
        notes.append(tr("Shows a safety warning first."))
      before = as_installed(row.action, installed_value(self._params, row.setting.key)) if row.setting.key else ""
      if before:
        notes.append(tr("As installed: {}.").format(before))
    if not getattr(item, "description", "") and not notes:
      return
    row.help_text = " ".join(notes)
    self._opened = row
    if item.description_opened_callback is not None:
      item.description_opened_callback()
    self._lay_out()
    bottom = row.rect.y + row.rect.height + 20
    if bottom + self._scroll.offset > self._viewport.height:  # show all of it, but never push its name away
      self._scroll_to = -min(bottom - self._viewport.height, row.rect.y - 10, self._most_scroll())

  # ── Drawing ──

  def _update_state(self):
    self._refresh()
    seen = set()
    for row in (*self.rows, *([self._rows["Check for updates"]] if "Check for updates" in self._rows else [])):
      if row.owner is not None and id(row.owner) not in seen:
        seen.add(id(row.owner))
        row.owner._update_state()

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rec(rect, BACKGROUND)
    self._lay_out()
    self._draw_rail()
    if self._page is not None:
      self._draw_page()
      return
    self._draw_rows()
    if self._group == FIND:
      self._draw_find_head()
    elif len(self._parts) > 1:
      self._draw_chips()

  def _is_down(self, *target) -> bool:
    return self.is_pressed and self._pressed == target

  def _draw_rail(self):
    for rect, icon, chosen in ((self._close_rect(), "close", False), (self._find_rect(), "find", self._group == FIND)):
      rl.draw_rectangle_rounded(rect, 0.5, 14, KEY_PRESSED if self._is_down(icon) else CHOSEN if chosen else KEY)
      draw_icon(icon, rect.x + rect.width / 2, rect.y + rect.height / 2, 32, WHITE, 7)
    for i, group in enumerate(MENU):
      rect, chosen = self._group_rect(i), group.name == self._group
      if chosen or self._is_down("group", group.name):
        rl.draw_rectangle_rounded(rect, 0.35, 12, CHOSEN if chosen else KEY)
      color, middle = WHITE if chosen else SOFT, rect.y + rect.height / 2
      draw_icon(group.name, rect.x + 52, middle, 25, color)
      name, size = tr(group.name), 44
      while size > 30 and self._text_width(name, size) > rect.width - 114:
        size -= 1
      self._text(name, rect.x + 100, middle - measure_text_cached(self._fonts[FontWeight.MEDIUM], name, size).y / 2, size, color)
      if badge := self._badge(group.name):
        text, back = badge
        center = rl.Vector2(rect.x + 80, middle - 22)
        rl.draw_circle_v(center, 25, CHOSEN if chosen else BACKGROUND)
        rl.draw_circle_v(center, 21, back)
        at = measure_text_cached(self._fonts[FontWeight.SEMI_BOLD], text, 26)
        self._text(text, center.x - at.x / 2, center.y - at.y / 2, 26, WHITE, FontWeight.SEMI_BOLD)

  def _badge(self, group: str) -> tuple[str, rl.Color] | None:
    """Something waits there: faults in red with their number, an update in blue."""
    if group != GROUP_OF[FAULTS].name:
      return None
    return (str(self._fault_count), RED) if self._fault_count else ("1", BLUE) if self._update_ready else None

  def _draw_page(self):
    head = self._head_rect()
    back = rl.Rectangle(head.x, head.y + 24, 300, CHIP_HEIGHT + 10)
    rl.draw_rectangle_rounded(back, 0.5, 12, KEY_PRESSED if self._is_down("back") else KEY)
    middle = back.y + back.height / 2
    draw_icon("back", back.x + 50, middle, 24, WHITE, 6)
    self._text(tr("Back"), back.x + 90, middle - measure_text_cached(self._fonts[FontWeight.MEDIUM], "Back", 44).y / 2, 44, WHITE)
    self._text(tr(self._page), back.x + 340, middle - measure_text_cached(self._fonts[FontWeight.MEDIUM], "Back", 50).y / 2, 50, WHITE)
    view = self._viewport
    page = rl.Rectangle(view.x, view.y, view.width, view.height - 24)
    if self._page == WIFI:
      self._draw_network(page, head, back)
    else:
      self._pages[self._page].render(page)

  def _draw_network(self, page: rl.Rectangle, head: rl.Rectangle, back: rl.Rectangle):
    """Its two halves, with this page's key for the second one instead of its own."""
    network = self._pages[WIFI]
    if network._current_panel == NetworkPanel.ADVANCED:
      network._advanced_panel.render(page)
      return
    network._wifi_panel.render(page)
    key = rl.Rectangle(head.x + head.width - 330, back.y, 330, back.height)
    rl.draw_rectangle_rounded(key, 0.5, 12, KEY_PRESSED if self._is_down("advanced") else KEY)
    at = measure_text_cached(self._fonts[FontWeight.MEDIUM], tr("Advanced"), 44)
    self._text(tr("Advanced"), key.x + (key.width - at.x) / 2, key.y + (key.height - at.y) / 2, 44, WHITE)

  def _draw_find_head(self):
    head = self._head_rect()
    box = rl.Rectangle(head.x, head.y + 24, head.width, CHIP_HEIGHT + 14)
    may = self._may_type()
    rl.draw_rectangle_rounded(box, 0.5, 12, KEY_PRESSED if self._is_down("words") else KEY)
    middle = box.y + box.height / 2
    draw_icon("find", box.x + 54, middle, 24, SOFT, 5)
    text = self._query or (tr("Find a setting") if may else tr("Typing works while you stand still"))
    self._text(text, box.x + 100, middle - measure_text_cached(self._fonts[FontWeight.MEDIUM], text, 44).y / 2, 44, WHITE if self._query else SOFT)
    if self._query:
      draw_icon("close", box.x + box.width - 60, middle, 22, SOFT, 5)

  def _draw_chips(self):
    size, rects = self._chip_rects()
    current = self._current_part()
    for i, (part, rect) in enumerate(zip(self._parts, rects, strict=True)):
      rl.draw_rectangle_rounded(rect, 0.6, 12, KEY_PRESSED if self._is_down("chip", i) else CHOSEN if i == current else KEY)
      name = tr(part.name)
      at = measure_text_cached(self._fonts[FontWeight.MEDIUM], name, size)
      self._text(name, rect.x + (rect.width - at.x) / 2, rect.y + (rect.height - at.y) / 2, size, WHITE if i == current else SOFT)

  def _draw_rows(self):
    view = self._viewport
    if self._scroll_to is not None:
      if any(e.left_pressed for e in gui_app.mouse_events):
        self._scroll_to = None
      else:
        left = self._scroll_to - self._scroll.offset
        self._scroll.set_offset(self._scroll_to if abs(left) < 3 else self._scroll.offset + left * min(1.0, 12.0 / max(20, gui_app.target_fps)))
        self._scroll_to = None if abs(left) < 3 else self._scroll_to
    offset = self._scroll.update(view, rl.Rectangle(0, 0, view.width, self._content_height))
    if not self._parts:
      text = tr("Nothing found for this word.") if self._query else tr("Nothing changed: everything is as it was installed.")
      self._text(text, view.x + PAD, view.y + 40, 44, SOFT, FontWeight.NORMAL)
      return

    rl.begin_scissor_mode(int(view.x), int(view.y), int(view.width), int(view.height))
    for n, part in enumerate(self._parts):
      if self._has_title(n):
        self._text(tr(part.name), view.x + PAD, view.y + part.top + offset + 10, 36, SOFT, FontWeight.SEMI_BOLD)
      rows = [r for r in part.rows if r.rect.height > 0]
      if rows:
        top, bottom = rows[0].rect.y, rows[-1].rect.y + rows[-1].rect.height
        self._draw_card(rl.Rectangle(view.x, view.y + top + offset, view.width, bottom - top))
      for i, row in enumerate(rows):
        at = self._on_screen(row)
        if at.y + at.height > view.y and at.y < view.y + view.height:
          self._draw_row(row, at)
          if i:
            rl.draw_rectangle(int(at.x + PAD + self._indent(row)), int(at.y), int(at.width - 2 * PAD - self._indent(row)), 2, SEPARATOR)
    rl.end_scissor_mode()
    if (most := self._most_scroll()) > 0:
      length = max(90.0, view.height * view.height / self._content_height)
      share = min(1.0, max(0.0, -offset / most))
      rl.draw_rectangle_rounded(rl.Rectangle(view.x + view.width + 6, view.y + (view.height - length) * share, 8, length), 1.0, 6, rl.Color(255, 255, 255, 90))

  def _draw_card(self, card: rl.Rectangle):
    """Only the seen part, with its corners a little outside of the window where the card goes on."""
    view, radius = self._viewport, 30
    top, bottom = max(card.y, view.y - 2 * radius), min(card.y + card.height, view.y + view.height + 2 * radius)
    if bottom > top:
      rl.draw_rectangle_rounded(rl.Rectangle(card.x, top, card.width, bottom - top), min(1.0, 2 * radius / min(card.width, bottom - top)), 10, CARD)

  def _on_screen(self, row: Row) -> rl.Rectangle:
    return rl.Rectangle(row.rect.x, self._viewport.y + row.rect.y + self._scroll.offset, row.rect.width, row.rect.height)

  def _action_rect(self, row: Row, at: rl.Rectangle) -> rl.Rectangle:
    if self._is_wide(row):
      return rl.Rectangle(at.x + PAD, at.y, at.width - 2 * PAD, ROW_HEIGHT)
    width = min(self._action_width(row), at.width - 2 * PAD - self._indent(row) - 260)
    return rl.Rectangle(at.x + at.width - PAD - width, at.y, width, ROW_HEIGHT)

  def _marks(self, row: Row) -> tuple[str, bool]:
    experimental = row.setting.experimental if row.setting is not None else getattr(row.item, "title", "").endswith(" (experimental)")
    return (tr("EXPERIMENTAL") if experimental else ""), row.setting is not None and row.setting.asks

  def _draw_row(self, row: Row, at: rl.Rectangle):
    item = row.item
    if not isinstance(item, ListItem):
      item.set_position(at.x, at.y + 24)
      item.set_parent_rect(at)
      item.render()
      return
    if self._is_down("row", item) and self._scroll.is_touch_valid():
      rl.draw_rectangle_rounded(rl.Rectangle(at.x + 8, at.y + 6, at.width - 16, at.height - 12), 0.15, 8, CARD_PRESSED)

    if self._is_wide(row):
      control = self._action_rect(row, at)
      if item.action_item.render(control) and item.callback:
        item.callback()
      return

    control = self._action_rect(row, at) if row.action is not None else rl.Rectangle(at.x + at.width - PAD, at.y, 0, ROW_HEIGHT)
    left, line, below = at.x + PAD + self._indent(row), self._line_of(row), self._line_goes_below(row, at.width)
    if self._indent(row):
      rl.draw_rectangle_rounded(rl.Rectangle(at.x + PAD + 10, at.y + 36, 5, ROW_HEIGHT - 72), 1.0, 4, rl.Color(96, 96, 96, 255))
    self._draw_name(row, left, control.x - 30, at.y + (34 if line and not below else 50), waits=self._waits_for(row))
    if line:
      self._text(line, left, at.y + (ROW_HEIGHT - 22 if below else 92), LINE_SIZE, SOFT, FontWeight.NORMAL)

    if row is self._opened:
      y = at.y + ROW_HEIGHT + (LINE_BELOW if below else 0)
      item._html_renderer._text_color, before = HELP_COLOR, item._html_renderer._text_color
      item._html_renderer.render(rl.Rectangle(left, y, at.width - 2 * PAD, row.help_height))
      item._html_renderer._text_color = before
      if row.help_text:
        self._text(row.help_text, left, y + row.help_height + 4, LINE_SIZE, AMBER if row.setting is not None and row.setting.asks else SOFT)

    if row.action is not None and row.action.render(control) and row.action.enabled and item.callback:
      item.callback()

  def _draw_name(self, row: Row, x: float, right: float, y: float, waits: bool):
    name, size = row.name, NAME_SIZE
    word, asks = self._marks(row)
    marks = (self._text_width(word, MARK_SIZE, FontWeight.SEMI_BOLD) + 44 if word else 0) + (58 if asks else 0)
    while size > NAME_SMALLEST and self._text_width(name, size) + marks > right - x:
      size -= 1
    lines = [name] if self._text_width(name, size) + marks <= right - x + 2 else wrap_text(self._fonts[FontWeight.MEDIUM], name, size, int(right - x))
    if len(lines) > 1:
      y -= 26
    color = SOFT if waits else WHITE
    for i, text in enumerate(lines[:2]):
      self._text(text, x, y + i * size * 1.2, size, color)
    if len(lines) > 1:
      return
    x += self._text_width(name, size) + 18
    middle = y + measure_text_cached(self._fonts[FontWeight.MEDIUM], name, size).y / 2
    if asks:
      draw_icon("Warnings", x + 20, middle, 18, AMBER, 4)
      x += 58
    if word:
      width = self._text_width(word, MARK_SIZE, FontWeight.SEMI_BOLD)
      rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(x, middle - 21, width + 26, 42), 0.5, 8, 3, AMBER)
      self._text(word, x + 13, middle - measure_text_cached(self._fonts[FontWeight.SEMI_BOLD], word, MARK_SIZE).y / 2, MARK_SIZE, AMBER, FontWeight.SEMI_BOLD)
