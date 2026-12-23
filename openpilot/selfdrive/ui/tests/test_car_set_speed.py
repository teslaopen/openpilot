"""The car's own cruise speed next to MAX: only where the two can rightly differ."""
from types import SimpleNamespace

import pytest

from openpilot.common.constants import CV
from openpilot.selfdrive.ui.lib.car_set_speed import car_set_speed


def state(car, driver, **kw):
  fields = {"pedalLongActive": False, "preapCruiseDropped": False, "teslaCCNotArmed": False, "preapCruiseReturn": "none"} | kw
  return SimpleNamespace(preapDriverMaxSpeed=driver * CV.MPH_TO_MS, cruiseState=SimpleNamespace(speed=car * CV.MPH_TO_MS), **fields)


def CP(name="TESLA_MODEL_S_PREAP", long_control=True):
  return SimpleNamespace(carFingerprint=name, openpilotLongitudinalControl=long_control)


def test_shown_only_when_different():
  assert car_set_speed(CP(), state(68, 75), False) == 68
  assert car_set_speed(CP(), state(75, 75), False) is None
  assert car_set_speed(CP(), state(68, 75), True) == 109  # km/h


@pytest.mark.parametrize("params, car_state", [
  (None, state(68, 75)),
  (CP("TESLA_MODEL_3"), state(68, 75)),
  (CP(long_control=False), state(68, 75)),
  (CP(), state(68, 0)),
  (CP(), state(0, 75)),
  (CP(), state(68, 75, preapCruiseDropped=True)),  # cruise is off
  (CP(), state(68, 75, teslaCCNotArmed=True)),
  (CP(), state(45, 75, preapCruiseReturn="waiting")),
  (CP(), state(68, 75, pedalLongActive=True)),
])
def test_hidden_everywhere_else(params, car_state):
  assert car_set_speed(params, car_state, False) is None
