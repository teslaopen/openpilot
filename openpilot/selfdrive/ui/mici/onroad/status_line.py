import raylib_nb as rl
from openpilot.selfdrive.ui.lib.status_line import status_line_on
from openpilot.selfdrive.ui.onroad.alert_renderer import is_banner
from openpilot.selfdrive.ui.onroad.status_line import StatusLineView
from openpilot.selfdrive.ui.ui_state import ui_state

BOTTOM = 34  # above the steering bar
LEFT = 10
RIGHT = 44   # the confidence ball


class MiciStatusLineView(StatusLineView):
  """The comma 4's: along the bottom of the picture. The developer display is there and says the same.
  The car signals are there too, and take its place."""

  size, height, padding, between, roundness = 23, 34, 12, 14, 0.5
  labels = ("STEER", "FOLLOW", "GAP")

  def __init__(self):
    super().__init__()
    self.set_visible(lambda: status_line_on() and not ui_state.developer_hud and not ui_state.can_signals and
                     not is_banner(ui_state.sm['selfdriveState'].alertType))

  def room(self, content: rl.Rectangle) -> float:
    return content.width - LEFT - RIGHT

  def place(self, content: rl.Rectangle, width: float) -> rl.Rectangle:
    return rl.Rectangle(content.x + LEFT, content.y + content.height - BOTTOM - self.height, width, self.height)
