"""The comma 4's settings in the same eight groups as the 3X (NAPNewMenus). Which button is where and what it is called:
ui/lib/settings_map.py. The buttons are the ones the old pages build, with their choices and warnings."""
from collections.abc import Callable

import raylib_nb as rl

from openpilot.selfdrive.ui.layouts.settings.menu_icons import draw_icon
from openpilot.selfdrive.ui.layouts.settings.menu_values import is_changed
from openpilot.selfdrive.ui.lib.settings_map import DEVELOPER, MENU, OTHER, Group, Setting, for_small, plain
from openpilot.selfdrive.ui.mici.layouts.offroad_alerts import draw_card
from openpilot.selfdrive.ui.mici.widgets.button import BaseButton, BigButton, BigMultiToggle, BigToggle
from openpilot.selfdrive.ui.mici.widgets.info import InfoLayoutMici
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import UnifiedLabel
from openpilot.system.ui.widgets.scroller import NavScroller

AMBER = rl.Color(255, 184, 77, 255)
RED = rl.Color(226, 44, 44, 255)
BLUE = rl.Color(54, 77, 239, 255)
SOFT = rl.Color(178, 178, 178, 255)
CHANGED = "Changed by you"
REPLACED = {"settings in groups"}         # the switch of the groups that these menus take the place of
AS_WRITTEN = ("Wi-Fi", "MAX", "SSH", "ADB", "UI", "ABS", "EPAS", "MARK")
OWN_WORDS = ("PairBigButton",)            # change their words by themselves
SAID_BY_NAME = ("Update steering software (EPAS)", "Put the original software back")  # their second line is part of the new name
SIZES = (48, 44, 40, 36, 33)
LINE_HEIGHT = 1.16 * 0.9
BESIDE_PILL = 272                         # the first line ends before the switch at the top right
MARK_SIZE = 25


def small_name(name: str) -> str:
  """In small letters, as everywhere on the comma 4."""
  words = [w if any(a in w for a in AS_WRITTEN) else w.lower() for w in name.split(" ")]
  return " ".join(words)


def title_of(button: Widget) -> str:
  if isinstance(button, InfoLayoutMici):
    return button.title1.text
  text = getattr(button, "text", "") or getattr(button, "title", "")
  return plain(text)


def break_lines(text: str, size: int, first: int, rest: int) -> list[str]:
  """The first line is shorter, because the switch is beside it."""
  font, words, line = gui_app.font(FontWeight.BOLD), text.split(" "), ""
  while words and measure_text_cached(font, f"{line} {words[0]}".strip(), size).x <= first:
    line = f"{line} {words.pop(0)}".strip()
  if not line:
    return []
  return [line, *(wrap_text(font, " ".join(words), size, rest) if words else [])]


def fit(button: BigButton, name: str, marked: bool) -> tuple[str, int]:
  """The name with its line breaks, in the largest letters that fit."""
  width = button._title_width_hint()
  first = min(width, BESIDE_PILL) if isinstance(button, BigToggle) else width
  # a value under it takes a line, and so does "experimental" above it
  room = button.rect.height - 2 * button.LABEL_VERTICAL_PADDING - (44 if button.value.strip() else 0) - (MARK_SIZE * 1.3 if marked else 0)
  font = gui_app.font(FontWeight.BOLD)
  for size in SIZES:
    lines = break_lines(name, size, width if marked else first, first)
    if lines and len(lines) * size * LINE_HEIGHT <= room and all(measure_text_cached(font, line, size).x <= first for line in lines[1:]):
      return "\n".join(lines), size
  return name, SIZES[-1]


class PartTitle(Widget):
  """The name of a part of a page, between its buttons."""
  def __init__(self, name: str):
    super().__init__()
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self._lines = wrap_text(self._font, small_name(name), 32, 190)
    width = max(measure_text_cached(self._font, line, 32).x for line in self._lines)
    self.set_rect(rl.Rectangle(0, 0, round(width) + 30, 180))

  def _render(self, _):
    height = 32 * 1.16
    y = self._rect.y + (self._rect.height - height * len(self._lines)) / 2
    for line in self._lines:
      rl.draw_text_ex(self._font, line, rl.Vector2(self._rect.x + 15, y), 32, 0, SOFT)
      y += height


