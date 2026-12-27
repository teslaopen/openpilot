"""openpilot's own gas and brake (AlphaLongitudinalEnabled) is switched on per car, not per comma.

The setting stays on the comma, also when it moves here from another car, for example the pre-AP Model S where it means the pedal.
The first start in the AP1 car then would have openpilot do gas and brake without anyone having chosen that for this car.
"""
from opendbc.car.car_helpers import interfaces
from opendbc.car.structs import car
from opendbc.car.tesla.values import TeslaSafetyFlags
from openpilot.common.options import is_ap1
from openpilot.common.swaglog import cloudlog

PARAM_SPEED_CONTROL = "AlphaLongitudinalEnabled"


def was_in_this_car(params, fingerprint: str) -> bool:
  """Did the last start recognize this kind of car? Before that, nobody can have switched it on for it: the switch only shows then."""
  last = params.get("CarParamsPersistent")
  if last is None:
    return False
  try:
    with car.CarParams.from_bytes(last) as CP:
      return CP.carFingerprint == fingerprint
  except Exception:
    return False


def off_after_another_car(params, CI):
  """To be called before this start's CarParams are saved. The interface to go on with: the same one, or one without gas and brake."""
  if not is_ap1(CI.CP) or not CI.CP.openpilotLongitudinalControl or was_in_this_car(params, CI.CP.carFingerprint):
    return CI
  cloudlog.warning("Speed Control was on from another car, off for the first start in this one")
  params.put_bool(PARAM_SPEED_CONTROL, False, block=True)
  CP = CI.CP
  CP.openpilotLongitudinalControl = False
  for config in CP.safetyConfigs:
    config.safetyParam = int(config.safetyParam) & ~int(TeslaSafetyFlags.LONG_CONTROL)
  return interfaces[CP.carFingerprint](CP)
