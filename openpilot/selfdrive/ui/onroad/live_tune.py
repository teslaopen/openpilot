import time

import raylib_nb as rl
from openpilot.cereal import log
from opendbc.car.tesla.preap.interface import is_stalk_following
from openpilot.selfdrive.ui.lib.calm import KEY, LINE, PLATE, Palette
from openpilot.selfdrive.ui.lib.live_tune import CONTROLS, LiveTune
from openpilot.selfdrive.ui.onroad.alert_renderer import is_banner
from openpilot.selfdrive.ui.onroad.hud_renderer import LIVE_COLORS as COLORS, UI_CONFIG
from openpilot.selfdrive.ui.onroad.speed_limit import GAP, HEIGHT as LIMIT_HEIGHT, MARGIN_LEFT, MARGIN_TOP, WIDTH
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.driving_feel import draw_stepper_arrow
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

AlertSize = log.SelfdriveState.AlertSize
AlertStatus = log.SelfdriveState.AlertStatus

# The button: under the LIMIT box and above where the alerts start
BUTTON_HEIGHT = 108
# The panel: next to MAX and LIMIT, left of the car's speed and above the alerts
PANEL_X = MARGIN_LEFT + WIDTH + 58
PANEL_WIDTH = 580
PANEL_HEIGHT = 564
PAD = 16
ROW = 14
ARROW = 116          # previous and next
FEEL_HEIGHT = 112
STEP_WIDTH, STEP_HEIGHT = 170, 146
CLOSE_AFTER_S = 30.0

C = Palette(
  BACKGROUND=(rl.Color(0, 0, 0, 190), PLATE),
  KEY=(rl.Color(255, 255, 255, 38), KEY),
  PRESSED=(rl.Color(255, 255, 255, 60), KEY),
  KEY_OFF=(rl.Color(255, 255, 255, 14), KEY),
  DIM=(rl.Color(255, 255, 255, 90), LINE),
)


def _available() -> bool:
  return (ui_state.CP is not None and ui_state.CP.carFingerprint == 'TESLA_MODEL_S_PREAP' and is_stalk_following(ui_state.CP) and
          ui_state.sm['selfdriveState'].alertSize != AlertSize.full)


def _contains(rect: rl.Rectangle, pos: MousePos) -> bool:
  return rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), rect)


