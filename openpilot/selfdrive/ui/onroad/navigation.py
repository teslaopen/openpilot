from collections.abc import Callable

import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.navigation.lane_words import title, which_lane
from openpilot.selfdrive.ui.lib.navigation import draw_lanes, draw_maneuver_arrow, format_distance, format_remaining, lane_call, lane_note, off_route, routing
from openpilot.selfdrive.ui.onroad.lane_position import HEIGHT as LANE_POSITION_HEIGHT, MARGIN_RIGHT, MARGIN_TOP, WIDTH
from openpilot.selfdrive.ui.lib.calm import ACCENT, KEY, LINE, PLATE, SOFT, TEXT, Palette, calm
from openpilot.selfdrive.ui.lib.phone_key import ASK, CODE, CONNECTED, NO_WIFI, PhoneCode, draw_code_sign, hidden_by_alert
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, MousePos, TextAlignment, TextAlignmentVertical, gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import UnifiedLabel, gui_label

AlertSize = log.SelfdriveState.AlertSize

# Under the lane position control, as wide as it is, and above where the alerts start
GAP = 40
HEIGHT = 350
HEIGHT_WAITING = 130
PADDING = 28
NEAR = 14  # a near miss still counts

# Without a destination: a key of its own at the top of the road picture, beside the lane position control
KEY_WIDTH, KEY_HEIGHT = 230, 120
KEY_GAP = 30

# The code to scan, over the right part of the driving screen and above where the alerts start
CARD_WIDTH, CARD_HEIGHT, CARD_PAD = 600, 696, 36

C = Palette(
  BACKGROUND=(rl.Color(0, 0, 0, 166), PLATE),
  WHITE=(rl.Color(255, 255, 255, 230), TEXT),
  ACCENT=(rl.Color(155, 230, 185, 255), ACCENT),
  GREY=(rl.Color(190, 190, 190, 255), SOFT),
  KEY=(rl.Color(255, 255, 255, 30), KEY),
  PRESSED=(rl.Color(255, 255, 255, 60), KEY),
  LINE=(rl.Color(255, 255, 255, 75), LINE),
)
CARD = rl.Color(14, 18, 22, 255)


def _key(rect: rl.Rectangle, pressed: bool) -> None:
  """What makes a box look like something to press, as MARK does."""
  roundness = 0.35 * LANE_POSITION_HEIGHT / min(rect.width, rect.height)
  if pressed:
    rl.draw_rectangle_rounded(rect, roundness, 10, C.PRESSED)
  rl.draw_rectangle_rounded_lines_ex(rect, roundness, 10, 4, C.LINE)