class GroupPage(NavScroller):
  def __init__(self, parts: list[tuple[str, list[Widget]]], ticks: list[Callable[[], None]]):
    super().__init__()
    self._ticks = ticks
    for i, (name, buttons) in enumerate(parts):
      if name and i:
        self._scroller.add_widget(PartTitle(name))
      for button in buttons:
        button._touch_valid_callback = None  # it listens to the row it is in now, so that a drag is not a tap
      self._scroller.add_widgets(buttons)

  def _update_state(self):
    super()._update_state()
    for tick in self._ticks:
      tick()

  def show_button(self, button: Widget, then: Callable[[], None]):
    """Once the page is up: moves to the button and makes it grow for a moment."""
    def show():
      self._scroller._layout()
      offset = (button.rect.x + button.rect.width / 2) - (self._rect.x + self._rect.width / 2)
      self._scroller.scroll_to(offset, smooth=True)
      if isinstance(button, BigButton):
        button.trigger_grow_animation()
      then()
    self.set_shown_callback(show)


class GroupButton(BaseButton):
  """A group on the home row, only as wide as its words, so that the edge of the next one shows."""
  MIN_WIDTH = 220

  def __init__(self, name: str, line: str):
    super().__init__("", small_name(name))
    self.text, self.value = small_name(name), line
    self._icon_name = name
    self._badge: Callable[[], tuple[int, rl.Color]] = lambda: (0, RED)
    self._name = UnifiedLabel(self.text, 38, FontWeight.BOLD, rl.Color(255, 255, 255, 230), wrap_text=False)
    self._line = UnifiedLabel(line, 26, FontWeight.ROMAN, SOFT, wrap_text=False)
    self._click_delay = 0.075
    self._fit_width()

  def _fit_width(self):
    words = max(measure_text_cached(gui_app.font(FontWeight.BOLD), self.text, 38).x, measure_text_cached(gui_app.font(FontWeight.ROMAN), self.value, 26).x)
    self.set_rect(rl.Rectangle(self._rect.x, self._rect.y, max(self.MIN_WIDTH, round(words) + 56), 180))

  def set_value(self, value: str):
    if value != self.value:
      self.value = value
      self._line.set_text(value)
      self._fit_width()

  def set_badge(self, badge: Callable[[], tuple[int, rl.Color]]):
    self._badge = badge

  def _render(self, _):
    draw_card(self._rect, self.is_pressed)
    alpha = 230 if self.enabled else 90
    x, y = self._rect.x + 26, self._rect.y
    draw_icon(self._icon_name, x + 24, y + 48, 24, rl.Color(255, 255, 255, alpha), 4)
    self._name.set_color(rl.Color(255, 255, 255, alpha))
    self._name.render(rl.Rectangle(x, y + 84, self._rect.width - 36, 46))
    self._line.render(rl.Rectangle(x, y + 128, self._rect.width - 36, 34))
    count, color = self._badge()
    if count:
      font, bx, by = gui_app.font(FontWeight.SEMI_BOLD), self._rect.x + self._rect.width - 44, y + 46
      size = measure_text_cached(font, str(count), 28)
      rl.draw_circle_v(rl.Vector2(bx, by), 21, color)
      rl.draw_text_ex(font, str(count), rl.Vector2(bx - size.x / 2, by - size.y / 2), 28, 0, rl.WHITE)


class PageButton(BigButton):
  """Opens a page of its own, and says how things stand there."""
  def __init__(self, text: str, value: Callable[[], str], callback: Callable[[], None]):
    super().__init__(text, value())
    self._read = value
    self.set_click_callback(callback)

  def _update_state(self):
    super()._update_state()
    if (value := self._read()) != self.value:
      self.set_value(value)


