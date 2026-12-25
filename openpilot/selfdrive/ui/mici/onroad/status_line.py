import raylib_nb as rl
from openpilot.selfdrive.ui.onroad.status_line import StatusLineView

BOTTOM = 34  # above the steering bar
LEFT = 10
RIGHT = 44   # the confidence ball


class MiciStatusLineView(StatusLineView):
  """The comma 4's: along the bottom of the picture."""

  size, height, padding, between, roundness = 23, 34, 12, 14, 0.5
  labels = ("STEER", "CRUISE", "GAP")

  def room(self, content: rl.Rectangle) -> float:
    return content.width - LEFT - RIGHT

  def place(self, content: rl.Rectangle, width: float) -> rl.Rectangle:
    return rl.Rectangle(content.x + LEFT, content.y + content.height - BOTTOM - self.height, width, self.height)
