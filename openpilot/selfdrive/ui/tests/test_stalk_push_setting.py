"""The full stalk push: its setting and warnings on both screens, and what the driving screen says."""
import unittest
from unittest import mock

import raylib_nb as rl

from opendbc.car.structs import car
from opendbc.car.tesla.preap.nap_params import (NAPParamKeys, STALK_PUSH_CHOICES, STALK_PUSH_FREE, STALK_PUSH_OFF, STALK_PUSH_ONE,
                                                read_stalk_push, save_stalk_push)
from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.selfdrived.events import ET, EVENTS
from openpilot.selfdrive.ui.layouts.settings import nap as tici_nap
from openpilot.selfdrive.ui.layouts.settings.nap_content import STALK_PUSH_TEXT, STALK_PUSH_WARNING_WHY, stalk_push_warning
from openpilot.selfdrive.ui.lib.car_set_speed import stalk_push_note
from openpilot.selfdrive.ui.lib.settings_backup import NEVER_BACKUP, WARNED_KEYS
from openpilot.selfdrive.ui.mici.layouts.settings import nap as mici_nap
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets import DialogResult

EXPERIMENTAL = [x for x in STALK_PUSH_CHOICES if x not in STALK_PUSH_FREE]
CP = car.CarParams.new_message(carFingerprint="TESLA_MODEL_S_PREAP", brand="tesla", openpilotLongitudinalControl=True)


