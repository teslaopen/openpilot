import time
import raylib_nb as rl
from dataclasses import dataclass
from openpilot.common.constants import CV
from openpilot.selfdrive.ui.lib.calm import ACCENT, HEADER, LINE, PLATE, SOFT, TEXT, Palette, calm
from openpilot.selfdrive.ui.lib.car_set_speed import car_set_speed, car_set_text, stalk_push_note
from openpilot.selfdrive.ui.lib.side_view import CAR_MAX_AGE_S, fresh, speed_text
from openpilot.selfdrive.ui.lib.standstill import StandstillTimer
from openpilot.selfdrive.ui.ui_state import ui_state, UIStatus
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

# Constants
SET_SPEED_NA = 255
KM_TO_MILE = 0.621371
CRUISE_DISABLED_CHAR = '–'


@dataclass(frozen=True)
class UIConfig:
  header_height: int = 300
  set_speed_width_metric: int = 200
  set_speed_width_imperial: int = 172
  set_speed_height: int = 204


@dataclass(frozen=True)
class FontSizes:
  current_speed: int = 176
  speed_unit: int = 66
  max_speed: int = 40
  set_speed: int = 90


@dataclass(frozen=True)
class Colors:
  WHITE = rl.WHITE
  DISENGAGED = rl.Color(145, 155, 149, 255)
  OVERRIDE = rl.Color(145, 155, 149, 255)  # Added
  ENGAGED = rl.Color(128, 216, 166, 255)
  GREY = rl.Color(166, 166, 166, 255)
  DARK_GREY = rl.Color(114, 114, 114, 255)
  BLACK_TRANSLUCENT = rl.Color(0, 0, 0, 166)
  WHITE_TRANSLUCENT = rl.Color(255, 255, 255, 200)
  BORDER_TRANSLUCENT = rl.Color(255, 255, 255, 75)
  HEADER_GRADIENT_START = rl.Color(0, 0, 0, 114)
  HEADER_GRADIENT_END = rl.BLANK


UI_CONFIG = UIConfig()
FONT_SIZES = FontSizes()
COLORS = Colors()

# The same colors, toned for the driving screen
LIVE_COLORS = Palette(
  WHITE=(COLORS.WHITE, TEXT), WHITE_TRANSLUCENT=(COLORS.WHITE_TRANSLUCENT, SOFT), GREY=(COLORS.GREY, SOFT), DARK_GREY=(COLORS.DARK_GREY, SOFT),
  ENGAGED=(COLORS.ENGAGED, ACCENT), DISENGAGED=(COLORS.DISENGAGED, SOFT), OVERRIDE=(COLORS.OVERRIDE, SOFT),
  BLACK_TRANSLUCENT=(COLORS.BLACK_TRANSLUCENT, PLATE), BORDER_TRANSLUCENT=(COLORS.BORDER_TRANSLUCENT, LINE),
  HEADER_GRADIENT_START=(COLORS.HEADER_GRADIENT_START, HEADER), HEADER_GRADIENT_END=(COLORS.HEADER_GRADIENT_END, HEADER),
)


