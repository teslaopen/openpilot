import raylib_nb as rl

from openpilot.common.params import Params
from openpilot.selfdrive.controls.lib.driving_prefs import (
  PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM,
  clamp_follow_distance, clamp_lane_offset_cm, follow_seconds,
)
from openpilot.selfdrive.ui.layouts.settings.initial_cruise_speed import RepeatButton
from openpilot.system.ui.lib.application import FontWeight, TextAlignment
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.widgets.label import gui_label
from openpilot.system.ui.widgets.list_view import ItemAction, BUTTON_HEIGHT

STEP_BUTTON_WIDTH = 140
VALUE_FONT_SIZE = 46
CONTROL_WIDTH = 580


class StepperAction(ItemAction):
  """Left/right (or -/+) stepper over a fixed list of param values.

  Modeled on InitialCruiseSpeedControl: RepeatButtons, value label in the
  middle, non-blocking param writes, refresh() re-reads and clamps the
  saved value. Optionally draws a small lane-position visualisation above
  the label (lane lines + car shifted by the preference)."""

  def __init__(self, param: str, values: list[int], clamp_fn, format_fn,
               decrease_text: str, increase_text: str, lane_viz: bool = False):
    super().__init__(width=CONTROL_WIDTH)
    self._params = Params()
    self._param = param
    self._values = values
    self._clamp_fn = clamp_fn
    self._format_fn = format_fn
    self._lane_viz = lane_viz
    self._index = 0
    self.refresh()

    self._decrease = self._child(RepeatButton(decrease_text, lambda: self._adjust(-1), VALUE_FONT_SIZE))
    self._increase = self._child(RepeatButton(increase_text, lambda: self._adjust(1), VALUE_FONT_SIZE))
    self._decrease.set_enabled(lambda: self.enabled and self._index > 0)
    self._increase.set_enabled(lambda: self.enabled and self._index < len(self._values) - 1)
    self._decrease.set_touch_valid_callback(self._touch_valid)
    self._increase.set_touch_valid_callback(self._touch_valid)

  @property
  def value(self) -> int:
    return self._values[self._index]

  def value_label(self, value: int) -> str:
    return self._format_fn(self._clamp_fn(value))

  def refresh(self):
    saved = self._clamp_fn(self._params.get(self._param, return_default=True))
    # Nearest step to the (clamped) saved value.
    self._index = min(range(len(self._values)), key=lambda i: abs(self._values[i] - saved))

  def _adjust(self, step: int):
    self._index = max(0, min(len(self._values) - 1, self._index + step))
    # Non-blocking write: the control loops re-read params at ~1 s cadence.
    self._params.put(self._param, self.value, block=False)

  def _render_lane_viz(self, rect):
    # Lane from above: two lines, dashed centre, car rectangle shifted by
    # the preference (+ = right). Purely illustrative.
    cx = rect.x + rect.width / 2
    lane_half = 90
    top = rect.y + 6
    height = 44
    line_color = rl.Color(170, 170, 170, 255) if self.enabled else rl.GRAY
    for x in (cx - lane_half, cx + lane_half):
      rl.draw_line_ex(rl.Vector2(x, top), rl.Vector2(x, top + height), 4, line_color)
    for i in range(3):
      y = top + i * (height / 3)
      rl.draw_line_ex(rl.Vector2(cx, y), rl.Vector2(cx, y + height / 6), 3, line_color)
    # 60 cm maps to just inside the lane line.
    car_x = cx + (self.value / 60.0) * (lane_half - 26)
    car_color = rl.Color(51, 171, 76, 255) if self.enabled else rl.GRAY
    rl.draw_rectangle_rounded(rl.Rectangle(car_x - 22, top + 8, 44, height - 16), 0.35, 8, car_color)

  def _render(self, rect):
    y = rect.y + (rect.height - BUTTON_HEIGHT) / 2
    self._decrease.render(rl.Rectangle(rect.x, y, STEP_BUTTON_WIDTH, BUTTON_HEIGHT))
    self._increase.render(rl.Rectangle(rect.x + rect.width - STEP_BUTTON_WIDTH, y, STEP_BUTTON_WIDTH, BUTTON_HEIGHT))
    label_rect = rl.Rectangle(rect.x + STEP_BUTTON_WIDTH, y, rect.width - 2 * STEP_BUTTON_WIDTH, BUTTON_HEIGHT)
    if self._lane_viz:
      self._render_lane_viz(label_rect)
      label_rect = rl.Rectangle(label_rect.x, label_rect.y + 48, label_rect.width, label_rect.height - 48)
    gui_label(label_rect, self._format_fn(self.value), VALUE_FONT_SIZE,
              color=rl.WHITE if self.enabled else rl.GRAY, font_weight=FontWeight.MEDIUM, alignment=TextAlignment.CENTER)


def lane_offset_label(cm: int) -> str:
  if cm == 0:
    return tr("Center")
  return f"{abs(cm)} cm " + (tr("right") if cm > 0 else tr("left"))


def lane_offset_control() -> StepperAction:
  return StepperAction(
    PARAM_LANE_OFFSET_CM, list(range(-60, 61, 10)), clamp_lane_offset_cm,
    lane_offset_label, "<", ">", lane_viz=True)


def follow_distance_control() -> StepperAction:
  return StepperAction(
    PARAM_FOLLOW_DISTANCE, list(range(1, 8)), clamp_follow_distance,
    lambda step: f"{follow_seconds(step):.2f} s", "-", "+")
