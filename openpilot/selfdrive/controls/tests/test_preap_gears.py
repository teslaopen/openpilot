"""Steering paused in reverse on pre-AP: the plan follows the wheel, so it resumes smoothly."""
import math

from openpilot.cereal import log
from opendbc.car import gen_empty_fingerprint
from opendbc.car.structs import car
from opendbc.car.tesla.interface import CarInterface
import openpilot.cereal.messaging as messaging
from openpilot.common.params import Params


def _controls():
  from openpilot.selfdrive.controls.controlsd import Controls
  CP = CarInterface.get_params("TESLA_MODEL_S_PREAP", gen_empty_fingerprint(), [], False, False, False)
  Params().put("CarParams", CP.to_bytes(), block=True)
  return Controls()


class SM(dict):
  """Just enough of SubMaster for state_control()."""
  def __init__(self, names):
    super().__init__({n: getattr(messaging.new_message(n), n) for n in names if n != 'onroadEvents'})
    self['onroadEvents'] = []
    self.valid = dict.fromkeys(names, False)
    self.seen, self.alive = dict.fromkeys(names, False), dict.fromkeys(names, False)

  def all_checks(self, *_):
    return False


def _step(controls, gear, wheel_deg, curvature, frames, v_ego=10.0):
  sm = controls.sm
  cs = car.CarState.new_message(gearShifter=gear, vEgo=v_ego, steeringAngleDeg=wheel_deg)
  model = log.ModelDataV2.new_message()
  model.action.desiredCurvature = curvature
  sm['carState'], sm['modelV2'] = cs, model
  sm['selfdriveState'] = log.SelfdriveState.new_message(enabled=True, active=True)
  sm['vehicleParameters'] = log.VehicleParameters.new_message(stiffnessFactor=1.0, steerRatio=15.0)
  return [controls.state_control()[0] for _ in range(frames)]


def test_steering_paused_in_reverse_and_resumes_from_the_wheel():
  controls = _controls()
  controls.sm = SM(list(controls.sm.data) if hasattr(controls.sm, 'data') else list(controls.sm))
  for gear in ("park", "neutral", "drive"):
    assert all(c.latActive for c in _step(controls, gear, 0.0, 0.0, 5)), gear
  for gear in ("reverse", "unknown"):
    paused = _step(controls, gear, 40.0, 0.02, 200)
    assert not any(c.latActive for c in paused), gear
    assert math.isclose(paused[-1].actuators.steeringAngleDeg, 40.0, abs_tol=0.5)
    resumed = _step(controls, "drive", 40.0, 0.02, 20)
    assert all(c.latActive for c in resumed)
    angles = [40.0] + [c.actuators.steeringAngleDeg for c in resumed]
    assert max(abs(b - a) for a, b in zip(angles, angles[1:], strict=False)) < 3.0
    assert angles[-1] < 30.0  # on its way to the other side, where the model wants to go


def test_wipes_and_beams_are_passed_on():
  controls = _controls()
  controls.sm = SM(list(controls.sm.data))
  assert str(_step(controls, "drive", 0.0, 0.0, 1)[0].preapBeams) == "none"
  controls.sm['glassState'].wipeCount, controls.sm['glassState'].beams = 5, "clear"
  controls.sm.seen['glassState'] = controls.sm.alive['glassState'] = True
  CC = _step(controls, "drive", 0.0, 0.0, 1)[0]
  assert CC.preapWipeCount == 5 and str(CC.preapBeams) == "clear"
  controls.sm.alive['glassState'] = False  # the camera process died in the dark
  assert str(_step(controls, "drive", 0.0, 0.0, 1)[0].preapBeams) == "dip"
