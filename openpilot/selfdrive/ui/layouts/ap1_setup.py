"""Tesla AP1 setup guide widget (big UI / comma 3X).

Deliberately not auto-opened: a pushed widget sits on top of the main
layout, so auto-opening could cover onboarding, offroad alerts, or the
driving screen. It is opened by hand from Settings > Device, only while
offroad, and it closes itself the moment the car is started or engaged.
Content and rules live in ap1_setup_state.py; this file only draws them
and reads existing state. It sends nothing to the car.
"""
from dataclasses import replace

import raylib_nb as rl

from openpilot.common.params import Params
from openpilot.selfdrive.ui.layouts.ap1_setup_state import FIRST_BODY, FIRST_BUTTON, FIRST_TITLE, STEPS, GuideState, Snapshot, should_close, step_body
from openpilot.selfdrive.ui.layouts.ap1_setup_state import can_turn_off_speed_control
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, TextAlignment, TextAlignmentVertical, gui_app
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.label import Label

MARGIN = 165
BUTTON_HEIGHT = 180
BACKGROUND = rl.Color(0, 0, 0, 255)
MUTED = rl.Color(170, 170, 170, 255)


def read_snapshot(params: Params) -> Snapshot:
  """Read once when the guide opens; params are not polled per frame."""
  cp = ui_state.CP
  return Snapshot(
    car_id=cp.carFingerprint if cp is not None and cp.brand != "mock" else None,
    brand=cp.brand if cp is not None else None,
    unrecognized=params.get("Offroad_CarUnrecognized") is not None,
    speed_control_on=params.get_bool("AlphaLongitudinalEnabled"),
  )


class AP1SetupGuide(Widget):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._state = GuideState()
    self._snapshot = Snapshot()
    self._title = Label("", font_size=90, font_weight=FontWeight.BOLD, text_alignment=TextAlignment.LEFT,
                        text_alignment_vertical=TextAlignmentVertical.TOP)
    self._body = Label("", font_size=48, font_weight=FontWeight.MEDIUM, text_alignment=TextAlignment.LEFT,
                       text_alignment_vertical=TextAlignmentVertical.TOP)
    self._progress = Label("", font_size=44, font_weight=FontWeight.MEDIUM, text_alignment=TextAlignment.LEFT,
                           text_alignment_vertical=TextAlignmentVertical.TOP, text_color=MUTED)
    self._primary_btn = Button(FIRST_BUTTON, click_callback=self._on_primary, button_style=ButtonStyle.PRIMARY, font_size=72)
    self._back_btn = Button("Back", click_callback=lambda: self._state.back(), font_size=58)
    self._close_btn = Button("Close", click_callback=self._close, font_size=58)
    self._speed_off_btn = Button("Turn speed control off", click_callback=self._turn_speed_control_off,
                                 button_style=ButtonStyle.DANGER, font_size=52)
    self._closed = False

  @property
  def covers_screen(self) -> bool:
    return True

  def show_event(self):
    super().show_event()
    self._state = GuideState()
    self._snapshot = read_snapshot(self._params)
    self._closed = False

  def _close(self):
    # Idempotent: a tap on Close and the car starting in the same frame must pop only this guide
    if self._closed:
      return
    self._closed = True
    gui_app.pop_widget()

  def _turn_speed_control_off(self):
    # OFF only, and only while the car is off (the guide closes itself otherwise). Never turns anything on.
    snapshot = replace(self._snapshot, started=ui_state.started, engaged=ui_state.engaged)
    if can_turn_off_speed_control(snapshot):
      self._params.put_bool("AlphaLongitudinalEnabled", False, block=True)
      self._snapshot = read_snapshot(self._params)

  def _on_primary(self):
    if not self._state.next():
      self._close()

  def _render(self, _):
    snapshot = replace(self._snapshot, started=ui_state.started, engaged=ui_state.engaged)
    if should_close(snapshot):
      self._close()
      return -1

    rl.draw_rectangle_rec(self._rect, BACKGROUND)
    x = self._rect.x + MARGIN
    width = self._rect.width - 2 * MARGIN
    btn_y = self._rect.y + self._rect.height - BUTTON_HEIGHT - 60

    if self._state.on_first_scene:
      self._progress.set_text("")
      self._title.set_text(FIRST_TITLE)
      self._body.set_text(FIRST_BODY)
      self._primary_btn.set_text(FIRST_BUTTON)
    else:
      step = STEPS[self._state.index]
      self._progress.set_text(f"Step {self._state.index + 1} of {len(STEPS)}")
      self._title.set_text(step.title)
      self._body.set_text(step_body(self._state.index, snapshot))
      self._primary_btn.set_text(step.button)

    self._progress.render(rl.Rectangle(x, self._rect.y + 70, width, 60))
    self._title.render(rl.Rectangle(x, self._rect.y + 140, width, 130))
    show_speed_off = (not self._state.on_first_scene) and self._state.index == 0 and can_turn_off_speed_control(snapshot)
    body_bottom = btn_y - (BUTTON_HEIGHT + 30 if show_speed_off else 0)
    self._body.render(rl.Rectangle(x, self._rect.y + 285, width, body_bottom - self._rect.y - 310))

    if self._state.on_first_scene:
      # One decision: one big blue button, with a quiet way out.
      self._primary_btn.render(rl.Rectangle(x, btn_y, width - 340, BUTTON_HEIGHT))
      self._close_btn.render(rl.Rectangle(x + width - 300, btn_y, 300, BUTTON_HEIGHT))
    else:
      # Back, Next, and a way out on every step (not only the first scene)
      self._back_btn.render(rl.Rectangle(x, btn_y, 340, BUTTON_HEIGHT))
      self._primary_btn.render(rl.Rectangle(x + 380, btn_y, width - 380 - 340, BUTTON_HEIGHT))
      self._close_btn.render(rl.Rectangle(x + width - 300, btn_y, 300, BUTTON_HEIGHT))
      if show_speed_off:
        self._speed_off_btn.render(rl.Rectangle(x, btn_y - BUTTON_HEIGHT - 30, 760, BUTTON_HEIGHT))
    return -1
