from openpilot.selfdrive.ui.mici.onroad.dev_hud import MARGIN
from openpilot.selfdrive.ui.onroad.alert_renderer import is_banner
from openpilot.selfdrive.ui.onroad.can_signals import CanSignalsView
from openpilot.selfdrive.ui.ui_state import ui_state


class MiciCanSignalsView(CanSignalsView):
  """The same on the comma 4: two columns. There is no room for the developer display or the status
  line beside them, so these come instead of both."""

  size, line_height, column, columns, padding, roundness = 20, 25, 186, 2, 9, 0.2
  left, margin, between = MARGIN, MARGIN, 6
  small_alert = None  # that is at the top there

  @staticmethod
  def _should_show() -> bool:
    return CanSignalsView._should_show() and not is_banner(ui_state.sm['selfdriveState'].alertType)  # drawn where these are
