"""What openpilot may do in each gear on a pre-AP car.

Steering stays engaged in every gear. In reverse, and while the gear is not
known, it is only paused: no steering command goes out, because the model looks
forward and turning the wheel for it is wrong going backwards. The panda blocks
the same commands (tesla_preap.h). Cruise and the pedal only work in Drive.
"""
from opendbc.car import structs

GearShifter = structs.CarState.GearShifter
KNOWN_GEARS = (GearShifter.park, GearShifter.reverse, GearShifter.neutral, GearShifter.drive)


def gear_is_known(gear) -> bool:
  return gear in KNOWN_GEARS


def steering_paused(gear) -> bool:
  return gear == GearShifter.reverse or not gear_is_known(gear)
