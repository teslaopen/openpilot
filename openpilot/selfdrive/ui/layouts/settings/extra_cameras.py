"""Extra cameras check screen (big UI / comma 3X).

Buried in the Advanced section of the pre-AP settings, after guided setup. Read-only: it
looks for a USB camera and says in plain words whether this comma can
use it. It never opens a camera and never talks to the car.
"""
import pyray as rl

from openpilot.common.extra_cameras import check_extra_cameras
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.label import Label

MARGIN = 165
BUTTON_HEIGHT = 180
BACKGROUND = rl.Color(0, 0, 0, 255)
MUTED = rl.Color(170, 170, 170, 255)


class ExtraCamerasCheck(Widget):
  def __init__(self):
    super().__init__()
    self._result = None
    self._title = Label("", font_size=80, font_weight=FontWeight.BOLD, text_alignment=rl.GuiTextAlignment.TEXT_ALIGN_LEFT,
                        text_alignment_vertical=rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP)
    self._body = Label("", font_size=48, font_weight=FontWeight.MEDIUM, text_alignment=rl.GuiTextAlignment.TEXT_ALIGN_LEFT,
                       text_alignment_vertical=rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP)
    self._detail = Label("", font_size=36, font_weight=FontWeight.MEDIUM, text_alignment=rl.GuiTextAlignment.TEXT_ALIGN_LEFT,
                         text_alignment_vertical=rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP, text_color=MUTED)
    self._again_btn = Button("Check again", click_callback=self._check, button_style=ButtonStyle.PRIMARY, font_size=64)
    self._close_btn = Button("Close", click_callback=lambda: gui_app.pop_widget(), font_size=58)

  @property
  def covers_screen(self) -> bool:
    return True

  def show_event(self):
    super().show_event()
    self._check()

  def _check(self):
    self._result = check_extra_cameras()

  def _render(self, _):
    if ui_state.started or ui_state.engaged:
      gui_app.pop_widget()
      return -1
    if self._result is None:
      self._check()
    rl.draw_rectangle_rec(self._rect, BACKGROUND)
    x = self._rect.x + MARGIN
    width = self._rect.width - 2 * MARGIN
    btn_y = self._rect.y + self._rect.height - BUTTON_HEIGHT - 60
    self._title.set_text("Extra cameras")
    self._body.set_text(f"{self._result.title}.\n\n{self._result.body}")
    self._detail.set_text(self._result.detail)
    self._title.render(rl.Rectangle(x, self._rect.y + 90, width, 120))
    self._body.render(rl.Rectangle(x, self._rect.y + 235, width, btn_y - self._rect.y - 380))
    self._detail.render(rl.Rectangle(x, btn_y - 110, width, 90))
    self._close_btn.render(rl.Rectangle(x, btn_y, 340, BUTTON_HEIGHT))
    self._again_btn.render(rl.Rectangle(x + 380, btn_y, width - 380, BUTTON_HEIGHT))
    return -1
