"""One shared rule for every option's safety warning: when it may be accepted, and when it closes by itself."""
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.monitoring.toggle import driver_monitoring_enabled, driver_monitoring_off_acknowledged
from openpilot.selfdrive.ui.lib import warning_gate
from openpilot.selfdrive.ui.lib.warning_gate import CLOSE_AFTER_S, WarningGate, driving_alert, may_accept, moving_text
from openpilot.selfdrive.ui.mici.layouts.settings.driving import DriverMonitoringControl
from openpilot.selfdrive.ui.mici.onroad.driver_state import DriverStateRenderer as MiciDriverState
from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
from openpilot.selfdrive.ui.onroad.driver_state import DriverStateRenderer
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.system.ui.lib.application import MousePos, gui_app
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
        red = RedWarning(lambda: accepted.append(1), "a", "b")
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

  def test_face_icon_opens_the_warning(self):
    for cls, dialog in ((DriverStateRenderer, WarningDialog), (MiciDriverState, RedWarning)):
      params = Params()
      params.put_bool("DriverMonitoringEnabled", True, block=True)
      params.put_bool("DriverMonitoringOffAcknowledged", False, block=True)
      with self.subTest(cls.__module__), mock.patch.object(gui_app, "push_widget") as push, mock.patch.object(gui_app, "pop_widget"), \
           mock.patch.object(cls, "owns_touch", return_value=True), mock.patch.object(ui_state, "driver_monitoring_enabled", True):
        self.car(size=Size.small, status=Status.userPrompt)
        icon = cls()
        icon._handle_mouse_release(MousePos(0, 0))
        assert not push.called  # the alert first
        self.car()
        icon._handle_mouse_release(MousePos(0, 0))
        warning = push.call_args.args[0]
        assert isinstance(warning, dialog)
        assert driver_monitoring_enabled(params) and not driver_monitoring_off_acknowledged(params)
        if dialog is WarningDialog:
          warning._cancel_button_callback()
          assert driver_monitoring_enabled(params)
          warning._confirm_button_callback()
        else:
          assert warning._warning.get_content_height(496) <= 82
          warning._slider._on_confirm()
          warning._dismiss_callback()
        assert not driver_monitoring_enabled(params) and driver_monitoring_off_acknowledged(params) and not ui_state.driver_monitoring_enabled
        with mock.patch.object(warning_gate, "PARKED_ONLY", True):
          params.put_bool("DriverMonitoringEnabled", True, block=True)
          params.put_bool("DriverMonitoringOffAcknowledged", False, block=True)
          icon._handle_mouse_release(MousePos(0, 0))
          assert not isinstance(push.call_args.args[0], dialog) and driver_monitoring_enabled(params)

  def test_comma_4_switch_while_driving(self):
    params = Params()
    params.put_bool("DriverMonitoringEnabled", True, block=True)
    self.car()
    with mock.patch.object(gui_app, "push_widget") as push:
      switch = DriverMonitoringControl()
      switch._handle_mouse_release(MousePos(0, 0))
      warning = push.call_args.args[0]
      assert isinstance(warning, RedWarning) and switch._checked and driver_monitoring_enabled(params)
      warning._slider._on_confirm()
      warning._dismiss_callback()
      assert not switch._checked and not driver_monitoring_enabled(params)


if __name__ == "__main__":
  unittest.main()
