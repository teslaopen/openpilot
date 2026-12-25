import time

import numpy as np
import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.ui.lib.calm import LINE, RAIL, RAIL_ALPHA, Palette, calm, with_alpha
from openpilot.selfdrive.ui.lib.side_view import (CAR_MAX_AGE_S, OFF, ON, RADAR_MAX_AGE_S, UNKNOWN, car_ahead, following_state, fresh,
                                                  speed_text, steering_state)
from openpilot.selfdrive.ui.lib.status_line import StatusLine
from openpilot.selfdrive.ui.onroad.dev_hud import LEFT_CLEARANCE as DEV_HUD_LEFT
from openpilot.selfdrive.ui.onroad.hud_renderer import HudRenderer, LIVE_COLORS as COLORS, UI_CONFIG
from openpilot.selfdrive.ui.onroad.lane_position import MARGIN_RIGHT, WIDTH
from openpilot.selfdrive.ui.onroad.quick_controls import GAP
from openpilot.selfdrive.ui.onroad.speed_limit import MARGIN_LEFT
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.polygon import Gradient, draw_polygon
from openpilot.system.ui.lib.text_measure import measure_text_cached

AlertSize = log.SelfdriveState.AlertSize

LEFT = 322                             # the "Monitor off" label ends here
RIGHT = MARGIN_RIGHT + WIDTH + 30
SPEED_HEIGHT = 184                     # MAX, LIMIT and what else is on the left move down by this
SPEED_SIZE = 156
QUICK_BOTTOM = 741
AHEAD_HEIGHT = 108
STATE_WIDTH = 126
AHEAD_Y = QUICK_BOTTOM + GAP
RAIL_CLEAR = 120           # see-through this far beside the road. Drawing it takes time
STATE_Y = AHEAD_Y + AHEAD_HEIGHT + GAP
C = Palette(
  RAIL=(rl.Color(20, 26, 32, 255), RAIL),
  EDGE=(rl.Color(255, 255, 255, 30), LINE),
)


def side_view_on() -> bool:
  return ui_state.new_look and ui_state.CP is not None and ui_state.CP.carFingerprint == 'TESLA_MODEL_S_PREAP'


def road_rect(content: rl.Rectangle) -> rl.Rectangle:
  """What is left for the camera picture between the rails."""
  return rl.Rectangle(content.x + LEFT, content.y, content.width - LEFT - RIGHT, content.height)


def below_speed(content: rl.Rectangle) -> rl.Rectangle:
  return rl.Rectangle(content.x, content.y + SPEED_HEIGHT, content.width, content.height - SPEED_HEIGHT)


def dev_hud_rect(content: rl.Rectangle) -> rl.Rectangle:
  road = road_rect(content)
  return rl.Rectangle(road.x + 20 - DEV_HUD_LEFT, road.y, road.width, road.height)


def tune_rect(content: rl.Rectangle) -> rl.Rectangle:
  """Beside the state words. Nowhere while an alert covers that corner, so nobody taps what they can't see."""
  if ui_state.sm['selfdriveState'].alertSize != AlertSize.none:
    return rl.Rectangle(-10000, -10000, 1, 1)
  x = content.x + content.width - MARGIN_RIGHT - WIDTH + 2 * (STATE_WIDTH + GAP)
  return rl.Rectangle(x, content.y + STATE_Y, WIDTH - 2 * (STATE_WIDTH + GAP), AHEAD_HEIGHT)


def on_a_rail(content: rl.Rectangle, pos: MousePos) -> bool:
  """A tap beside a key does nothing. The road opens the menu, as always."""
  road = road_rect(content)
  return not road.x <= pos.x < road.x + road.width


