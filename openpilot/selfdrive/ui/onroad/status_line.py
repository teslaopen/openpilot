import raylib_nb as rl
from openpilot.selfdrive.ui.lib.calm import ACCENT, PLATE, SOFT, TEXT, Palette
from openpilot.selfdrive.ui.lib.side_view import OFF, ON, UNKNOWN
from openpilot.selfdrive.ui.lib.status_line import NO_CAR, StatusLine, status_line_on
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

SIZE = 42
HEIGHT = 74
TOP = 304      # right under "mph"
PADDING = 30
BETWEEN = 40   # from one thing to the next
ROOM = 1040    # the controls at the right begin beyond this
C = Palette(
  PLATE=(rl.Color(0, 0, 0, 140), PLATE),
  LABEL=(rl.Color(255, 255, 255, 190), SOFT),
  WHITE=(rl.WHITE, TEXT),
  GREY=(rl.Color(166, 166, 166, 255), SOFT),
  GREEN=(rl.Color(128, 216, 166, 255), ACCENT),
)


def state_color(state: str) -> rl.Color:
  return C.GREEN if state == ON else C.GREY if state in (OFF, UNKNOWN, NO_CAR) else C.WHITE


class StatusLineView(Widget):
  """One line under the speed: steering, following, real and chosen gap. Off by default (NAPStatusLine)."""

  size, height, padding, between, roundness = SIZE, HEIGHT, PADDING, BETWEEN, 0.5
  labels = ("STEERING", "FOLLOWING", "GAP")

  def __init__(self):
    super().__init__()
    self._line = StatusLine()
    self._bold = gui_app.font(FontWeight.BOLD)
    self._semi_bold = gui_app.font(FontWeight.SEMI_BOLD)
    self.set_visible(status_line_on)

  def room(self, content: rl.Rectangle) -> float:
    return min(ROOM, content.width)

  def words(self) -> list[tuple[str, rl.Color, rl.Font, bool]]:
    """Text, color, font, and whether something new starts with it."""
    steering, following, gap, chosen = self._line.parts()
    steer_label, follow_label, gap_label = self.labels
    words = [(tr(steer_label), C.LABEL, self._semi_bold, True), (tr(steering), state_color(steering), self._bold, False),
             (tr(follow_label), C.LABEL, self._semi_bold, True), (tr(following), state_color(following), self._bold, False),
             (tr(gap_label), C.LABEL, self._semi_bold, True), (tr(gap) if gap == NO_CAR else gap, state_color(gap), self._bold, False)]
    if chosen:
      words.append((f"{tr('set')} {chosen}", C.LABEL, self._semi_bold, False))
    return words

  def place(self, content: rl.Rectangle, width: float) -> rl.Rectangle:
    return rl.Rectangle(content.x + (content.width - width) / 2, content.y + TOP, width, self.height)

  def _render(self, rect: rl.Rectangle) -> None:
    words, size = self.words(), self.size
    while True:
      space = size * 0.32
      widths = [measure_text_cached(font, text, size).x for text, _, font, _ in words]
      gaps = [0.0] + [self.between if new else space for _, _, _, new in words[1:]]
      width = sum(widths) + sum(gaps) + 2 * self.padding
      if width <= self.room(rect) or size <= 16:
        break
      size -= 1
    box = self.place(rect, width)
    rl.draw_rectangle_rounded(box, self.roundness, 10, C.PLATE)
    x = box.x + self.padding
    for (text, color, font, _), text_width, gap in zip(words, widths, gaps, strict=True):
      x += gap
      rl.draw_text_ex(font, text, rl.Vector2(x, box.y + (box.height - measure_text_cached(font, text, size).y) / 2), size, 0, color)
      x += text_width
