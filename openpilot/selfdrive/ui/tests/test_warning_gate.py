"""One shared rule for every option's safety warning: when it may be accepted, and when it closes by itself."""
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib import warning_gate
from openpilot.selfdrive.ui.lib.warning_gate import CLOSE_AFTER_S, WarningGate, driving_alert, may_accept, moving_text
from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets import DialogResult

Size, Status = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus


class FakeSM(dict):
  def __init__(self, size=Size.none, status=Status.normal, mph=0.0, age=0.0, seen=True):
    ss = log.SelfdriveState.new_message(alertSize=size, alertStatus=status)
    super().__init__(selfdriveState=ss, carState=SimpleNamespace(vEgoCluster=mph * 0.44704, vEgo=0.0))
    self.seen = dict.fromkeys(self, seen)
    self.recv_time = dict.fromkeys(self, time.monotonic() - age)


class TestWarningGate(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def car(self, on=True, **sm):
    for p in (mock.patch.object(ui_state, "started", on), mock.patch.object(ui_state, "sm", FakeSM(**sm)),
              mock.patch.object(ui_state, "is_metric", False), mock.patch.object(ui_state, "params", Params())):
      p.start()
      self.addCleanup(p.stop)

  def test_one_line_makes_it_parked_only(self):
    assert not warning_gate.PARKED_ONLY  # the owner's choice for the testing phase
    for parked_only, on, allowed in ((False, True, True), (False, False, True), (True, True, False), (True, False, True)):
      self.car(on)
      with self.subTest(parked_only=parked_only, on=on), mock.patch.object(warning_gate, "PARKED_ONLY", parked_only):
        assert may_accept() == allowed
        answer, accepted = [], []
        with mock.patch.object(gui_app, "pop_widget"):
          WarningDialog("a", "b", "no", answer.append)._confirm_button_callback()
        assert answer == [DialogResult.CONFIRM if allowed else DialogResult.CANCEL]
        red = RedWarning(lambda accepted=accepted: accepted.append(1), "a", "b")
        red._slider._on_confirm()
        if red._dismiss_callback:
          red._dismiss_callback()
        assert accepted == ([1] if allowed else [])

  def test_driving_alerts(self):
    for on, sm, alert in (
      (True, {}, False),
      (True, {"size": Size.small}, False),  # a short notice
      (True, {"size": Size.small, "status": Status.userPrompt}, True),
      (True, {"size": Size.mid, "status": Status.critical}, True),
      (True, {"size": Size.full}, True),
      (True, {"age": 6.0}, True),  # selfdrived is gone
      (True, {"seen": False}, False),  # just started
      (False, {"size": Size.full, "status": Status.critical, "age": 60.0}, False),
    ):
      with self.subTest(on=on, **sm):
        self.car(on, **sm)
        assert driving_alert() == alert == WarningGate().must_close()

  def test_untouched_closes_only_while_the_car_is_on(self):
    for on in (True, False):
      self.car(on)
      with mock.patch.object(warning_gate.time, "monotonic") as now, mock.patch.object(warning_gate, "driving_alert", return_value=False):
        now.return_value = 100.0
        gate = WarningGate()
        now.return_value += CLOSE_AFTER_S - 1
        assert not gate.must_close()
        assert not gate.must_close(touching=True)
        now.return_value += CLOSE_AFTER_S - 1
        assert not gate.must_close()
        now.return_value += 2
        assert gate.must_close() == on

  def test_closing_is_declining(self):
    self.car(size=Size.mid, status=Status.critical)
    answer, accepted = [], []
    big = WarningDialog("a", "b", "no", answer.append)
    with mock.patch.object(gui_app, "pop_widget") as pop, mock.patch.object(gui_app, "get_active_widget", return_value=None):
      big._update_state()
      assert not pop.called and not answer  # something else is on top
      gui_app.get_active_widget.return_value = big
      big._update_state()
      assert pop.call_count == 1 and answer == [DialogResult.CANCEL]
    red = RedWarning(lambda: accepted.append(1), "a", "b")
    red._update_state()
    assert red.is_dismissing and red._dismiss_callback is None and not accepted

  def test_speed_stays_visible(self):
    self.car(mph=52.0)
    assert moving_text() == "52 mph"
    self.car(False, mph=52.0)
    assert moving_text() == ""


if __name__ == "__main__":
  unittest.main()