class NavigationPanel(Widget):
  """The next turn, its road, and the time and distance left. While there is no route it is a key that opens PhoneCard."""

  def __init__(self, tapped: Callable[[], None] = lambda: None):
    super().__init__()
    self._tapped = tapped
    self._road_label = UnifiedLabel('', 48, FontWeight.SEMI_BOLD, C.WHITE, alignment_vertical=TextAlignmentVertical.MIDDLE)
    self.set_visible(self._should_show)

  @staticmethod
  def _should_show() -> bool:
    # a full screen alert covers the corner
    return ui_state.navigation_enabled and ui_state.nav_destination_set and ui_state.sm['selfdriveState'].alertSize != AlertSize.full

  def place(self, content_rect: rl.Rectangle, below_lane_position: bool) -> rl.Rectangle:
    y = content_rect.y + MARGIN_TOP + (LANE_POSITION_HEIGHT + GAP if below_lane_position else 0)
    height = HEIGHT if routing() else HEIGHT_WAITING
    return rl.Rectangle(content_rect.x + content_rect.width - MARGIN_RIGHT - WIDTH, y, WIDTH, height)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect
    return rl.Rectangle(r.x - NEAR, r.y - NEAR, r.width + 2 * NEAR, r.height + 2 * NEAR)

  def owns_touch(self, pos: MousePos) -> bool:
    return self.is_visible and not routing() and rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), self._hit_rect)

  def _handle_mouse_release(self, _):
    if not routing():
      self._tapped()

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rounded(rect, 0.35 * LANE_POSITION_HEIGHT / min(rect.width, rect.height), 10, C.BACKGROUND)  # the lane position control's corners
    x, width = rect.x + PADDING, rect.width - 2 * PADDING
    if not routing():
      _key(rect, self.is_pressed)
      gui_label(rl.Rectangle(x, rect.y + 20, width, 50), tr('Finding new route') if off_route() else tr('Waiting for route'), 44, C.WHITE, FontWeight.SEMI_BOLD)
      note = tr('No GPS fix yet') if latest_gps_source(ui_state.sm) is None else tr('Tap for the code')
      gui_label(rl.Rectangle(x, rect.y + 74, width - 60, 40), note, 32, C.GREY, FontWeight.MEDIUM)
      draw_code_sign(rect.x + rect.width - PADDING - 44, rect.y + 72, 4, C.WHITE)
      return

    instruction = ui_state.sm['navInstruction']
    draw_maneuver_arrow(x + 42, rect.y + 66, instruction.maneuverModifier, 2.6, C.ACCENT)
    gui_label(rl.Rectangle(x + 104, rect.y + 22, width - 104, 88), format_distance(max(0, instruction.maneuverDistance)), 80, C.WHITE, FontWeight.BOLD)
    call = lane_call()
    if call is not None:
      self._render_lanes(call, instruction, x, rect.y, width)
    else:
      self._road_label.set_text(instruction.maneuverPrimaryText)
      self._road_label.set_text_color(C.WHITE)
      self._road_label.render(rl.Rectangle(x, rect.y + 122, width, 116))
    note = lane_note(call) if call is not None else ''
    gui_label(rl.Rectangle(x, rect.y + 248, width, 48), note or format_remaining(instruction), 44, C.WHITE, FontWeight.BOLD)
    gui_label(rl.Rectangle(x, rect.y + 300, width, 30), 'Data: OpenStreetMap', 26, C.GREY, FontWeight.MEDIUM)


  @staticmethod
  def _render_lanes(call, instruction, x: float, y: float, width: float):
    """In place of the road's name: the lane to be in. The box keeps its size, so the keys under it don't move in a drive."""
    passed = call.kind == 'passed'
    gui_label(rl.Rectangle(x, y + 116, width, 52), title(call) if passed else instruction.maneuverPrimaryText or title(call), 42, C.WHITE, FontWeight.SEMI_BOLD)
    row = rl.Rectangle(x, y + 172, width, 70)
    if len(instruction.lanes):
      draw_lanes(row, instruction.lanes, C.ACCENT, C.GREY, C.LINE)
    else:
      gui_label(row, which_lane(call, instruction.lanes).split(', ')[0], 48, C.ACCENT, FontWeight.BOLD)


class PhoneKey(Widget):
  """The way to the code while Navigation is on and there is no destination yet, so nothing else says anything about it."""

  def __init__(self, tapped: Callable[[], None]):
    super().__init__()
    self._tapped = tapped
    self.set_visible(lambda: ui_state.navigation_enabled and not ui_state.nav_destination_set and
                     ui_state.sm['selfdriveState'].alertSize != AlertSize.full)

  @staticmethod
  def place(content_rect: rl.Rectangle, road: rl.Rectangle) -> rl.Rectangle:
    right = min(content_rect.x + content_rect.width - MARGIN_RIGHT - WIDTH, road.x + road.width) - KEY_GAP
    return rl.Rectangle(right - KEY_WIDTH, content_rect.y + MARGIN_TOP, KEY_WIDTH, KEY_HEIGHT)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect
    return rl.Rectangle(r.x - 2 * NEAR, r.y - 2 * NEAR, r.width + 2 * NEAR, r.height + 4 * NEAR)  # at the right the lane position control starts

  def owns_touch(self, pos: MousePos) -> bool:
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), self._hit_rect)

  def _handle_mouse_release(self, _):
    self._tapped()

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rounded(rect, 0.35, 10, C.BACKGROUND)
    _key(rect, self.is_pressed)
    draw_code_sign(rect.x + 24, rect.y + 38, 4, C.WHITE)
    for i, line in enumerate((tr('Send'), tr('a place'))):
      gui_label(rl.Rectangle(rect.x + 84, rect.y + 18 + 42 * i, rect.width - 96, 42), line, 36, C.WHITE, FontWeight.SEMI_BOLD)


