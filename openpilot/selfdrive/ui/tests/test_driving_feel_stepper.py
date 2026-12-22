#!/usr/bin/env python3
"""Regression test: StepperAction must not override Widget._layout().

Widget.render() calls self._layout() with no arguments. The driving-feel
stepper originally defined _layout(self, rect), so rendering the Steering
settings page raised TypeError and crashed the UI on the 3X (reported
2026-12-21, Driving feel section never appeared).

Dependency-free: stub raylib_nb/gui_app/list_view, load the widget by path.
"""
import importlib.util
import os
import sys
import types
import unittest
from typing import NamedTuple


class MousePos(NamedTuple):
  x: float
  y: float


def _load_stepper():
  pyray = types.ModuleType("raylib_nb")

  class Rectangle:
    def __init__(self, x=0, y=0, width=0, height=0):
      self.x, self.y, self.width, self.height = x, y, width, height

  class Vector2:
    def __init__(self, x=0, y=0):
      self.x, self.y = x, y

  class Color:
    def __init__(self, *a):
      self.args = a

  pyray.Rectangle, pyray.Vector2, pyray.Color = Rectangle, Vector2, Color
  pyray.get_mouse_position = lambda: Vector2(0, 0)

  def check_collision_point_rec(pos, rect):
    # raylib_nb refuses anything but its own structs, unlike pyray
    if type(pos) is not Vector2 or type(rect) is not Rectangle:
      raise TypeError("check_collision_point_rec(): incompatible function arguments")
    return rect.x <= pos.x < rect.x + rect.width and rect.y <= pos.y < rect.y + rect.height
  pyray.check_collision_point_rec = check_collision_point_rec
  pyray.draw_rectangle_rounded = lambda *a: None
  pyray.draw_triangle_fan = lambda *a: None
  pyray.draw_rectangle = lambda *a: None
  pyray.draw_text_ex = lambda *a: None

  app = types.ModuleType("openpilot.system.ui.lib.application")
  app.gui_app = types.SimpleNamespace(font=lambda weight: object())
  app.FontWeight = types.SimpleNamespace(MEDIUM=1)
  app.MousePos = MousePos

  measure = types.ModuleType("openpilot.system.ui.lib.text_measure")
  measure.measure_text_cached = lambda font, text, size: Vector2(len(text) * 10, size)

  list_view = types.ModuleType("openpilot.system.ui.widgets.list_view")

  class ItemAction:
    """Mirrors the real Widget contract: render() calls _layout() bare."""

    def __init__(self, width=0, enabled=True):
      self._rect = Rectangle(0, 0, width, 170)
      self.enabled = enabled
      self.is_pressed = False

    def _layout(self):
      pass

    def render(self, rect=None):
      if rect is not None:
        self._rect = rect
      self._layout()  # exactly what Widget.render() does
      return self._render(self._rect)

  class ListItem:
    def __init__(self, title="", description=None, action_item=None):
      self.title, self.description, self.action_item = title, description, action_item

  list_view.ItemAction, list_view.ListItem = ItemAction, ListItem

  for name, mod in [("raylib_nb", pyray),
                    ("openpilot", types.ModuleType("openpilot")),
                    ("openpilot.system", types.ModuleType("openpilot.system")),
                    ("openpilot.system.ui", types.ModuleType("openpilot.system.ui")),
                    ("openpilot.system.ui.lib", types.ModuleType("openpilot.system.ui.lib")),
                    ("openpilot.system.ui.lib.application", app),
                    ("openpilot.system.ui.lib.text_measure", measure),
                    ("openpilot.system.ui.widgets", types.ModuleType("openpilot.system.ui.widgets")),
                    ("openpilot.system.ui.widgets.list_view", list_view)]:
    sys.modules[name] = mod

  path = os.path.join(os.path.dirname(__file__), "..", "widgets", "driving_feel.py")
  spec = importlib.util.spec_from_file_location("driving_feel", path)
  mod = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(mod)
  return mod


class TestStepperLayoutRegression(unittest.TestCase):
  def test_arrow_presses_change_the_value(self):
    # On the 3X each arrow press crashed the screen: the MousePos tuple was
    # passed straight to raylib_nb, and the callback used a removed method.
    mod = _load_stepper()
    seen = []
    action = mod.StepperAction(value=5, min_value=1, max_value=13, step=1, label_fn=str, callback=seen.append)
    left, center, right = action._stepper_layout(action._rect)
    action.is_pressed = True

    def press(rect):
      action._handle_mouse_release(MousePos(rect.x + rect.width / 2, rect.y + rect.height / 2))
      action.render()

    press(right)
    press(right)
    press(left)
    press(center)
    self.assertEqual(seen, [6, 7, 6])

  def test_render_does_not_crash_on_layout(self):
    mod = _load_stepper()
    seen = []
    stepper = mod.StepperAction(value=0, min_value=-60, max_value=60, step=10,
                                label_fn=lambda v: f"{v} cm",
                                callback=seen.append, lane_viz=True)
    # Would raise TypeError before the fix (Widget.render -> _layout()).
    self.assertFalse(stepper.render())
    stepper._layout()  # bare call must stay valid

  def test_stepper_bounds(self):
    mod = _load_stepper()
    stepper = mod.StepperAction(value=999, min_value=1, max_value=7, step=1,
                                label_fn=str)
    self.assertEqual(stepper.get_value(), 7)


if __name__ == "__main__":
  unittest.main()
