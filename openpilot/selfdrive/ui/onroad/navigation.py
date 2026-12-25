import raylib_nb as rl
from openpilot.cereal import log
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.ui.lib.navigation import draw_maneuver_arrow, format_distance, format_remaining, routing
from openpilot.selfdrive.ui.onroad.lane_position import HEIGHT as LANE_POSITION_HEIGHT, MARGIN_RIGHT, MARGIN_TOP, WIDTH
from openpilot.selfdrive.ui.lib.calm import ACCENT, PLATE, SOFT, TEXT, Palette
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, TextAlignmentVertical
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import UnifiedLabel, gui_label

AlertSize = log.SelfdriveState.AlertSize

# Under the lane position control, as wide as it is, and above where the alerts start
GAP = 40
HEIGHT = 350
HEIGHT_WAITING = 90
HEIGHT_NO_GPS = 130
PADDING = 28

C = Palette(
  BACKGROUND=(rl.Color(0, 0, 0, 166), PLATE),
  WHITE=(rl.Color(255, 255, 255, 230), TEXT),
  ACCENT=(rl.Color(155, 230, 185, 255), ACCENT),
  GREY=(rl.Color(190, 190, 190, 255), SOFT),
)


class NavigationPanel(Widget):
  """The next turn, its road, and the time and distance left. It shows directions and takes no touches."""

  def __init__(self):
    super().__init__()
    self._road_label = UnifiedLabel('', 48, FontWeight.SEMI_BOLD, C.WHITE, alignment_vertical=TextAlignmentVertical.MIDDLE)
    self.set_visible(self._should_show)

  @staticmethod
  def _should_show() -> bool:
    # a full screen alert covers the corner
    return ui_state.navigation_enabled and ui_state.nav_destination_set and ui_state.sm['selfdriveState'].alertSize != AlertSize.full

  def place(self, content_rect: rl.Rectangle, below_lane_position: bool) -> rl.Rectangle:
    y = content_rect.y + MARGIN_TOP + (LANE_POSITION_HEIGHT + GAP if below_lane_position else 0)
    height = HEIGHT if routing() else HEIGHT_NO_GPS if latest_gps_source(ui_state.sm) is None else HEIGHT_WAITING
    return rl.Rectangle(content_rect.x + content_rect.width - MARGIN_RIGHT - WIDTH, y, WIDTH, height)

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rounded(rect, 0.35 * LANE_POSITION_HEIGHT / min(rect.width, rect.height), 10, C.BACKGROUND)  # the lane position control's corners
    x, width = rect.x + PADDING, rect.width - 2 * PADDING
    if not routing():
      gui_label(rl.Rectangle(x, rect.y + 20, width, 50), tr('Waiting for route'), 44, C.WHITE, FontWeight.SEMI_BOLD)
      if latest_gps_source(ui_state.sm) is None:
        gui_label(rl.Rectangle(x, rect.y + 72, width, 40), tr('No GPS fix yet'), 32, C.GREY, FontWeight.MEDIUM)
      return

    instruction = ui_state.sm['navInstruction']
    draw_maneuver_arrow(x + 42, rect.y + 66, instruction.maneuverModifier, 2.6, C.ACCENT)
    gui_label(rl.Rectangle(x + 104, rect.y + 22, width - 104, 88), format_distance(max(0, instruction.maneuverDistance)), 80, C.WHITE, FontWeight.BOLD)
    self._road_label.set_text(instruction.maneuverPrimaryText)
    self._road_label.set_text_color(C.WHITE)
    self._road_label.render(rl.Rectangle(x, rect.y + 122, width, 116))
    gui_label(rl.Rectangle(x, rect.y + 248, width, 48), format_remaining(instruction), 44, C.WHITE, FontWeight.BOLD)
    gui_label(rl.Rectangle(x, rect.y + 300, width, 30), 'Data: OpenStreetMap', 26, C.GREY, FontWeight.MEDIUM)