class PhoneCard(Widget):
  """The code that connects a phone, to scan or to type, over a part of the driving screen. A tap on it closes it."""

  def __init__(self):
    super().__init__()
    self.code = PhoneCode()
    self._bold, self._medium = gui_app.font(FontWeight.BOLD), gui_app.font(FontWeight.MEDIUM)
    self.set_visible(lambda: self.code.is_open and not hidden_by_alert())

  def _update_state(self):
    self.code.update()

  def show_event(self):
    super().show_event()
    self.code.close()

  def hide_event(self):
    super().hide_event()
    self.code.close()

  @staticmethod
  def place(content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(content_rect.x + content_rect.width - MARGIN_RIGHT - CARD_WIDTH, content_rect.y + MARGIN_TOP, CARD_WIDTH, CARD_HEIGHT)

  def owns_touch(self, pos: MousePos) -> bool:
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), self._hit_rect)

  @staticmethod
  def _turn_on_rect(rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(rect.x + CARD_PAD, rect.y + rect.height - CARD_PAD - 130, rect.width - 2 * CARD_PAD, 130)

  def _handle_mouse_release(self, pos: MousePos):
    if self.code.stage == ASK and rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), self._turn_on_rect(self._rect)):
      self.code.turn_on()
    else:
      self.code.close()

  def _words(self, text: str, y: float, size: int = 42) -> None:
    lines = wrap_text(self._medium, text, size, int(self._rect.width - 2 * CARD_PAD))
    rl.draw_text_ex(self._medium, '\n'.join(lines), rl.Vector2(self._rect.x + CARD_PAD, y), size, 0, C.WHITE)

  def _render(self, rect: rl.Rectangle):
    stage = self.code.stage
    rl.draw_rectangle_rounded(rect, 0.08, 10, CARD)
    rl.draw_rectangle_rounded_lines_ex(rect, 0.08, 10, 4, C.LINE)
    x, width = rect.x + CARD_PAD, rect.width - 2 * CARD_PAD
    title = {CODE: tr('Scan to send places'), CONNECTED: tr('Phone connected')}.get(stage, tr('Connect a phone'))
    rl.draw_text_ex(self._bold, title, rl.Vector2(x, rect.y + 28), 46, 0, C.WHITE)
    cx, cy = rect.x + rect.width - CARD_PAD - 18, rect.y + 52
    for way in (-1, 1):  # closes it, like a tap anywhere else on the card
      rl.draw_line_ex(rl.Vector2(cx - 17, cy - 17 * way), rl.Vector2(cx + 17, cy + 17 * way), 6, C.GREY)

    if stage == CODE and self.code.texture is not None:
      dots = self.code.texture.width // 10
      size = dots * (int(width) // dots)
      rl.draw_texture_pro(self.code.texture, rl.Rectangle(0, 0, self.code.texture.width, self.code.texture.height),
                          rl.Rectangle(int(rect.x + (rect.width - size) / 2), int(rect.y + 86), size, size), rl.Vector2(0, 0), 0, calm.tone(rl.WHITE, TEXT))
      digits, y = self.code.digits, rect.y + rect.height - 86
      rl.draw_text_ex(self._medium, tr('or type this'), rl.Vector2(x, y + 22), 36, 0, C.GREY)
      wide = measure_text_cached(self._bold, digits, 72).x
      rl.draw_text_ex(self._bold, digits, rl.Vector2(rect.x + rect.width - CARD_PAD - wide, y), 72, 0, C.WHITE)
    elif stage == CONNECTED:
      self._words(tr('It can send places now.'), rect.y + 110)
    elif stage == ASK:
      self._words(tr('Sending places from a phone is off. Turned on, phones on the same Wi-Fi or hotspot can connect with a code, ' +
                     'and set or end the destination.'), rect.y + 110)
      key = self._turn_on_rect(rect)
      rl.draw_rectangle_rounded(key, 0.3, 10, C.KEY)
      if self.is_pressed:
        rl.draw_rectangle_rounded(key, 0.3, 10, C.PRESSED)
      rl.draw_rectangle_rounded_lines_ex(key, 0.3, 10, 4, C.LINE)
      gui_label(key, tr('TURN ON'), 48, C.WHITE, FontWeight.BOLD, alignment=TextAlignment.CENTER)
    elif stage == NO_WIFI:
      self._words(tr("First connect this comma to your phone's hotspot, or to the Wi-Fi your phone is on. The code comes up here by itself."), rect.y + 110)
