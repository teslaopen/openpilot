#!/usr/bin/env python3
"""The lane position control in the corner of the 3X driving screen.

Dependency-free like test_driving_feel_stepper.py: stub the UI modules and load
the widget by path.
"""
import importlib.util
import os
import sys
import types
import unittest
from typing import NamedTuple
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CONTROLS = os.path.join(HERE, "..", "..", "controls", "lib")
PREAP = 'TESLA_MODEL_S_PREAP'


class MousePos(NamedTuple):
  x: float
  y: float


class Vector2:
  def __init__(self, x=0, y=0):
    self.x, self.y = x, y


class Rectangle:
  def __init__(self, x=0, y=0, width=0, height=0):
    self.x, self.y, self.width, self.height = x, y, width, height


def check_collision_point_rec(pos, rect):
  # raylib_nb refuses anything but its own structs
  if type(pos) is not Vector2 or type(rect) is not Rectangle:
    raise TypeError("check_collision_point_rec(): incompatible function arguments")
  return rect.x <= pos.x < rect.x + rect.width and rect.y <= pos.y < rect.y + rect.height


class Widget:
  def __init__(self):
    self._rect = Rectangle()
    self._visible = lambda: True

  def set_visible(self, visible):
    self._visible = visible

  @property
  def is_visible(self):
    return self._visible()

  def show_event(self):
    pass


class FakeParams:
  def __init__(self, value):
    self.value, self.writes = value, []

  def get(self, key, return_default=False):
    assert key == "DrivingLaneOffsetCm"
    return self.value

  def put(self, key, value):
    assert key == "DrivingLaneOffsetCm" and type(value) is int
    self.writes.append(value)


def load(name, path):
  spec = importlib.util.spec_from_file_location(name, path)
  mod = importlib.util.module_from_spec(spec)
  sys.modules[name] = mod  # dataclasses look their module up
  spec.loader.exec_module(mod)
  return mod


def module(name, **attrs):
  mod = types.ModuleType(name)
  vars(mod).update(attrs)
  return mod


def make_control(saved=0, fingerprint=PREAP, alert_size=0):
  ns = types.SimpleNamespace
  ui_state = ns(CP=ns(carFingerprint=fingerprint), params=FakeParams(saved), sm={'selfdriveState': ns(alertSize=alert_size)})
  rl = module("raylib_nb", Rectangle=Rectangle, Vector2=Vector2, Color=lambda *a: a, check_collision_point_rec=check_collision_point_rec)
  mods = {
    "raylib_nb": rl,
    "openpilot.cereal": module("openpilot.cereal", log=ns(SelfdriveState=ns(AlertSize=ns(full=3)), LaneChangeState=ns(off=0))),
    "openpilot.selfdrive.ui.ui_state": module("ui_state", ui_state=ui_state),
    "openpilot.selfdrive.ui.widgets.driving_feel": module("driving_feel", draw_stepper_arrow=None),
    "openpilot.system.ui.lib.application": module("application", gui_app=ns(font=lambda w: None), FontWeight=ns(SEMI_BOLD=1), MousePos=MousePos),
    "openpilot.system.ui.lib.text_measure": module("text_measure", measure_text_cached=None),
    "openpilot.system.ui.widgets": module("widgets", Widget=Widget),
  }
  with mock.patch.dict(sys.modules, mods):
    for lib in ("driving_prefs", "lateral_offset"):
      load(f"openpilot.selfdrive.controls.lib.{lib}", os.path.join(CONTROLS, f"{lib}.py"))
    control = load("lane_position_under_test", os.path.join(HERE, "..", "onroad", "lane_position.py")).LanePositionControl()
  control._rect = control.place(Rectangle(30, 30, 2100, 1020))
  control.show_event()
  return control, ui_state.params


class TestLanePosition(unittest.TestCase):
  def tap(self, control, where, release=None):
    r = control._rect
    at = {'left': r.x + 60, 'bar': r.x + r.width / 2, 'right': r.x + r.width - 60}
    control._handle_mouse_press(MousePos(at[where], r.y + 60))
    control._handle_mouse_release(MousePos(at[release or where], r.y + 60))

  def test_arrows_step_and_right_is_positive(self):
    control, params = make_control()
    for where in ('right', 'right', 'left', 'left', 'left'):
      self.tap(control, where)
    self.assertEqual(params.writes, [10, 20, 10, 0, -10])

  def test_stops_at_the_limits(self):
    for where, limit in (('right', 60), ('left', -60)):
      control, params = make_control()
      for _ in range(9):
        self.tap(control, where)
      self.assertEqual((params.writes[-1], len(params.writes)), (limit, 6))

  def test_bar_centres(self):
    control, params = make_control(saved=-40)
    self.tap(control, 'bar')
    self.tap(control, 'bar')
    self.assertEqual(params.writes, [0])

  def test_sliding_off_is_not_a_tap(self):
    control, params = make_control(saved=20)
    self.tap(control, 'right', release='left')
    self.tap(control, 'left', release='bar')
    self.assertEqual(params.writes, [])

  def test_road_view_leaves_its_touches_alone(self):
    control, _ = make_control()
    r = control._rect
    self.assertTrue(control.owns_touch(MousePos(r.x + 60, r.y + 60)))
    self.assertTrue(control.owns_touch(MousePos(r.x - 20, r.y + r.height + 20)))  # near miss
    self.assertFalse(control.owns_touch(MousePos(r.x - 200, r.y + 60)))

  def test_hidden_when_it_would_do_nothing(self):
    for kwargs in ({'fingerprint': 'TESLA_MODEL_3'}, {'alert_size': 3}):
      control, _ = make_control(**kwargs)
      self.assertFalse(control.is_visible)
      self.assertFalse(control.owns_touch(MousePos(control._rect.x + 60, control._rect.y + 60)))

  def test_bad_saved_value(self):
    for saved, shown in ((None, 0), (37, 40), (999, 60)):
      self.assertEqual(make_control(saved=saved)[0]._offset_cm, shown)


if __name__ == "__main__":
  unittest.main()
