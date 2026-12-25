"""Every text of the 3X's alerts is drawn, and fits."""
from openpilot.cereal import log
from openpilot.common.test import OpenpilotTestCase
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
