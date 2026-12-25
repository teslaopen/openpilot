"""The car's own cruise set speed, for pre-AP Teslas that follow by tapping it.

MAX is the speed the driver chose. Behind slower traffic openpilot taps the
car's cruise below it, and then the car's cluster and MAX rightly differ.
Showing both keeps that from looking like a missed stalk move.
"""
import time

from openpilot.common.constants import CV

PLAN_MAX_AGE_S = 0.5
WHY = {"traffic": "traffic", "curve": "curve", "limit": "limit", "stop": "stop", "model": "model"}  # longitudinalPlan.preapSlower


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


def why_slower(sm) -> str:
  """What holds the car back, "" for nothing, a silent planner or NAPWhySlower off."""
  fresh = 0 <= time.monotonic() - sm.recv_time['longitudinalPlan'] <= PLAN_MAX_AGE_S
  return WHY.get(str(sm['longitudinalPlan'].preapSlower), "") if fresh else ""


def car_set_text(sm, speed: int, tr) -> str:
  """"car set 56", or with the reason "56: curve"."""
  why = why_slower(sm)
  return f"{speed}: {tr(why)}" if why else f"{tr('car set')} {speed}"


def stalk_push_note(CP, car_state, is_metric: bool) -> str | None:
  """What an experimental full stalk push left on: shown in place of the car's set speed. None as long as there is nothing."""
  if CP is None or CP.carFingerprint != "TESLA_MODEL_S_PREAP" or car_state.preapDriverMaxSpeed <= 0:
    return None
  if car_state.preapStalkPush.calm:
    return "calm traffic"
  if car_state.preapStalkPush.earlierMax > 0:
    return f"was {car_state.preapStalkPush.earlierMax * (CV.MS_TO_KPH if is_metric else CV.MS_TO_MPH):.0f}"
  return None
