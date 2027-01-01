import raylib_nb as rl
from openpilot.cereal import log
from openpilot.common.options import is_maverick
from openpilot.selfdrive.controls.lib.driving_prefs import (
  LANE_OFFSET_MAX_CM, LANE_OFFSET_STEP_CM, PARAM_LANE_OFFSET_CM, clamp_lane_offset_cm,
)
from openpilot.selfdrive.controls.lib.lateral_offset import PROB_FADE_LO, SPEED_FADE_LO
from openpilot.selfdrive.ui.layouts.settings.driving_feel import lane_offset_label
from openpilot.selfdrive.ui.lib.calm import ACCENT, KEY, LINE, PLATE, SOFT, TEXT, Palette
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.driving_feel import draw_stepper_arrow
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

AlertSize = log.SelfdriveState.AlertSize
LaneChangeState = log.LaneChangeState

# Top right corner, level with the MAX box in the top left one
MARGIN_RIGHT = 60
MARGIN_TOP = 45
ARROW_SIZE = 120
BAR_AREA_WIDTH = 200
BAR_WIDTH = 160
BAR_HEIGHT = 10
MARKER_WIDTH = 22
MARKER_HEIGHT = 44
WIDTH = 2 * ARROW_SIZE + BAR_AREA_WIDTH
HEIGHT = ARROW_SIZE
TOUCH_PADDING = 30  # near misses must not reach the road view, which opens the sidebar
LABEL_FONT_SIZE = 32

C = Palette(
  BACKGROUND=(rl.Color(0, 0, 0, 166), PLATE),
  PRESSED=(rl.Color(255, 255, 255, 60), KEY),
  WHITE=(rl.Color(255, 255, 255, 230), TEXT),
  DIM=(rl.Color(255, 255, 255, 80), LINE),
  GREY=(rl.Color(166, 166, 166, 255), SOFT),
  GREEN=(rl.Color(128, 216, 166, 255), ACCENT),
)


class LanePositionControl(Widget):
  """Arrows and a small bar that shift where the car sits in its lane.

  It edits the same saved setting as "Lane position" in the settings.
  controlsd reads that about once a second and does all the limiting, so nothing
  here steers. An arrow moves it one step, and a tap on the bar centres it.
  """

  def __init__(self):
    super().__init__()
    self._offset_cm = 0
    self._pressed_zone: int | None = None
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(self._should_show)

  @staticmethod
  def _should_show() -> bool:
    # controlsd only applies the offset on this car, and a full screen alert covers the corner
    return is_maverick(ui_state.CP) and ui_state.sm['selfdriveState'].alertSize != AlertSize.full

  def show_event(self):
    super().show_event()
    # it may have been changed in the settings meanwhile
    self._offset_cm = clamp_lane_offset_cm(ui_state.params.get(PARAM_LANE_OFFSET_CM, return_default=True))

  def place(self, content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(content_rect.x + content_rect.width - MARGIN_RIGHT - WIDTH, content_rect.y + MARGIN_TOP, WIDTH, HEIGHT)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect
    return rl.Rectangle(r.x - TOUCH_PADDING, r.y - TOUCH_PADDING, r.width + 2 * TOUCH_PADDING, r.height + 2 * TOUCH_PADDING)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(mouse_pos.x, mouse_pos.y), self._hit_rect)

  def _zone(self, x: float) -> int:
    """-1 for the left arrow, 0 for the bar, 1 for the right arrow."""
    if x < self._rect.x + ARROW_SIZE:
      return -1
    return 1 if x >= self._rect.x + self._rect.width - ARROW_SIZE else 0

  def _handle_mouse_press(self, mouse_pos: MousePos):
    self._pressed_zone = self._zone(mouse_pos.x)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    zone = self._zone(mouse_pos.x)
    if zone != self._pressed_zone:
      return  # slid off, not a tap
    new = clamp_lane_offset_cm(self._offset_cm + zone * LANE_OFFSET_STEP_CM) if zone else 0
    if new != self._offset_cm:
      self._offset_cm = new
      ui_state.params.put(PARAM_LANE_OFFSET_CM, new)

  def _is_applying(self) -> bool:
    """Whether the car can be moving over right now, by the main rules lateral_offset.py goes by."""
    sm = ui_state.sm
    CS, model = sm['carState'], sm['modelV2']
    probs = model.laneLineProbs
    return (self._offset_cm != 0 and sm['carControl'].latActive and not sm['controlsState'].laneOffsetUnavailable and
            CS.vEgo > SPEED_FADE_LO and not (CS.steeringPressed or CS.leftBlinker or CS.rightBlinker) and
            model.meta.laneChangeState == LaneChangeState.off and
            len(probs) > 2 and min(probs[1], probs[2]) > PROB_FADE_LO)

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rounded(rect, 0.35, 10, C.BACKGROUND)

    for zone, x in ((-1, rect.x), (1, rect.x + rect.width - ARROW_SIZE)):
      if self.is_pressed and self._pressed_zone == zone:
        rl.draw_rectangle_rounded(rl.Rectangle(x, rect.y, ARROW_SIZE, ARROW_SIZE), 0.35, 10, C.PRESSED)
      at_limit = zone * self._offset_cm >= LANE_OFFSET_MAX_CM
      draw_stepper_arrow(x + ARROW_SIZE / 2, rect.y + rect.height / 2, zone, C.DIM if at_limit else C.WHITE)

    cx = rect.x + rect.width / 2
    bar_y = rect.y + 44
    rl.draw_rectangle_rounded(rl.Rectangle(cx - BAR_WIDTH / 2, bar_y - BAR_HEIGHT / 2, BAR_WIDTH, BAR_HEIGHT), 1.0, 10, C.DIM)
    rl.draw_rectangle_rec(rl.Rectangle(cx - 2, bar_y - 14, 4, 28), C.DIM)

    color = C.GREEN if self._is_applying() else C.GREY
    marker_x = cx + self._offset_cm / LANE_OFFSET_MAX_CM * (BAR_WIDTH - MARKER_WIDTH) / 2
    rl.draw_rectangle_rounded(rl.Rectangle(marker_x - MARKER_WIDTH / 2, bar_y - MARKER_HEIGHT / 2, MARKER_WIDTH, MARKER_HEIGHT), 0.5, 10, color)

    label = lane_offset_label(self._offset_cm)
    size = measure_text_cached(self._font, label, LABEL_FONT_SIZE)
    rl.draw_text_ex(self._font, label, rl.Vector2(cx - size.x / 2, rect.y + rect.height - size.y - 8), LABEL_FONT_SIZE, 0, C.WHITE)
