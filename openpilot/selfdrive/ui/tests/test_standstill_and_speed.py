from types import SimpleNamespace
from unittest import mock

from openpilot.cereal import log, messaging
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib.standstill import StandstillTimer
from openpilot.selfdrive.ui.mici.onroad.hud_renderer import HudRenderer as Mici
from openpilot.selfdrive.ui.mici.onroad.own_speed import OwnSpeed
from openpilot.selfdrive.ui.onroad.hud_renderer import HudRenderer as Tici
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app

AlertSize = log.SelfdriveState.AlertSize


class TestStandstillTimer(OpenpilotTestCase):
  def test_counts_from_the_stop(self):
    t = StandstillTimer()
    shown = {}
    for i in range(40000):
      now = i / 10
      t.update(now, True, 0.0, True)
      shown[now] = t.text(now)
    assert shown[0.0] is None and shown[2.9] is None
    assert [shown[s] for s in (3.0, 59.9, 60.0, 754.0, 3605.0)] == ["0:03", "0:59", "1:00", "12:34", "1:00:05"]

  def test_moving_or_unknown_starts_it_anew(self):
    for known, v, standstill in ((False, 0.0, True), (True, 1.0, True), (True, 0.0, False), (True, float('nan'), True)):
      t = StandstillTimer()
      t.update(0.0, True, 0.0, True)
      assert t.text(10.0) == "0:10"
      t.update(10.0, known, v, standstill)
      assert t.text(20.0) is None
      t.update(20.0, True, 0.0, True)
      assert t.text(22.0) is None and t.text(24.0) == "0:04"


class TestOldNumbers(OpenpilotTestCase):
  """What the screens show when the car's messages stop, and how long the car stands."""
  def setup_method(self):
    gui_app.init_window("numbers", fps=60)
    car_state = messaging.new_message('carState').carState
    car_state.vEgo = car_state.vEgoCluster = 20.0
    car_state.vCruiseCluster = 100.0
    ss = messaging.new_message('selfdriveState').selfdriveState
    ss.enabled = True
    self.now = 100.0
    self.sm = mock.MagicMock()
    self.data = {'carState': car_state, 'selfdriveState': ss}
    self.data['longitudinalPlan'] = messaging.new_message('longitudinalPlan').longitudinalPlan
    self.sm.__getitem__.side_effect = self.data.__getitem__
    self.sm.recv_time = {'carState': self.now, 'selfdriveState': self.now}
    self.sm.recv_time['longitudinalPlan'] = self.now
    self.patches = [mock.patch.object(ui_state, "sm", self.sm), mock.patch.object(ui_state, "CP", SimpleNamespace(carFingerprint="", brand="")),
                    mock.patch.object(type(ui_state), "received_since_started", return_value=True), mock.patch.object(ui_state, "standstill_timer", False),
                    mock.patch("time.monotonic", lambda: self.now), mock.patch.object(ui_state, "is_metric", False)]
    for p in self.patches:
      p.start()

  def teardown_method(self):
    for p in self.patches:
      p.stop()

  def test_a_dash_after_a_second(self):
    for hud in (Tici(), Mici()):
      self.sm.recv_time['carState'] = self.now
      hud._update_state()
      assert hud.speed_known and hud.is_cruise_set and round(hud.speed) == 45
      self.now += 0.9
      hud._update_state()
      assert hud.speed_known and hud.is_cruise_set
      self.now += 0.2
      hud._update_state()
      assert not hud.speed_known and not hud.is_cruise_set
      if isinstance(hud, Tici):
        assert hud.speed_lines() == ("—", "mph")
      else:
        assert OwnSpeed(hud).lines() == ("—", "mph")
      self.now += 1

  def test_the_timer_takes_the_place_of_the_zero(self):
    cs = self.data['carState']
    cs.vEgo, cs.vEgoCluster, cs.standstill = 0.0, 0.0, True
    for hud in (Tici(), Mici()):
      for chosen in (False, True):
        ui_state.standstill_timer = chosen
        for _ in range(100):
          self.now += 0.1
          self.sm.recv_time['carState'] = self.now
          hud._update_state()
        lines = hud.speed_lines() if isinstance(hud, Tici) else OwnSpeed(hud).lines()
        assert lines == (("0:19", "standing") if chosen else ("0", "mph")), lines
      ui_state.standstill_timer = False

  def test_comma_4_shows_it_only_when_chosen_and_never_with_an_alert(self):
    hud = SimpleNamespace(standing=None, speed_known=True, speed=45.0)
    view = OwnSpeed(hud)
    with mock.patch.object(ui_state, "own_speed", False):
      assert not view.is_visible
      hud.standing = "0:05"
      assert view.is_visible
      hud.standing = None
      ui_state.own_speed = True
      assert view.is_visible
      for size in (AlertSize.small, AlertSize.mid, AlertSize.full):
        self.data['selfdriveState'].alertSize = size
        assert not view.is_visible
      self.data['selfdriveState'].alertSize = AlertSize.none
      with mock.patch.object(ui_state, "developer_hud", True):  # that corner is taken
        assert not view.is_visible
