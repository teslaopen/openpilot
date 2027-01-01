"""2025-26 Ford Maverick: recognized by its VIN, steers with 16 byte messages, its own cruise does gas and brake."""
import unittest

from opendbc.can import CANPacker
from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.can_definitions import CanData
from opendbc.car.car_helpers import interfaces
from opendbc.car.ford.fingerprints import FW_VERSIONS
from opendbc.car.ford.values import CAR, FordFlags, FordSafetyFlags, is_tron_maverick_vin, match_fw_to_car_fuzzy
from opendbc.car.fw_versions import match_fw_to_car
from opendbc.car.structs import CarParams
from opendbc.safety.tests.libsafety import libsafety_py

MAVERICK = CAR.FORD_MAVERICK_MK1_5
LKA, STEER = 0x3CA, 0x3D6
DBC = "ford_lincoln_base_pt_tron_generated"


def vin(year: str, line: str = "TW8") -> str:
  return f"3FT{line}H30{year}RA00001"


def params(steer_length: int | None = 16, alpha_long: bool = False, is_release: bool = False) -> CarParams:
  fingerprint = gen_empty_fingerprint()
  fingerprint[0].update({0x5A: 16, 0x3A6: 16, 0x3A7: 16})
  if steer_length is not None:
    fingerprint[2][STEER] = steer_length
  return interfaces[MAVERICK].get_params(MAVERICK, fingerprint, [], alpha_long, is_release, docs=False)


class TestMaverick2025(unittest.TestCase):
  def test_vin(self):
    for year in "ST":
      assert is_tron_maverick_vin(vin(year))
      assert match_fw_to_car_fuzzy({}, vin(year), FW_VERSIONS) == {MAVERICK}
      assert match_fw_to_car([], vin(year)) == (False, {MAVERICK})
    for other in [vin(y) for y in "NPR"] + [vin("S", "CR9"), "0" * 17, "", "1" + vin("S")[1:]]:
      assert not is_tron_maverick_vin(other)
      assert MAVERICK not in match_fw_to_car([], other)[1]

  def test_steering_only(self):
    for alpha_long in (False, True):
      CP = params(alpha_long=alpha_long)
      assert CP.flags & FordFlags.TRON and CP.flags & FordFlags.CANFD and CP.flags & FordFlags.HAS_BSM
      assert CP.safetyConfigs[-1].safetyParam == FordSafetyFlags.CANFD | FordSafetyFlags.TRON
      assert CP.pcmCruise and not CP.openpilotLongitudinalControl and not CP.alphaLongitudinalAvailable and not CP.dashcamOnly

  def test_does_not_steer_another_truck(self):
    # no camera, or the 8 byte messages of a 2022-24 truck or another Ford
    for length in (None, 8):
      CP = params(steer_length=length)
      assert CP.dashcamOnly and not CP.safetyConfigs[-1].safetyParam & FordSafetyFlags.TRON

  def test_every_sent_message_passes_the_panda(self):
    CP = params()
    CI = interfaces[MAVERICK](CP)
    packer = CANPacker(DBC)
    safety = libsafety_py.libsafety
    safety.set_safety_hooks(CP.safetyConfigs[-1].safetyModel.raw, CP.safetyConfigs[-1].safetyParam)
    safety.init_tests()

    def truck(speed_kph, counter):
      brakes = {"Veh_V_ActlBrk": speed_kph, "VehVActlBrk_D_Qf": 3, "VehVActlBrk_No_Cnt": counter % 16}
      return [packer.make_can_msg("BrakeSysFeatures", 0, brakes),
              packer.make_can_msg("EngVehicleSpThrottle2", 0, {"Veh_V_ActlEng": speed_kph, "VehVActlEng_D_Qf": 3}),
              packer.make_can_msg("Yaw_Data_FD1", 0, {"VehYaw_W_Actl": 0, "VehYawWActl_D_Qf": 3, "VehRollYaw_No_Cnt": counter % 256}),
              packer.make_can_msg("EngBrakeData", 0, {"CcStat_D_Actl": 5, "BpedDrvAppl_D_Actl": 1}),
              packer.make_can_msg("DesiredTorqBrk", 0, {"VehStop_D_Stat": 0})]

    sent = {}
    for frame in range(300):
      safety.set_timer(frame * 10000)
      if frame % 2 == 0:
        messages = truck(80., frame // 2)
        for address, dat, bus in messages:
          assert safety.safety_rx_hook(libsafety_py.make_CANPacket(address, bus, dat)), hex(address)
        CS = CI.update([(frame * 10_000_000 + 1, [CanData(*m) for m in messages])])
      safety.set_controls_allowed(True)

      CC = structs.CarControl()
      CC.enabled = CC.latActive = frame > 50
      CC.actuators.curvature = min(max(frame - 50, 0) * 1e-5, 1e-3)
      _, can_sends = CI.apply(CC.as_reader(), frame * 10_000_000)
      for address, dat, bus in can_sends:
        sent.setdefault((address, bus), []).append(dat)
        assert safety.safety_tx_hook(libsafety_py.make_CANPacket(address, bus, dat)), (frame, hex(address), dat.hex())

    assert abs(CS.vEgoRaw - 80 / 3.6) < 0.1 and CS.cruiseState.enabled and CS.cruiseState.available
    assert set(sent) == {(LKA, 0), (STEER, 0)}  # nothing for gas and brake, nothing on the dash
    for messages in sent.values():
      assert all(len(dat) == 16 and not any(dat[8:]) for dat in messages)
    assert any(dat[:8] != sent[(STEER, 0)][0][:8] for dat in sent[(STEER, 0)])


if __name__ == "__main__":
  unittest.main()
