import time
from types import SimpleNamespace
from unittest import mock

from openpilot.cereal import log, messaging
from openpilot.common.options import MAVERICK
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib.side_view import OFF, ON, PAUSED, UNKNOWN
from openpilot.selfdrive.ui.lib.status_line import NO_CAR, status_line_on, status_parts
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app

AlertSize = log.SelfdriveState.AlertSize


class Messages(dict):
  """Fresh messages, as the screen gets them"""
  def __init__(self):
    services = ('carState', 'carControl', 'radarState', 'selfdriveState', 'controlsState')
    super().__init__({s: getattr(messaging.new_message(s), s) for s in services})
    self.recv_time = dict.fromkeys(self, time.monotonic())


class TestStatusLine(OpenpilotTestCase):
  def setup_method(self):
    self.sm = Messages()
    self.patches = [mock.patch.object(ui_state, "sm", self.sm), mock.patch.object(ui_state, "status_line", True),
                    mock.patch.object(ui_state, "is_metric", False),
                    mock.patch.object(ui_state, "CP", SimpleNamespace(carFingerprint=MAVERICK)), mock.patch.object(ui_state, "has_longitudinal_control", False)]
    for p in self.patches:
      p.start()

  def teardown_method(self):
    for p in self.patches:
      p.stop()

  def drive(self, v=20., gap=50., steer=True, cruise=True):
    car, control, lead = self.sm['carState'], self.sm['carControl'], self.sm['radarState'].leadOne
    car.vEgo, car.cruiseState.enabled = v, cruise
    control.latActive = steer
    lead.present, lead.dRel, lead.vLead = gap is not None, gap or 0., v

  def test_what_it_says(self):
    self.drive()
    assert status_parts() == (ON, ON, "2.5 s")
    self.drive(cruise=False)
    assert status_parts()[:2] == (ON, OFF)
    self.drive(steer=False, gap=None)
    assert status_parts() == (OFF, ON, NO_CAR)
    self.drive(v=.5, gap=6.)
    assert status_parts() == (ON, ON, "20 ft")  # seconds say nothing now
    self.sm['carState'].gasPressed = True
    assert status_parts()[1] == PAUSED

  def test_openpilot_speed_control(self):
    self.drive()
    with mock.patch.object(ui_state, "has_longitudinal_control", True):
      assert status_parts()[1] == OFF
      self.sm['carControl'].longActive = True
      assert status_parts()[1] == ON
      self.sm['carControl'].longActive, self.sm['carControl'].cruiseControl.override = False, True
      assert status_parts()[1] == PAUSED

  def test_a_silent_message_is_unknown(self):
    self.drive()
    for silent, expected in (('carState', (ON, UNKNOWN, UNKNOWN)), ('carControl', (UNKNOWN, UNKNOWN, "2.5 s")), ('radarState', (ON, ON, UNKNOWN))):
      self.sm.recv_time = dict.fromkeys(self.sm, time.monotonic()) | {silent: time.monotonic() - 2.}
      assert status_parts() == expected

  def test_where_it_shows(self):
    assert status_line_on()
    self.sm['selfdriveState'].alertSize = AlertSize.full
    assert not status_line_on()
    self.sm['selfdriveState'].alertSize = AlertSize.mid
    assert status_line_on()
    for CP in (None, SimpleNamespace(carFingerprint="TESLA_MODEL_S_PREAP")):
      with mock.patch.object(ui_state, "CP", CP):
        assert not status_line_on()
    with mock.patch.object(ui_state, "status_line", False):
      assert not status_line_on()

  def test_it_stays_clear_of_the_controls(self):
    import raylib_nb as rl
    from openpilot.selfdrive.ui.mici.onroad.status_line import LEFT, RIGHT, MiciStatusLineView
    from openpilot.selfdrive.ui.onroad.lane_position import MARGIN_RIGHT, WIDTH
    from openpilot.selfdrive.ui.onroad import status_line as big_line
    from openpilot.selfdrive.ui.onroad.status_line import StatusLineView
    gui_app.init_window("status line", fps=60)
    boxes = []
    longest = (UNKNOWN, PAUSED, "99.0 s")
    for view, content in ((StatusLineView(), rl.Rectangle(30, 30, 2100, 1020)), (MiciStatusLineView(), rl.Rectangle(72, 0, 464, 240))):
      with mock.patch.object(big_line, "status_parts", return_value=longest), \
           mock.patch.object(view, "place", side_effect=lambda c, w, place=view.place: boxes.append(place(c, w)) or boxes[-1]):
        view._render(content)
    big, small = boxes
    assert 262 < big.x and big.x + big.width < 30 + 2100 - MARGIN_RIGHT - WIDTH
    assert small.x == 72 + LEFT and small.x + small.width <= 536 - RIGHT