class LiveTunePanel(Widget):
  """One thing to adjust at a time, and three keys for all of them. The car eases over to every change."""

  def __init__(self):
    super().__init__()
    self.tune = LiveTune(ui_state.params)
    self._index = 0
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

  def toggle(self) -> None:
    self._open = not self._open
    self._touched = time.monotonic()

  def _should_show(self) -> bool:
    if not self._open or not _available():
      return False
    ss = ui_state.sm['selfdriveState']
    # a warning gets the whole screen's attention
    return not (ss.alertStatus == AlertStatus.critical and ss.alertSize != AlertSize.none) and not is_banner(ss.alertType)

  def show_event(self):
    super().show_event()
    self._open = False

  def place(self, content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(content_rect.x + PANEL_X, content_rect.y + MARGIN_TOP, PANEL_WIDTH, PANEL_HEIGHT)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return self.is_visible and _contains(self._hit_rect, mouse_pos)

  def _keys(self) -> dict[str, rl.Rectangle]:
    r = self._rect
    left, right, top = r.x + PAD, r.x + r.width - PAD, r.y + PAD
    steps = top + ARROW + FEEL_HEIGHT + ROW
    all_y = steps + STEP_HEIGHT + ROW
    width, height = (right - left - 2 * ROW) / 3, r.y + r.height - PAD - all_y
    keys = {
      "previous": rl.Rectangle(left, top, ARROW, ARROW),
      "next": rl.Rectangle(right - ARROW, top, ARROW, ARROW),
      "less": rl.Rectangle(left, steps, STEP_WIDTH, STEP_HEIGHT),
      "more": rl.Rectangle(right - STEP_WIDTH, steps, STEP_WIDTH, STEP_HEIGHT),
    }
    for i, name in enumerate(("drives", "before", "standard")):
      keys[name] = rl.Rectangle(left + i * (width + ROW), all_y, width, height)
    return keys

  def _key_at(self, pos: MousePos) -> str | None:
    return next((name for name, rect in self._keys().items() if _contains(rect, pos)), None)

  def _handle_mouse_press(self, mouse_pos: MousePos):
    self._touched = time.monotonic()
    self._pressed = self._key_at(mouse_pos)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    key, pressed = self._key_at(mouse_pos), self._pressed
    self._pressed = None
    if key is None or key != pressed:
      return  # slid off, not a tap
    if key in ("previous", "next"):
      self._index = (self._index + (1 if key == "next" else -1)) % len(CONTROLS)
    elif key in ("less", "more"):
      self.tune.step(CONTROLS[self._index], 1 if key == "more" else -1)
    elif key == "drives":
      self.tune.from_test_drives()
    elif key == "before":
      self.tune.before()
    else:
      self.tune.standard()

  def _text(self, font: rl.Font, text: str, size: int, cx: float, y: float, color: rl.Color):
    width = measure_text_cached(font, text, size).x
    rl.draw_text_ex(font, text, rl.Vector2(cx - width / 2, y), size, 0, color)

  def _key(self, name: str, rect: rl.Rectangle, lines: tuple[str, ...], size: int, enabled: bool, chosen: bool = False):
    rl.draw_rectangle_rounded(rect, 0.25, 10, C.KEY if enabled or chosen else C.KEY_OFF)
    if self.is_pressed and self._pressed == name:
      rl.draw_rectangle_rounded(rect, 0.25, 10, C.PRESSED)
    if chosen:
      rl.draw_rectangle_rounded_lines_ex(rect, 0.25, 10, 5, COLORS.ENGAGED)
    y = rect.y + (rect.height - len(lines) * size * 1.1) / 2
    for i, line in enumerate(lines):
      self._text(self._bold, tr(line), size, rect.x + rect.width / 2, y + i * size * 1.1, COLORS.WHITE if enabled or chosen else C.DIM)

  def _render(self, rect: rl.Rectangle):
    if time.monotonic() - self._touched > CLOSE_AFTER_S and not self.is_pressed:
      self._open = False
    control, tune, keys = CONTROLS[self._index], self.tune.tune, self._keys()
    cx = rect.x + rect.width / 2
    rl.draw_rectangle_rounded(rect, 0.08, 10, C.BACKGROUND)

    # which one
    for name, way in (("previous", -1), ("next", 1)):
      self._key(name, keys[name], (), 0, True)
      k = keys[name]
      draw_stepper_arrow(k.x + k.width / 2, k.y + k.height / 2, way, COLORS.WHITE)
    top = keys["next"].y
    for i, line in enumerate(control.title):
      self._text(self._bold, tr(line), 42, cx, top + 4 + 44 * i, COLORS.WHITE)
    for i in range(len(CONTROLS)):
      rl.draw_circle(int(cx + (i - (len(CONTROLS) - 1) / 2) * 26), int(top + 108), 6, COLORS.WHITE if i == self._index else C.DIM)
    for i, line in enumerate(control.feel):
      self._text(self._medium, tr(line), 30, cx, top + ARROW + 12 + 33 * i, COLORS.WHITE_TRANSLUCENT)

    # how much of it
    level, last = control.level(tune), len(control.levels) - 1
    self._key("less", keys["less"], (control.less,), 36, level > 0)
    self._key("more", keys["more"], (control.more,), 36, level < last)
    y = keys["less"].y
    self._text(self._semi_bold, control.level_text(tune), 34, cx, y + 26, COLORS.ENGAGED if level == control.standard else COLORS.WHITE)
    for i in range(last + 1):
      x = cx + (i - last / 2) * 24
      if i == control.standard:
        rl.draw_rectangle_rec(rl.Rectangle(x - 2, y + 80, 4, 44), C.DIM)
      rl.draw_circle(int(x), int(y + 102), 10 if i == level else 5, COLORS.ENGAGED if i == level else C.DIM)

    # all of them
    self._key("drives", keys["drives"], ("From test", "drives"), 32, True, self.tune.is_from_test_drives)
    forth = self.tune.can_go_forth
    self._key("before", keys["before"], ("Back to my", "changes") if forth else ("As before", "this drive"), 30, forth or self.tune.can_go_back)
    self._key("standard", keys["standard"], ("Standard",), 32, True, self.tune.is_standard)


class LiveTuneButton(Widget):
  """TUNE, under the LIMIT box. Opens and closes the panel, and says when the values are not the standard ones."""

  def __init__(self, panel: LiveTunePanel):
    super().__init__()
    self._panel = panel
    self._bold = gui_app.font(FontWeight.BOLD)
    self._semi_bold = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(_available)

  def place(self, content_rect: rl.Rectangle) -> rl.Rectangle:
    y = content_rect.y + MARGIN_TOP + UI_CONFIG.set_speed_height + GAP + LIMIT_HEIGHT + GAP
    return rl.Rectangle(content_rect.x + MARGIN_LEFT, y, WIDTH, BUTTON_HEIGHT)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect  # nothing on top, there the LIMIT box takes the near misses
    return rl.Rectangle(r.x - 24, r.y, r.width + 48, r.height + 24)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return self.is_visible and _contains(self._hit_rect, mouse_pos)

  def _handle_mouse_release(self, _):
    self._panel.toggle()

  def _render(self, rect: rl.Rectangle):
    is_open, standard = self._panel.is_open, self._panel.tune.is_standard
    rl.draw_rectangle_rounded(rect, 0.35, 10, COLORS.BLACK_TRANSLUCENT)
    if self.is_pressed:
      rl.draw_rectangle_rounded(rect, 0.35, 10, C.PRESSED)
    rl.draw_rectangle_rounded_lines_ex(rect, 0.35, 10, 6, COLORS.WHITE if is_open else COLORS.BORDER_TRANSLUCENT)
    for font, text, size, y, color in ((self._bold, "CLOSE" if is_open else "TUNE", 40, 18, COLORS.WHITE),
                                       (self._semi_bold, "standard" if standard else "changed", 30, 62, COLORS.GREY if standard else COLORS.ENGAGED)):
      width = measure_text_cached(font, tr(text), size).x
      rl.draw_text_ex(font, tr(text), rl.Vector2(rect.x + (rect.width - width) / 2, rect.y + y), size, 0, color)
