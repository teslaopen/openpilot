from openpilot.cereal import log
from opendbc.car.structs import car
from openpilot.common.realtime import DT_CTRL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.selfdrived.selfdrived import SelfdriveD

EventName = log.OnroadEvent.EventName


class TestCruiseMismatch(OpenpilotTestCase):
  """Car cruise stays on while openpilot is not engaged"""

  def setUp(self):
    super().setUp()
    CP = car.CarParams.new_message(carFingerprint="FORD_MAVERICK_MK1_5", brand="ford", pcmCruise=True, steerControlType="angle")
    self.sd = SelfdriveD(CP=CP)
    self.sd.initialized = True
    self.frame = 0

  def _alerts(self, seconds, cruise_enabled):
    count = 0
    for _ in range(int(seconds / DT_CTRL)):
      CS = car.CarState.new_message(canValid=True, vEgo=15.)
      CS.cruiseState.enabled = cruise_enabled
      self.sd.sm.frame = self.frame
      self.sd.update_events(CS)
      self.sd.CS_prev = CS
      self.frame += 1
      count += EventName.cruiseMismatch in self.sd.events.names
    return count

  def test_alerts_once_per_cruise_engagement(self):
    assert self._alerts(0.9, True) == 0
    assert self._alerts(20, True) == 1
    # cruise off re-arms the alert, the next engagement alerts once more
    assert self._alerts(1, False) == 0
    assert self._alerts(20, True) == 1
