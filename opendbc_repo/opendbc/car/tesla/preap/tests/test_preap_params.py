"""CarParams must build in every longitudinal mode. Following (stalk ACC) and
the pedal set tuning fields the default mode never touches, so a renamed field
there stops card at startup only once the driver switches the option on."""
import pytest

from opendbc.car import gen_empty_fingerprint
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.values import CAR


@pytest.mark.parametrize("follow, pedal, param", [(False, False, 32), (True, False, 40), (False, True, 33), (True, True, 33)])
def test_car_params_build(monkeypatch, follow, pedal, param):
  monkeypatch.setattr(NAPConf, "follow_lead_enabled", property(lambda self: follow))
  monkeypatch.setattr(NAPConf, "use_pedal", property(lambda self: pedal))
  CP = CarInterface.get_params(CAR.TESLA_MODEL_S_PREAP, gen_empty_fingerprint(), [], False, False, False)
  assert CP.safetyConfigs[0].safetyParam == param
  assert CP.openpilotLongitudinalControl == (follow or pedal)
  assert CP.pcmCruise != (follow or pedal)
  assert len(CP.longitudinalTuning.kiBP) == len(CP.longitudinalTuning.kiV) > 0
  # stalk following must not integrate on top of a set speed; the pedal still does
  if follow or pedal:
    assert any(CP.longitudinalTuning.kiV) == pedal
  CarInterface(CP)


def test_door_sensors_count_by_default(monkeypatch):
  # the safety param bit is what makes both layers ignore the side doors
  from opendbc.car.tesla.preap.nap_params import DEFAULTS, NAPParamKeys
  assert DEFAULTS[NAPParamKeys.IGNORE_DOORS] is False
  for ignore, param in ((False, 40), (True, 56)):
    monkeypatch.setattr(NAPConf, "follow_lead_enabled", property(lambda self: True))
    monkeypatch.setattr(NAPConf, "use_pedal", property(lambda self: False))
    monkeypatch.setattr(NAPConf, "ignore_doors", property(lambda self, x=ignore: x))
    CP = CarInterface.get_params(CAR.TESLA_MODEL_S_PREAP, gen_empty_fingerprint(), [], False, False, False)
    assert CP.safetyConfigs[0].safetyParam == param