class SideViewHud(HudRenderer):
  """The 3X driving view with the numbers at the sides (NAPNewLook, off by default). Left: speed, MAX, LIMIT, the face
  icon. Right: the quick controls, the car ahead, what is on, TUNE. Alerts are drawn over all of it, as wide as ever."""

  def __init__(self):
    super().__init__()
    self._status = StatusLine()
    self.picture_ends = (0.0, 0.0)  # x of the camera picture's left and right end

  def _render(self, rect: rl.Rectangle) -> None:
    road = road_rect(rect)
    if calm.on:
      self._draw_calm_rails(road)
    for x, width, edge in ((rect.x, LEFT, road.x - 2), (road.x + road.width, RIGHT, road.x + road.width)):
      if not calm.on:
        rl.draw_rectangle_rec(rl.Rectangle(x, rect.y, width, rect.height), C.RAIL)
      rl.draw_rectangle_rec(rl.Rectangle(edge, rect.y, 2, rect.height), C.EDGE)

    now, sm = time.monotonic(), ui_state.sm
    car_known = fresh(now, sm.recv_time['carState'], CAR_MAX_AGE_S)
    cx = rect.x + MARGIN_LEFT + UI_CONFIG.set_speed_width_imperial / 2
    number, unit = self.speed_lines() if self.standing is not None else (speed_text(car_known, self.speed), tr("km/h") if ui_state.is_metric else tr("mph"))
    self._fit(self._font_bold, number, SPEED_SIZE, 2 * (cx - rect.x) - 40, cx, rect.y + 90, COLORS.WHITE)
    self._fit(self._font_medium, unit, 44, 200, cx, rect.y + 184, COLORS.WHITE_TRANSLUCENT)
    if self.is_cruise_available:
      self._draw_set_speed(below_speed(rect))

    if sm['selfdriveState'].alertSize != AlertSize.none:
      return  # an alert lies over the corner below
    right = rect.x + rect.width - MARGIN_RIGHT - WIDTH
    self._draw_car_ahead(rl.Rectangle(right, rect.y + AHEAD_Y, WIDTH, AHEAD_HEIGHT), now, car_known)

    control, control_known = sm['carControl'], fresh(now, sm.recv_time['carControl'], CAR_MAX_AGE_S)
    for i, (label, state) in enumerate((
      ("STEER", steering_state(control_known, control.latActive, control.preapSignalPaused)),
      ("FOLLOW", following_state(control_known and car_known, control.longActive, control.cruiseControl.override, sm['carState'])),
    )):
      self._draw_state(rl.Rectangle(right + i * (STATE_WIDTH + GAP), rect.y + STATE_Y, STATE_WIDTH, AHEAD_HEIGHT), label, state)

  @staticmethod
  def see_through(road: rl.Rectangle, picture: rl.Rectangle) -> rl.Rectangle:
    """Where the camera picture can be seen: between the rails, and while the colors are calm a bit under them."""
    if not calm.on:
      return rl.Rectangle(road.x, picture.y, road.width, picture.height)
    left, right = max(picture.x, road.x - RAIL_CLEAR), min(picture.x + picture.width, road.x + road.width + RAIL_CLEAR)
    return rl.Rectangle(left, picture.y, right - left, picture.height)

  def _draw_calm_rails(self, road: rl.Rectangle) -> None:
    """The picture goes on under them: see-through beside the road, solid before the picture ends."""
    r = self.header_rect or self._rect
    solid = C.RAIL
    clear_alpha = calm.mix(1.0, *RAIL_ALPHA)
    left, right = max(r.x, self.picture_ends[0]) + 1, min(r.x + r.width, self.picture_ends[1]) - 1
    y, h = int(r.y), int(r.height)
    for outer, end, inner in ((r.x, left, road.x), (r.x + r.width, right, road.x + road.width)):
      outer, end, inner = int(outer), int(end), int(inner)
      if (inner - end) * (inner - outer) <= 0:  # no picture under it
        end = inner
      end = max(end, inner - RAIL_CLEAR) if inner > outer else min(end, inner + RAIL_CLEAR)
      rl.draw_rectangle_rec(rl.Rectangle(min(outer, end), y, abs(end - outer), h), solid)
      if end != inner:
        corners = np.array([(end, y), (inner, y), (inner, y + h), (end, y + h)], dtype=np.float32)
        draw_polygon(rl.Rectangle(end, y, inner - end, h), corners, gradient=Gradient((1.0, 0.0), (0.0, 0.0), [solid, with_alpha(solid, clear_alpha)], [0.0, 1.0]))

  def _draw_car_ahead(self, r: rl.Rectangle, now: float, car_known: bool) -> None:
    sm = ui_state.sm
    lead = sm['radarState'].leadOne
    known = car_known and fresh(now, sm.recv_time['radarState'], RADAR_MAX_AGE_S)
    gap, speed = car_ahead(known, lead.present, lead.dRel, lead.vLead, sm['carState'].vEgo, ui_state.is_metric)
    rl.draw_rectangle_rounded(r, 0.3, 10, COLORS.BLACK_TRANSLUCENT)
    for i, line in enumerate((tr("CAR"), tr("AHEAD"))):
      self._fit(self._font_semi_bold, line, 28, 100, r.x + 66, r.y + 38 + 32 * i, COLORS.WHITE_TRANSLUCENT)
    dim = gap in ("none", UNKNOWN)
    self._fit(self._font_bold, tr(gap) if dim else gap, 46 if dim else 62, 170, r.x + 208, r.y + r.height / 2, COLORS.GREY if dim else COLORS.WHITE)
    chosen = self._status.parts()[3] if ui_state.status_line else ""  # "Say what is on": the gap that was chosen too
    middle = r.y + r.height / 2
    if speed:
      self._fit(self._font_semi_bold, speed, 38, 130, r.x + 362, middle - (18 if chosen else 0), COLORS.WHITE_TRANSLUCENT)
    if chosen:
      self._fit(self._font_semi_bold, f"{tr('set')} {chosen}", 30, 130, r.x + 362, middle + (20 if speed else 0), COLORS.WHITE_TRANSLUCENT)

  def _draw_state(self, r: rl.Rectangle, label: str, state: str) -> None:
    rl.draw_rectangle_rounded(r, 0.3, 10, COLORS.BLACK_TRANSLUCENT)
    if state == ON:
      rl.draw_rectangle_rounded_lines_ex(r, 0.3, 10, 4, COLORS.ENGAGED)
    self._fit(self._font_semi_bold, tr(label), 28, r.width - 14, r.x + r.width / 2, r.y + 32, COLORS.WHITE_TRANSLUCENT)
    color = COLORS.ENGAGED if state == ON else COLORS.GREY if state in (OFF, UNKNOWN) else COLORS.WHITE
    self._fit(self._font_bold, tr(state), 42, r.width - 16, r.x + r.width / 2, r.y + 72, color)

  @staticmethod
  def _fit(font: rl.Font, text: str, size: int, room: float, cx: float, cy: float, color: rl.Color) -> None:
    while size > 20 and measure_text_cached(font, text, size).x > room:
      size -= 2
    measured = measure_text_cached(font, text, size)
    rl.draw_text_ex(font, text, rl.Vector2(cx - measured.x / 2, cy - measured.y / 2), size, 0, color)