class HudRenderer(Widget):
  def __init__(self):
    super().__init__()
    """Initialize the HUD renderer."""
    self.is_cruise_set: bool = False
    self.is_cruise_available: bool = True
    self.set_speed: float = SET_SPEED_NA
    self.car_set_speed: int | None = None
    self.push_note: str | None = None
    self.speed: float = 0.0
    self.speed_known: bool = True  # the car's messages are fresh
    self.standing: str | None = None  # how long, when that is chosen
    self._standstill = StandstillTimer()
    self.v_ego_cluster_seen: bool = False

    self.header_rect: rl.Rectangle | None = None  # where the picture is larger than the area for the numbers

    self._font_semi_bold: rl.Font = gui_app.font(FontWeight.SEMI_BOLD)
    self._font_bold: rl.Font = gui_app.font(FontWeight.BOLD)
    self._font_medium: rl.Font = gui_app.font(FontWeight.MEDIUM)

  def _update_state(self) -> None:
    """Update HUD state based on car state and controls state."""
    sm = ui_state.sm
    if not ui_state.received_since_started("carState"):
      self.is_cruise_set = False
      self.set_speed = SET_SPEED_NA
      self.speed, self.speed_known, self.standing = 0.0, True, None  # not heard yet: 0, as always
      return

    car_state = sm['carState']

    self.set_speed = car_state.vCruiseCluster
    now = time.monotonic()
    self.speed_known = fresh(now, sm.recv_time['carState'], CAR_MAX_AGE_S)
    self.is_cruise_set = self.speed_known and 0 < self.set_speed < SET_SPEED_NA  # an old number is not what is set now
    self.is_cruise_available = self.set_speed != -1

    if self.is_cruise_set and not ui_state.is_metric:
      self.set_speed *= KM_TO_MILE

    self.car_set_speed = car_set_speed(ui_state.CP, car_state, ui_state.is_metric) if self.speed_known else None
    self.push_note = stalk_push_note(ui_state.CP, car_state, ui_state.is_metric)

    v_ego_cluster = car_state.vEgoCluster
    self.v_ego_cluster_seen = self.v_ego_cluster_seen or v_ego_cluster != 0.0
    v_ego = v_ego_cluster if self.v_ego_cluster_seen else car_state.vEgo
    speed_conversion = CV.MS_TO_KPH if ui_state.is_metric else CV.MS_TO_MPH
    self.speed = max(0.0, v_ego * speed_conversion)
    self._standstill.update(now, self.speed_known, car_state.vEgo, car_state.standstill)
    self.standing = self._standstill.text(now) if ui_state.standstill_timer else None

  def speed_lines(self) -> tuple[str, str]:
    """The big number and the word under it."""
    if self.standing is not None:
      return self.standing, tr("standing")
    return speed_text(self.speed_known, self.speed), tr("km/h") if ui_state.is_metric else tr("mph")

  def _render(self, rect: rl.Rectangle) -> None:
    """Render HUD elements to the screen."""
    # Draw the header background
    header = self.header_rect or rect
    rl.draw_rectangle_gradient_v(
      int(header.x),
      int(header.y),
      int(header.width),
      UI_CONFIG.header_height,
      LIVE_COLORS.HEADER_GRADIENT_START,
      LIVE_COLORS.HEADER_GRADIENT_END,
    )

    if self.is_cruise_available:
      self._draw_set_speed(rect)

    self._draw_current_speed(rect)

  def _draw_set_speed(self, rect: rl.Rectangle) -> None:
    """Draw the MAX speed indicator box."""
    set_speed_width = UI_CONFIG.set_speed_width_metric if ui_state.is_metric else UI_CONFIG.set_speed_width_imperial
    x = rect.x + 60 + (UI_CONFIG.set_speed_width_imperial - set_speed_width) // 2
    y = rect.y + 45

    set_speed_rect = rl.Rectangle(x, y, set_speed_width, UI_CONFIG.set_speed_height)
    rl.draw_rectangle_rounded(set_speed_rect, 0.35, 10, LIVE_COLORS.BLACK_TRANSLUCENT)
    rl.draw_rectangle_rounded_lines_ex(set_speed_rect, 0.35, 10, 6, LIVE_COLORS.BORDER_TRANSLUCENT)

    max_color = LIVE_COLORS.GREY
    set_speed_color = LIVE_COLORS.DARK_GREY
    if self.is_cruise_set:
      set_speed_color = LIVE_COLORS.WHITE
      if ui_state.status == UIStatus.ENGAGED:
        max_color = LIVE_COLORS.ENGAGED
      elif ui_state.status == UIStatus.DISENGAGED:
        max_color = LIVE_COLORS.DISENGAGED
      elif ui_state.status == UIStatus.OVERRIDE:
        max_color = LIVE_COLORS.OVERRIDE

    lift = 0 if self.car_set_speed is None and self.push_note is None else 16  # room for the car's set speed below
    max_text = tr("MAX")
    max_text_width = measure_text_cached(self._font_semi_bold, max_text, FONT_SIZES.max_speed).x
    rl.draw_text_ex(
      self._font_semi_bold,
      max_text,
      rl.Vector2(x + (set_speed_width - max_text_width) / 2, y + 27 - lift),
      FONT_SIZES.max_speed,
      0,
      max_color,
    )

    set_speed_text = CRUISE_DISABLED_CHAR if not self.is_cruise_set else str(round(self.set_speed))
    speed_text_width = measure_text_cached(self._font_bold, set_speed_text, FONT_SIZES.set_speed).x
    rl.draw_text_ex(
      self._font_bold,
      set_speed_text,
      rl.Vector2(x + (set_speed_width - speed_text_width) / 2, y + 77 - lift * 1.5),
      FONT_SIZES.set_speed,
      0,
      set_speed_color,
    )

    if self.car_set_speed is not None or self.push_note is not None:
      car_text = self.push_note or car_set_text(ui_state.sm, self.car_set_speed, tr)
      size = FONT_SIZES.max_speed * 0.8
      while measure_text_cached(self._font_semi_bold, car_text, size).x > set_speed_width - 14:
        size -= 1
      car_text_width = measure_text_cached(self._font_semi_bold, car_text, size).x
      rl.draw_text_ex(self._font_semi_bold, car_text, rl.Vector2(x + (set_speed_width - car_text_width) / 2, y + 153),
                      size, 0, LIVE_COLORS.GREY)

  def _draw_current_speed(self, rect: rl.Rectangle) -> None:
    """Draw the current vehicle speed and unit."""
    number, unit_text = self.speed_lines()
    speed_text_size = measure_text_cached(self._font_bold, number, FONT_SIZES.current_speed)
    speed_pos = rl.Vector2(rect.x + rect.width / 2 - speed_text_size.x / 2, 180 - speed_text_size.y / 2)
    if calm.on:  # less white and less header behind it: a soft shadow keeps it readable over a bright sky
      self._shadow(self._font_bold, number, speed_pos, FONT_SIZES.current_speed, ((-5, 1), (5, 1), (0, 7)))
    rl.draw_text_ex(self._font_bold, number, speed_pos, FONT_SIZES.current_speed, 0, LIVE_COLORS.WHITE)

    unit_text_size = measure_text_cached(self._font_medium, unit_text, FONT_SIZES.speed_unit)
    unit_pos = rl.Vector2(rect.x + rect.width / 2 - unit_text_size.x / 2, 290 - unit_text_size.y / 2)
    if calm.on:
      self._shadow(self._font_medium, unit_text, unit_pos, FONT_SIZES.speed_unit, ((0, 3),))
    rl.draw_text_ex(self._font_medium, unit_text, unit_pos, FONT_SIZES.speed_unit, 0, LIVE_COLORS.WHITE_TRANSLUCENT)

  @staticmethod
  def _shadow(font: rl.Font, text: str, pos: rl.Vector2, size: int, offsets: tuple[tuple[int, int], ...]):
    color = rl.Color(0, 0, 0, round(66 * calm.amount))
    for dx, dy in offsets:
      rl.draw_text_ex(font, text, rl.Vector2(pos.x + dx, pos.y + dy), size, 0, color)