class SettingsMenuMici:
  """Gives the old pages' buttons their new names and places. The home row of the settings shows its group buttons."""

  def __init__(self, params, pages: list[tuple[Widget, Callable[[], list[Widget]]]], own: dict[str, Widget]):
    self._params = params
    self._pages = pages
    self._renamed: list[tuple[Widget, str, str, str]] = []
    self._buttons: dict[str, Widget] = {}
    self._unsorted: list[Widget] = []
    for button in [b for _, buttons in pages for b in buttons()]:
      setting = for_small(title_of(button))
      if setting is not None and setting.name not in self._buttons:
        self._buttons[setting.name] = button
      elif title_of(button) not in REPLACED:
        self._unsorted.append(button)
    self._buttons.update(own)
    self._settings: dict[str, Setting] = {s.name: s for g in MENU for s in g.settings}

    self.groups: dict[str, GroupButton] = {}
    for group in MENU:
      button = GroupButton(group.name, group.small_line)
      button.set_click_callback(lambda name=group.name: self.open(name))
      self.groups[group.name] = button
    self.changed = GroupButton(CHANGED, " ")
    self.changed.set_click_callback(lambda: self._push([("", self.changed_buttons())]))

  # ── Names ──

  def rename(self):
    """The names of the new menus on the old pages' buttons, with the marks that all screens share."""
    for name, button in self._buttons.items():
      setting = self._settings[name]
      if type(button).__name__ in OWN_WORDS:
        continue
      self._renamed.append((button, getattr(button, "text", ""), getattr(button, "title", ""), getattr(button, "value", "")))
      if isinstance(button, BaseButton):
        button.title = small_name(name)
      if not isinstance(button, BigButton):
        continue
      if name in SAID_BY_NAME:
        button.set_value("")
      marked = setting.experimental and not button.value.strip()
      if marked or isinstance(button, BigToggle) or small_name(name) != " ".join(button.text.split()):
        text, button.menu_font_size = fit(button, small_name(name), marked)
        button.set_text(text)
      if marked or setting.asks:
        button.menu_marks = lambda y, b=button, m=marked, a=setting.asks: draw_marks(b, y, m, a)

  def names_back(self):
    for button, text, title, value in self._renamed:
      if isinstance(button, BaseButton):
        button.title = title
      if isinstance(button, BigButton):
        button.menu_font_size, button.menu_marks = None, None
        button.set_text(text)
        if not button.value:
          button.set_value(value)
    self._renamed.clear()

  # ── Pages ──

  def parts(self, group: Group) -> list[tuple[str, list[Widget]]]:
    parts = [(p.name, [self._buttons[s.name] for s in p.settings if s.name in self._buttons]) for p in group.parts]
    if group.name == DEVELOPER and self._unsorted:
      parts.append((OTHER, self._unsorted))
    return [(name, buttons) for name, buttons in parts if buttons]

  def changed_buttons(self) -> list[Widget]:
    return [b for name, b in self._buttons.items() if is_changed(self._params, self._settings[name].key)]

  def button(self, name: str) -> Widget:
    return self._buttons[name]

  def open(self, name: str) -> GroupPage:
    return self._push(self.parts(next(g for g in MENU if g.name == name)))

  def _push(self, parts: list[tuple[str, list[Widget]]]) -> GroupPage:
    for page, _ in self._pages:
      if hasattr(page, "_update_toggles"):
        page._update_toggles()
    for name, button in self._buttons.items():
      refresh_button(button, self._params, self._settings[name].key)
    if any(b is self._buttons.get("Pair with comma connect") for _, buttons in parts for b in buttons):
      ui_state.prime_state.start_onroad_fetch_window()
    page = GroupPage(parts, [page.tick for page, _ in self._pages if hasattr(page, "tick")])
    gui_app.push_widget(page)
    return page

  def count(self):
    """How many settings differ from a new installation, on the last card."""
    count = len(self.changed_buttons())
    self.changed.set_value("1 setting" if count == 1 else f"{count} settings")
    self.changed.set_enabled(count > 0)


def refresh_button(button: Widget, params, key: str | None):
  """A change made elsewhere, like on the driving screen, shows when the page opens."""
  if key and type(button).__name__ in ("BigMultiParamToggle",):
    button._load_value()
  elif hasattr(button, "refresh"):
    button.refresh()


def draw_marks(button: BigButton, y: float, experimental: bool, asks: bool):
  x = button.rect.x + button.LABEL_HORIZONTAL_PADDING
  if experimental:
    rl.draw_text_ex(gui_app.font(FontWeight.SEMI_BOLD), "experimental", rl.Vector2(x, y + 20), MARK_SIZE, 0, AMBER)
  if asks:
    under_switch = isinstance(button, BigToggle) and not isinstance(button, BigMultiToggle)
    draw_icon("Warnings", button.rect.x + button.rect.width - 44, y + (button.rect.height - 44 if under_switch or button.value else 44), 16, AMBER, 3.5)