class TestStalkPushSetting(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_choices_and_words(self):
    assert set(STALK_PUSH_TEXT) == set(STALK_PUSH_CHOICES) and next(iter(STALK_PUSH_TEXT)) == STALK_PUSH_ONE
    for choice in STALK_PUSH_CHOICES:
      assert stalk_push_warning(choice).startswith("Experimental.") == (choice not in STALK_PUSH_FREE)
    params = Params()
    assert read_stalk_push(params) == STALK_PUSH_ONE
    for choice in EXPERIMENTAL:                                 # written, copied or restored without its warning
      params.put(NAPParamKeys.STALK_PUSH, choice, block=True)
      assert read_stalk_push(params) == STALK_PUSH_ONE
    assert {NAPParamKeys.STALK_PUSH, NAPParamKeys.STALK_PUSH_ACCEPTED} <= NEVER_BACKUP & WARNED_KEYS

  def test_3x(self):
    params, layout = Params(), tici_nap.NAPLayout()
    with mock.patch.object(gui_app, "push_widget") as push, mock.patch.object(gui_app, "pop_widget"):
      def pick(choice, result=DialogResult.CONFIRM):
        push.reset_mock()
        layout._on_stalk_push()
        dialog = push.call_args.args[0]
        assert dialog.current.startswith(STALK_PUSH_TEXT[read_stalk_push(params)][0])
        push.reset_mock()
        dialog._on_option_clicked(next(x for x in dialog.options if x.startswith(STALK_PUSH_TEXT[choice][0])))
        dialog._set_result(result)

      for before in STALK_PUSH_FREE:
        for choice in EXPERIMENTAL:
          for answer, wanted in ((DialogResult.CANCEL, before), (DialogResult.CONFIRM, choice)):
            save_stalk_push(params, before)
            pick(choice)
            assert read_stalk_push(params) == before            # shown, not accepted
            push.call_args.args[0]._callback(answer)
            assert read_stalk_push(params) == wanted
          pick(before)                                          # no warning on the way back
          assert read_stalk_push(params) == before and not push.called
      pick(STALK_PUSH_OFF, DialogResult.CANCEL)
      assert read_stalk_push(params) == STALK_PUSH_ONE

  def test_comma_4(self):
    params = Params()
    with mock.patch.object(ui_state, "params", params), mock.patch.object(gui_app, "push_widget") as push:
      button = mici_nap.StalkPushButton()

      def pick(choice):
        push.reset_mock()
        button._click_callback()
        page = push.call_args.args[0]
        push.reset_mock()
        with mock.patch.object(page, "dismiss", lambda callback: callback()):
          page._scroller._items[list(STALK_PUSH_TEXT).index(choice)]._click_callback()

      for choice in EXPERIMENTAL:
        pick(choice)
        warning = push.call_args.args[0]
        assert (warning._warning.text, warning._why.text) == (stalk_push_warning(choice), STALK_PUSH_WARNING_WHY)
        assert warning._warning.get_content_height(gui_app.width - 40) <= 82  # all of it fits above the slider
        assert warning._why.get_content_height(gui_app.width - 40) <= 28
        assert read_stalk_push(params) == STALK_PUSH_ONE and button.value == "only 1 mph"
        warning._slider._on_confirm()
        warning._dismiss_callback()
        assert read_stalk_push(params) == choice and button.value == STALK_PUSH_TEXT[choice][0].lower()
        pick(STALK_PUSH_ONE)
        assert read_stalk_push(params) == STALK_PUSH_ONE and not push.called

  def test_what_the_driving_screen_says(self):
    alert = EVENTS[log.OnroadEvent.EventName.preapStalkPushed][ET.WARNING]
    texts = set()
    for shown in car.CarState.PreapStalkPush.Shown.schema.enumerants:
      cs = car.CarState.new_message(preapDriverMaxSpeed=43 * CV.MPH_TO_MS)
      cs.preapStalkPush.shown = shown
      cs.preapStalkPush.gap = 3
      cs.preapStalkPush.earlierMax = 60 * CV.MPH_TO_MS
      for metric in (False, True):
        a = alert(CP, cs, None, metric, 0, None)
        assert a.alert_text_2 == "" and a.priority == 0 and len(a.alert_text_1) <= 34
        assert not metric or "mph" not in a.alert_text_1
      texts.add(alert(CP, cs, None, False, 0, None).alert_text_1)
    assert "One Step Up, MAX 43" in texts and "Slowing, Let Go To Hold The Speed" in texts
    assert "Holding 43 mph, Push Up For 60" in texts

  def test_note_in_the_max_box(self):
    cs = car.CarState.new_message(preapDriverMaxSpeed=43 * CV.MPH_TO_MS)
    assert stalk_push_note(CP, cs, False) is None
    cs.preapStalkPush.earlierMax = 60 * CV.MPH_TO_MS
    assert stalk_push_note(CP, cs, False) == "was 60" and stalk_push_note(CP, cs, True) == "was 97"
    cs.preapStalkPush.calm = True
    assert stalk_push_note(CP, cs, False) == "calm traffic"
    cs.preapDriverMaxSpeed = 0
    assert stalk_push_note(CP, cs, False) is None and stalk_push_note(None, cs, False) is None

  def test_calm_traffic_switches_the_other_one_off(self):
    from openpilot.selfdrive.ui.lib.live_tune import LiveTune
    from openpilot.selfdrive.ui.mici.onroad.quick_pages import QuickPages
    from openpilot.selfdrive.ui.onroad.quick_controls import QuickControlsPanel
    params = Params()
    for big in (True, False):
      cs = car.CarState.new_message()
      with mock.patch.object(ui_state, "params", params), mock.patch.dict(ui_state.sm.data, {"carState": cs}):
        panel = QuickControlsPanel(LiveTune(params), lambda: None) if big else QuickPages(lambda: None)
        controls, frame = (panel._controls, panel._update_state) if big else (panel.controls, panel.controls.see_calm_traffic)
        controls.set_traffic(True)
        frame()
        assert controls.traffic
        cs.preapStalkPush.calm = True
        frame()
        assert not controls.traffic
        controls.set_traffic(True)
        frame()
        assert controls.traffic                                 # switched on again by hand, and then calm traffic ends
        controls.set_traffic(False)


if __name__ == "__main__":
  unittest.main()
