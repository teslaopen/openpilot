"""The car's own cruise set speed, for pre-AP Teslas that follow by tapping it.

MAX is the speed the driver chose. Behind slower traffic openpilot taps the
car's cruise below it, and then the car's cluster and MAX rightly differ.
Showing both keeps that from looking like a missed stalk move.
"""
from openpilot.common.constants import CV


def car_set_speed(CP, car_state, is_metric: bool) -> int | None:
  """The set speed on the car's cluster when it differs from MAX, else None."""
  if CP is None or CP.carFingerprint != "TESLA_MODEL_S_PREAP" or not CP.openpilotLongitudinalControl:
    return None
  if car_state.preapDriverMaxSpeed <= 0 or car_state.cruiseState.speed < 1 or car_state.pedalLongActive:
    return None
  cruise_waits = str(car_state.preapCruiseReturn) in ("waiting", "ready", "slowingStop", "slowingLead")
  if car_state.preapCruiseDropped or car_state.teslaCCNotArmed or cruise_waits:  # cruise is off
    return None
  to_units = CV.MS_TO_KPH if is_metric else CV.MS_TO_MPH
  car, driver = round(car_state.cruiseState.speed * to_units), round(car_state.preapDriverMaxSpeed * to_units)
  return car if car != driver else None
