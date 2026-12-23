"""Top speed setting for stalk following."""
import pytest

from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.nap_params import (clamp_follow_max_speed, follow_max_speed_choices, follow_max_speed_label,
                                                follow_max_speed_units)
from opendbc.car.tesla.preap.tests.test_regen_drop import UP, Car


def make_car(monkeypatch, setting, **kw):
  monkeypatch.setattr(NAPConf, "follow_max_speed", property(lambda self: setting))
  return Car(monkeypatch, **kw)


@pytest.mark.parametrize("units, speed, setting, top", [("MPH", 80, 75, 75), ("MPH", 60, 75, 60), ("MPH", 60, 25, 25), ("KPH", 130, 75, 120), ("KPH", 60, 25, 40)])
def test_top_speed_caps_following(monkeypatch, units, speed, setting, top):
  c = make_car(monkeypatch, setting, mph=speed, units=units)
  c.double_pull()
  to_units = 2.23694 if units == "MPH" else 3.6
  assert c.CS.preapDriverMaxSpeed * to_units == pytest.approx(top, abs=0.01)
  c.speed = top + 3  # the car itself stays a bit faster than the cap
  c.step(accel=0.5, frames=2500)
  assert c.set_speed == top and UP not in c.sent


def test_top_speed_does_not_overwrite_the_drivers_maximum(monkeypatch):
  c = make_car(monkeypatch, 50, mph=70)
  c.double_pull()
  assert c.CI.CS.engagement.driver_max_units == 70


def test_top_speed_setting_values():
  assert [clamp_follow_max_speed(x) for x in (None, "", float("nan"), 10, 25, 60, 75, 200)] == [75, 75, 75, 25, 25, 60, 75, 75]
  assert follow_max_speed_choices()[0] == 25 and follow_max_speed_choices()[-1] == 75
  assert follow_max_speed_units(75, "MPH") == 75 and follow_max_speed_units(75, "KPH") == 120
  assert follow_max_speed_label(75, False) == "75 mph" and follow_max_speed_label(25, True) == "40 km/h"
  assert len({follow_max_speed_units(x, "KPH") for x in follow_max_speed_choices()}) == 11
