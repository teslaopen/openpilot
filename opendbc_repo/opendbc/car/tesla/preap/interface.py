import numpy as np

from opendbc.car import get_safety_config, structs
from opendbc.car.carlog import carlog
from opendbc.car.interfaces import ACCEL_MIN
from opendbc.car.tesla.preap.nap_conf import nap_conf

# Safety param flags matching tesla_preap.h. Pre-AP uses the stock
# SafetyModel.tesla with flag 32 selecting the pre-AP hooks, so no new
# SafetyModel enum value is needed in openpilot's cereal.
TESLA_FLAG_PREAP = 32
PREAP_FLAG_ENABLE_PEDAL = 1
PREAP_FLAG_RADAR_EMULATION = 2
PREAP_FLAG_RADAR_BEHIND_NOSECONE = 4
PREAP_FLAG_STALK_ACC = 8
# 16 was the "ignore door sensors" opt-in; do not reuse
PREAP_FLAG_AUTO_WIPE = 64
PREAP_FLAG_AUTO_BEAM = 128
PREAP_STALK_PUSH_SHIFT = 8  # bits 8 to 11: the NAPStalkPush setting
PREAP_FLAG_DIAGNOSTIC_TX = 4096  # bit 12: parked diagnostic commands, owner-directed 2026-12-29
from opendbc.car.tesla.preap.constants import (
  ACCEL_PREAP_BP, ACCEL_PREAP_PROFILES,
  PEDAL_LONG_K_BP, PEDAL_LONG_KI_V,
)

try:
  from openpilot.common.params import Params as _Params
  _params = _Params()
except ImportError:
  _params = None


def is_stalk_following(CP):
  """Following by stepping stock cruise's set speed (no pedal)."""
  return len(CP.safetyConfigs) > 0 and bool(CP.safetyConfigs[0].safetyParam & PREAP_FLAG_STALK_ACC)


def stalk_push_choice(CP):
  """The setting as the panda has it since the car was turned on."""
  return (CP.safetyConfigs[0].safetyParam >> PREAP_STALK_PUSH_SHIFT) & 15 if is_stalk_following(CP) else 0


def get_preap_accel_limits(current_speed, CP=None):
  personality = 1
  if _params is not None:
    try:
      personality = int(_params.get("LongitudinalPersonality", return_default=True))
    except (TypeError, ValueError):
      pass
  profile = ACCEL_PREAP_PROFILES.get(personality, ACCEL_PREAP_PROFILES[1])
  a_max = float(np.interp(current_speed, ACCEL_PREAP_BP, profile))
  # Stalk following never sends an acceleration to the car. Clipping the request
  # at the pedal's -1.5 only hid how hard the planner wanted to slow, so regen
  # alone looked like enough and the brake-now alert went quiet.
  a_min = ACCEL_MIN if CP is not None and is_stalk_following(CP) else -1.5
  return a_min, a_max


def get_preap_params(ret, fingerprint):
  # Build safety param flags for the standalone Pre-AP safety mode
  flags = TESLA_FLAG_PREAP
  use_pedal = nap_conf.use_pedal
  # Stalk-emulated ACC: no pedal, driver opted in. Pedal takes precedence.
  stalk_acc = (not use_pedal) and nap_conf.follow_lead_enabled
  radar_enabled = nap_conf.radar_enabled
  radar_behind_nosecone = nap_conf.radar_behind_nosecone
  carlog.info("Pre-AP fingerprint: use_pedal=%s stalk_acc=%s radar_enabled=%s behind_nosecone=%s",
              use_pedal, stalk_acc, radar_enabled, radar_behind_nosecone)

  if use_pedal:
    flags |= PREAP_FLAG_ENABLE_PEDAL
  if radar_enabled:
    flags |= PREAP_FLAG_RADAR_EMULATION
  if radar_behind_nosecone:
    flags |= PREAP_FLAG_RADAR_BEHIND_NOSECONE
  if stalk_acc:
    flags |= PREAP_FLAG_STALK_ACC
    flags |= nap_conf.stalk_push << PREAP_STALK_PUSH_SHIFT
  if nap_conf.auto_wipers:
    flags |= PREAP_FLAG_AUTO_WIPE
  if nap_conf.auto_beams:
    flags |= PREAP_FLAG_AUTO_BEAM
  if nap_conf.diagnostic_commands:
    flags |= PREAP_FLAG_DIAGNOSTIC_TX

  ret.safetyConfigs = [
    get_safety_config(structs.CarParams.SafetyModel.tesla, int(flags)),
  ]
  ret.radarUnavailable = not radar_enabled
  ret.steerControlType = structs.CarParams.SteerControlType.angle
  # Longitudinal paths, mutually exclusive:
  # - Pedal installed: planner accel -> GAS_COMMAND.
  # - No pedal + follow-lead opt-in: planner accel -> stalk up/down steps
  #   that move the stock cruise set speed (stalk_acc.py). The planner's
  #   vCruise is the driver-set maximum; stock cruise does the holding.
  # - Otherwise stock dumb cruise holds speed and planner output is unused.
  ret.openpilotLongitudinalControl = use_pedal or stalk_acc
  ret.pcmCruise = not (use_pedal or stalk_acc)

  if use_pedal or stalk_acc:
    # kpBP/kpV moved to the deprecated arm and LongControl always runs with
    # kp = 0, which is what PEDAL_LONG_KP_V was. Setting them here raised and
    # stopped card from starting whenever following or a pedal was enabled.
    ret.longitudinalTuning.kiBP = PEDAL_LONG_K_BP
    # Stalk following moves a set speed, which already integrates. Integrating
    # on top wound up while cruise lagged: the car was asked for -1.1 m/s^2 when
    # the planner wanted -0.5, and it was slow to speed up again.
    ret.longitudinalTuning.kiV = PEDAL_LONG_KI_V if use_pedal else [0.0] * len(PEDAL_LONG_KI_V)
    # kf=1.0 feedforward: a_target passes through 1:1 to pedal mapping.
    # In 1.0 LongitudinalPIDTuning is a union; kf lives in the deprecated arm.
    ret.longitudinalTuning.deprecated.kf = 1.0
    ret.longitudinalActuatorDelay = 0.4

  # Legacy Model S steering and physical params
  ret.steerLimitTimer = 0.4
  ret.steerActuatorDelay = 0.1
  ret.steerAtStandstill = True
  ret.alphaLongitudinalAvailable = False
  # vEgoStopping/vEgoStarting/stoppingDecelRate were removed from CarParams
  # in 1.0; planner stopping behavior uses its defaults. Pre-AP cannot brake
  # to a stop in any mode (pedal regen / stock cruise only).

  # Pre-AP Model S is physically the same platform as HW1/HW2/HW3 Model S.
  # Wheelbase/steerRatio come from CarSpecs in values.py (2.960 / 15.0);
  # 1.0 vehicle model is mass-normalized, so there is no mass to set here.
  ret.centerToFront = ret.wheelbase * 0.5

  return ret
