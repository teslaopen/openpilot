"""After a refusal the stalk's own state stays on, so the next pull is no rising edge. With NAPPullAnswer it counts anyway."""
from unittest.mock import PropertyMock, patch

import pytest

from opendbc.car.structs import car
from openpilot.selfdrive.car.tests.test_car_specific_tesla_preap import NAP_CONF_PATH, NAP_USE_PEDAL_PATH, _make_cp, _make_cs
from openpilot.selfdrive.car.car_events import CarEvents as CarSpecificEvents
from openpilot.cereal import log

EventName = log.OnroadEvent.EventName
ButtonType = car.CarState.ButtonEvent.Type


@pytest.mark.parametrize("option, was_on, enabled, button, expected", [
  (True, True, False, ButtonType.setCruise, True),
  (False, True, False, ButtonType.setCruise, False),
  (True, True, True, ButtonType.setCruise, False),
  (True, True, False, ButtonType.accelCruise, False),
  (True, True, False, None, False),
])
def test_pull_again(option, was_on, enabled, button, expected):
  CS, prev = _make_cs(), _make_cs()
  CS.cruiseState.enabled, prev.cruiseState.enabled = True, was_on
  if button is not None:
    CS.buttonEvents = [car.CarState.ButtonEvent.new_message(pressed=True, type=button)]
  with patch(NAP_CONF_PATH, new_callable=PropertyMock, return_value=True), \
       patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=False), \
       patch("opendbc.car.tesla.preap.nap_conf.NAPConf.pull_answer", new_callable=PropertyMock, return_value=option):
    names = CarSpecificEvents(_make_cp()).update(CS, prev, car.CarControl.new_message(enabled=enabled)).names
  assert (EventName.pcmEnable in names) == expected
