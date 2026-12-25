import time
from unittest import mock

from openpilot.cereal import log, messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings.nap_setup import SetupAdapter
from openpilot.selfdrive.ui.ui_state import ui_state

Status = log.ExtrinsicsCalibration.Status


class TestSetupReadsTheCar(OpenpilotTestCase):
  def test_guided_setup_reads_what_calibrationd_saved(self):
    """It read a name that no message has any more, and looked the answer up in a way that never finds it:
    the camera was never done learning"""
    for status in ("uncalibrated", "calibrated", "invalid", "recalibrating"):
      msg = messaging.new_message('extrinsicsCalibration')
      msg.extrinsicsCalibration.calStatus = getattr(Status, status)
      Params().put("CalibrationParams", msg.to_bytes(), block=True)
      assert SetupAdapter().snapshot().camera_calibration == status

  def test_nothing_saved_or_damaged(self):
    Params().remove("CalibrationParams")
    assert SetupAdapter().snapshot().camera_calibration == "unknown"
    Params().put("CalibrationParams", b"damaged", block=True)
    assert SetupAdapter().snapshot().camera_calibration == "unknown"

  def test_the_gear_is_the_one_in_the_message(self):
    """The same lookup: every gear was unknown, so setup asked for Park with the car in Park"""
    now = time.monotonic()
    for gear, expected in (("park", "park"), ("drive", "drive"), ("reverse", "reverse"), ("neutral", "neutral"), ("unknown", "unknown"), ("sport", None)):
      msg = messaging.new_message('carState')
      msg.carState.gearShifter = gear
      sm = mock.Mock(seen={"carState": True, "carParams": False}, recv_time={"carState": now, "pandaStates": 0., "carParams": 0.})
      sm.__getitem__ = lambda self, name, m=messaging.log_from_bytes(msg.to_bytes()): getattr(m, name)
      with mock.patch.object(ui_state, "sm", sm):
        assert SetupAdapter().snapshot().gear == expected
