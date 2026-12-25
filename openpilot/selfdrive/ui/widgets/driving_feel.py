import time
import raylib_nb as rl
from collections.abc import Callable

from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets.list_view import ItemAction, ListItem

ARROW_WIDTH = 130
ARROW_HEIGHT = 110
GAP = 20
LABEL_FONT_SIZE = 44


def draw_stepper_arrow(cx: float, cy: float, direction: int, color: rl.Color):
  tip = rl.Vector2(cx + direction * 26, cy)
  top = rl.Vector2(cx - direction * 20, cy - 30)
  bottom = rl.Vector2(cx - direction * 20, cy + 30)
  # raylib_nb has no draw_triangle; a 3-point fan is the same shape. It wants counter-clockwise winding
  points = [tip, bottom, top] if direction < 0 else [tip, top, bottom]
  rl.draw_triangle_fan(points, 3, color)


class StepperAction(ItemAction):
  """Left/right arrow stepper with a centre label (and optional lane viz).

  Raw-drawn, modelled on MultipleButtonAction. Arrows are >=120x100 touch
  targets and dim at the bounds. ``callback`` receives the new value.
  """

  def __init__(self, value: int, min_value: int, max_value: int, step: int,
               label_fn: Callable[[int], str], callback: Callable[[int], None] | None = None,
               center_width: int = 240, lane_viz: bool = False):
    super().__init__(width=ARROW_WIDTH * 2 + center_width + GAP * 2, enabled=True)
    self._min, self._max, self._step = min_value, max_value, step
    self._label_fn = label_fn
    self.callback = callback
    self._center_width = center_width
    self._lane_viz = lane_viz
    self._font = gui_app.font(FontWeight.MEDIUM)
    self._value = self._clamp(value)

  def _clamp(self, value: int) -> int:
    return max(self._min, min(self._max, int(value)))

  def value_label(self, value: int) -> str:
    return self._label_fn(self._clamp(value))

  def set_value(self, value: int):
    self._value = self._clamp(value)

  def get_value(self) -> int:
    return self._value

  def _stepper_layout(self, rect: rl.Rectangle):
    y = rect.y + (rect.height - ARROW_HEIGHT) / 2
    left = rl.Rectangle(rect.x, y, ARROW_WIDTH, ARROW_HEIGHT)
    center = rl.Rectangle(rect.x + ARROW_WIDTH + GAP, rect.y, self._center_width, rect.height)
    right = rl.Rectangle(center.x + self._center_width + GAP, y, ARROW_WIDTH, ARROW_HEIGHT)
    return left, center, right

  def _draw_arrow(self, rect: rl.Rectangle, direction: int, active: bool):
    mouse_pos = rl.get_mouse_position()
    is_pressed = active and self.enabled and self.is_pressed and rl.check_collision_point_rec(mouse_pos, rect)
    if not active or not self.enabled:
      bg = rl.Color(40, 40, 40, 255)
      fg = rl.Color(100, 100, 100, 255)
    elif is_pressed:
      bg = rl.Color(74, 74, 74, 255)
      fg = rl.Color(228, 228, 228, 255)
    else:
      bg = rl.Color(57, 57, 57, 255)
      fg = rl.Color(228, 228, 228, 255)
    rl.draw_rectangle_rounded(rect, 0.35, 20, bg)
    draw_stepper_arrow(rect.x + rect.width / 2, rect.y + rect.height / 2, direction, fg)

  def _draw_lane_viz(self, rect: rl.Rectangle):
    # Top-down lane: two lines, car marker shifted by the preference.
    cx = rect.x + rect.width / 2
    half_lane = 110
    viz_y = rect.y + 12
    viz_h = 84
    line_color = rl.Color(200, 200, 200, 255)
    for x in (cx - half_lane, cx + half_lane):
      rl.draw_rectangle(int(x - 3), int(viz_y), 6, int(viz_h), line_color)
    # Centre tick
    rl.draw_rectangle(int(cx - 2), int(viz_y + viz_h - 14), 4, 14, rl.Color(120, 120, 120, 255))
    span = max(abs(self._min), abs(self._max), 1)
    car_w, car_h = 54, 76
    car_x = cx + (self._value / span) * (half_lane - car_w / 2 - 8) - car_w / 2
    car_rect = rl.Rectangle(car_x, viz_y + (viz_h - car_h) / 2, car_w, car_h)
    rl.draw_rectangle_rounded(car_rect, 0.3, 12, rl.Color(51, 171, 76, 255))

  def _render(self, rect: rl.Rectangle):
    left, center, right = self._stepper_layout(rect)
    self._draw_arrow(left, -1, self._value > self._min)
    self._draw_arrow(right, 1, self._value < self._max)

    label = self._label_fn(self._value)
    text_size = measure_text_cached(self._font, label, LABEL_FONT_SIZE)
    if self._lane_viz:
      self._draw_lane_viz(center)
      label_y = center.y + center.height - text_size.y - 10
    else:
      label_y = center.y + (center.height - text_size.y) / 2
    rl.draw_text_ex(self._font, label,
                    rl.Vector2(center.x + (center.width - text_size.x) / 2, label_y),
                    LABEL_FONT_SIZE, 0, rl.Color(228, 228, 228, 255))
    return False

  def _handle_mouse_release(self, mouse_pos: MousePos):
    if not self.enabled:
      return
    left, _, right = self._stepper_layout(self._rect)
    new_value = self._value
    # raylib_nb only takes its own Vector2, not the MousePos tuple
    pos = rl.Vector2(mouse_pos.x, mouse_pos.y)
    if rl.check_collision_point_rec(pos, left):
      new_value = self._clamp(self._value - self._step)
    elif rl.check_collision_point_rec(pos, right):
      new_value = self._clamp(self._value + self._step)
    if new_value != self._value:
      self._value = new_value
      if self.callback:
        self.callback(new_value)


class HoldStepperAction(StepperAction):
  """For many small steps: keep an arrow pressed and it keeps stepping, faster after a while."""
  HOLD_DELAY = 0.5   # s before it repeats
  SLOW, FAST = 0.1, 0.04  # s per step
  FAST_AFTER = 1.5   # s

  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self._press_pos: MousePos | None = None
    self._next_step = 0.0
    self._pressed_at = 0.0
    self._repeated = False

  def _handle_mouse_press(self, mouse_pos: MousePos):
    super()._handle_mouse_press(mouse_pos)
    self._press_pos = mouse_pos
    self._pressed_at = time.monotonic()
    self._next_step = self._pressed_at + self.HOLD_DELAY
    self._repeated = False

  def _update_state(self):
    super()._update_state()
    if not self.is_pressed:
      self._press_pos = None
    elif self._press_pos is not None and time.monotonic() >= self._next_step:
      now = time.monotonic()
      self._next_step = now + (self.FAST if now - self._pressed_at > self.FAST_AFTER else self.SLOW)
      self._repeated = True
      super()._handle_mouse_release(self._press_pos)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    if not self._repeated:  # the end of a long press is not another step
      super()._handle_mouse_release(mouse_pos)


def stepper_item(title: str, description: str, action: StepperAction) -> ListItem:
  return ListItem(title=title, description=description, action_item=action)
