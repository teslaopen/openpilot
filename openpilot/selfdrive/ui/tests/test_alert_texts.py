"""Every text of the 3X's alerts is drawn, and fits."""
import itertools

from openpilot.cereal import log
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.navigation.lane_words import alert_lines
from openpilot.selfdrive.selfdrived.events import EVENT_NAME, EVENTS, Alert
from openpilot.selfdrive.ui.onroad import alert_renderer as ar
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached

Size = log.SelfdriveState.AlertSize
ROOM = 2160 - 2 * 30 - 2 * ar.ALERT_MARGIN - 2 * ar.ALERT_PADDING


class TestAlertTexts(OpenpilotTestCase):
  def test_they_fit_beside_the_edges(self):
    gui_app.init_window("alert texts", fps=60)
    bold, regular = gui_app.font(FontWeight.BOLD), gui_app.font(FontWeight.NORMAL)
    for event, types in EVENTS.items():
      for kind, alert in types.items():
        if not isinstance(alert, Alert) or alert.alert_size in (Size.none, Size.full):  # a full one wraps
          continue
        name = f"{EVENT_NAME[event]}/{kind}"
        small = alert.alert_size == Size.small
        first = ar.BANNER_FONT_BIG if ar.is_banner(name) else ar.ALERT_FONT_MEDIUM if small else ar.ALERT_FONT_BIG
        second = ar.ALERT_FONT_SECOND if small else ar.ALERT_FONT_SMALL
        for text, font, size in ((alert.alert_text_1, bold, first), (alert.alert_text_2, regular, second)):
          assert measure_text_cached(font, text, size).x <= ROOM, f"{name}: {text}"

  def test_lanes_fit(self):
    gui_app.init_window("alert texts", fps=60)
    bold, regular = gui_app.font(FontWeight.BOLD), gui_app.font(FontWeight.NORMAL)
    both = (True, False)
    for side, known, outer, earlier, metric, by_itself in itertools.product(("left", "right", "none"), both, both, (0, 1, 12), both, both):
      instruction = log.NavInstruction.new_message()
      instruction.lanes = [{"active": i in (2, 3)} for i in range(7)] if known else []
      instruction.laneCall = {"side": side, "outerLane": outer, "lanesToCross": 6 if known else 0, "earlierExits": earlier, "distance": 3500., "kind": "split"}
      first, second = alert_lines(instruction.laneCall, instruction.lanes, metric, True, by_itself, False)
      assert measure_text_cached(bold, first, ar.ALERT_FONT_BIG).x <= ROOM, first
      assert measure_text_cached(regular, second, ar.ALERT_FONT_SMALL).x <= ROOM, second
