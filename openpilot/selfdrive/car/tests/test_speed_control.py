"""openpilot's gas and brake never comes along from another car."""
from opendbc.car import gen_empty_fingerprint
from opendbc.car.car_helpers import interfaces
from opendbc.car.mock.values import CAR as MOCK
from opendbc.car.tesla.values import CAR as TESLA, TeslaSafetyFlags
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.car.speed_control import PARAM_SPEED_CONTROL, off_after_another_car


def interface(fingerprint, on):
  CP = interfaces[fingerprint].get_params(fingerprint, gen_empty_fingerprint(), [], on, False, docs=False)
  return interfaces[fingerprint](CP)


class TestSpeedControl(OpenpilotTestCase):
  def start(self, last, on=True, fingerprint=TESLA.TESLA_MODEL_S_HW1):
    params = Params()
    params.put_bool(PARAM_SPEED_CONTROL, on, block=True)
    if last is None:
      params.remove("CarParamsPersistent")
    else:
      params.put("CarParamsPersistent", last if isinstance(last, bytes) else interface(last, False).CP.to_bytes(), block=True)
    return off_after_another_car(params, interface(fingerprint, on)), params.get_bool(PARAM_SPEED_CONTROL)

  def test_off_at_the_first_start_in_this_car(self):
    for last in (None, TESLA.TESLA_MODEL_3, MOCK.MOCK, b"\x01damaged"):
      CI, setting = self.start(last)
      assert not setting and not CI.CP.openpilotLongitudinalControl, last
      assert CI.CP.safetyConfigs[0].safetyParam == TeslaSafetyFlags.HW1
      assert not CI.CC.CP.openpilotLongitudinalControl

  def test_stays_on_once_chosen_here(self):
    CI, setting = self.start(TESLA.TESLA_MODEL_S_HW1)
    assert setting and CI.CP.openpilotLongitudinalControl
    assert CI.CP.safetyConfigs[0].safetyParam == TeslaSafetyFlags.HW1 | TeslaSafetyFlags.LONG_CONTROL

  def test_off_and_other_cars_are_left_alone(self):
    CI, setting = self.start(TESLA.TESLA_MODEL_3, on=False)
    assert not setting and not CI.CP.openpilotLongitudinalControl
    CI, setting = self.start(None, fingerprint=TESLA.TESLA_MODEL_Y)
    assert setting and CI.CP.openpilotLongitudinalControl
