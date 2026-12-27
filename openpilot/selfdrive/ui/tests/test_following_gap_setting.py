"""Following closer than 2 seconds: chosen on both screens, and only after its warning is accepted."""
from unittest import mock

import raylib_nb as rl

from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.driving_prefs import (FOLLOW_DISTANCE_MAX, FOLLOW_DISTANCE_SHORTEST, PARAM_FOLLOW_DISTANCE,
                                                            PARAM_SHORT_GAP_ACCEPTED, PREAP_FOLLOW_SECONDS, preap_follow_seconds, read_follow_step)
from openpilot.selfdrive.ui.layouts.settings import nap as tici_nap
from openpilot.selfdrive.ui.layouts.settings.nap_content import (SHORT_GAP_BRAKE_IN, SHORT_GAP_WARNING, SHORT_GAP_WARNING_LONG,
                                                                 SHORT_GAP_WARNING_WHY, gap_distance_label)
from openpilot.selfdrive.ui.lib.settings_backup import NEVER_BACKUP, WARNED_KEYS
from openpilot.selfdrive.ui.mici.layouts.settings import nap as mici_nap
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.system.ui.widgets import DialogResult
from openpilot.system.ui.widgets.confirm_dialog import BUTTON_HEIGHT, MARGIN, RICH_OUTER_MARGIN, TEXT_PADDING


class TestFollowingGapSetting(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_every_short_gap_is_in_the_warning(self):
    assert set(SHORT_GAP_BRAKE_IN) == {s for s in PREAP_FOLLOW_SECONDS if s < 2.0}
    for seconds, left in SHORT_GAP_BRAKE_IN.items():
      feet = gap_distance_label(seconds, False).split(" ")[0]
      assert f"{seconds:.1f} s gap ({feet} ft): {left:.1f} s" in SHORT_GAP_WARNING_LONG
    assert SHORT_GAP_WARNING_WHY == f"0.7 s at 65 mph: {gap_distance_label(0.7, False).split(' ')[0]} ft, {SHORT_GAP_BRAKE_IN[0.7]} s to brake."
    assert gap_distance_label(0.7, False) == "67 feet at 65 mph" and gap_distance_label(0.7, True) == "19 m at 100 km/h"

  def test_a_copy_of_the_settings_never_accepts_it(self):
    assert PARAM_SHORT_GAP_ACCEPTED in NEVER_BACKUP & WARNED_KEYS

  def test_all_of_the_warning_is_in_view_on_the_3x(self):
    dialog = WarningDialog(SHORT_GAP_WARNING, SHORT_GAP_WARNING_LONG, "", lambda result: None)
    width, height = 2160 - 2 * RICH_OUTER_MARGIN, 1080 - 2 * RICH_OUTER_MARGIN
    assert dialog._html_renderer.get_total_height(width - 2 * MARGIN) <= height - BUTTON_HEIGHT - MARGIN - 2 * TEXT_PADDING

  def test_3x(self):
    params, layout = Params(), tici_nap.NAPLayout()
    params.put(PARAM_FOLLOW_DISTANCE, 1, block=True)
    layout._refresh_driving_feel()
    stepper = layout._gap_stepper
    with mock.patch.object(gui_app, "push_widget") as push:
      for answer, wanted in ((DialogResult.CANCEL, 1), (DialogResult.CONFIRM, 0)):
        stepper._value = 0  # what a tap on the arrow does
        stepper.callback(0)
        assert read_follow_step(params) == 1 == stepper.get_value()  # shown, not accepted
        push.call_args.args[0]._callback(answer)
        assert read_follow_step(params) == wanted == stepper.get_value()
      push.reset_mock()
      for step in (-1, FOLLOW_DISTANCE_SHORTEST, 1, 5, -2):  # asked once
        stepper.callback(step)
        assert params.get(PARAM_FOLLOW_DISTANCE) == step == read_follow_step(params) and not push.called

  def test_comma_4(self):
    params = Params()
    steps = list(range(FOLLOW_DISTANCE_MAX, FOLLOW_DISTANCE_SHORTEST - 1, -1))
    with mock.patch.object(ui_state, "params", params), mock.patch.object(gui_app, "push_widget") as push:
      button = mici_nap.FollowingGapButton()
      assert button.value == "3.0 s"

      def pick(step):
        push.reset_mock()
        button._click_callback()
        page = push.call_args.args[0]
        push.reset_mock()
        with mock.patch.object(page, "dismiss", lambda callback: callback()):
          item = page._scroller._items[steps.index(step)]
          assert item.text == f"{preap_follow_seconds(step):.1f} s"
          item._click_callback()

      pick(1)
      assert button.value == "2.0 s" and not push.called
      pick(FOLLOW_DISTANCE_SHORTEST)
      warning = push.call_args.args[0]
      assert (warning._warning.text, warning._why.text) == (SHORT_GAP_WARNING, SHORT_GAP_WARNING_WHY)
      assert warning._warning.get_content_height(gui_app.width - 40) <= 82  # all of it fits above the slider
      assert warning._why.get_content_height(gui_app.width - 40) <= 28
      assert read_follow_step(params) == 1 and button.value == "2.0 s"
      warning._slider._on_confirm()
      warning._dismiss_callback()
      assert button.value == "0.7 s" and read_follow_step(params) == FOLLOW_DISTANCE_SHORTEST
      pick(0)
      assert button.value == "1.8 s" and not push.called
