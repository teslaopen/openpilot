"""Doors, hood and trunk through the real car interface."""
import pytest

from opendbc.car.tesla.preap.interface import PREAP_FLAG_IGNORE_DOORS
from opendbc.car.tesla.preap.nap_conf import NAPConf
from opendbc.car.tesla.preap.tests.test_regen_drop import Car

SIDE = ("DOOR_STATE_FL", "DOOR_STATE_FR", "DOOR_STATE_RL", "DOOR_STATE_RR")
HOOD, TRUNK = "DOOR_STATE_FrontTrunk", "BOOT_STATE"


def make_car(monkeypatch, ignore, **kwargs):
  monkeypatch.setattr(NAPConf, "ignore_doors", property(lambda self: ignore), raising=False)
  return Car(monkeypatch, **kwargs)


@pytest.mark.parametrize("ignore", [False, True])
def test_setting_reaches_the_panda(monkeypatch, ignore):
  c = make_car(monkeypatch, ignore)
  assert bool(c.CI.CP.safetyConfigs[0].safetyParam & PREAP_FLAG_IGNORE_DOORS) == ignore


@pytest.mark.parametrize("ignore", [False, True])
@pytest.mark.parametrize("part", [HOOD, TRUNK, *SIDE])
def test_open_before_engaging(monkeypatch, part, ignore):
  c = make_car(monkeypatch, ignore)
  c.body = {part: 1}
  if part in SIDE and not ignore:
    for lever in (0, 2, 0, 2, 0):
      CS = c.step(lever=lever, frames=10)
      assert not CS.cruiseState.enabled
    assert CS.doorOpen and not CS.preapDoorIgnored
  else:
    c.double_pull()
    assert not c.CS.doorOpen
    assert c.CS.preapDoorIgnored == (part in SIDE)
  assert c.CS.preapHoodOpen == (part == HOOD)
  assert not c.CS.preapDoorOpened and not c.CS.preapHoodOpened  # it was open all along


@pytest.mark.parametrize("ignore", [False, True])
@pytest.mark.parametrize("part", [HOOD, TRUNK, *SIDE])
def test_opening_while_engaged(monkeypatch, part, ignore):
  c = make_car(monkeypatch, ignore)
  c.double_pull()
  c.body = {part: 1}
  CS = c.step(frames=5)
  assert CS.cruiseState.enabled == (part not in SIDE or ignore)
  assert CS.doorOpen == (part in SIDE and not ignore)
  assert CS.preapHoodOpened == (part == HOOD)
  assert CS.preapDoorOpened == (part in SIDE and ignore)
  CS = c.step(frames=400)
  assert not CS.preapHoodOpened and not CS.preapDoorOpened  # the loud part ends, the small one stays
  assert CS.preapHoodOpen == (part == HOOD) and CS.preapDoorIgnored == (part in SIDE and ignore)
  c.body = {}
  CS = c.step(frames=5)
  assert not CS.preapHoodOpen and not CS.preapDoorIgnored and not CS.doorOpen


def test_gear_still_ends_engagement_with_doors_ignored(monkeypatch):
  c = make_car(monkeypatch, True)
  c.body = {"DOOR_STATE_FL": 1}
  c.double_pull()
  c.gear = 1
  assert not c.step(frames=5).cruiseState.enabled


def test_no_opened_alert_when_parked(monkeypatch):
  c = make_car(monkeypatch, True, mph=0)
  c.step(frames=5)
  c.body = {"DOOR_STATE_FL": 1, HOOD: 1}
  CS = c.step(frames=5)
  assert CS.preapDoorIgnored and CS.preapHoodOpen
  assert not CS.preapDoorOpened and not CS.preapHoodOpened


def test_loose_sensor_does_not_chime_constantly(monkeypatch):
  c = make_car(monkeypatch, True)
  c.step(frames=5)
  starts, prev = 0, False
  for i in range(200):  # 20 s of a sensor flipping every 0.1 s
    c.body = {"DOOR_STATE_RL": i % 2}
    now = c.step(frames=10).preapDoorOpened
    starts += now and not prev
    prev = now
  assert starts == 2


def test_second_door_still_alerts_while_a_broken_one_reads_open(monkeypatch):
  c = make_car(monkeypatch, True)
  c.body = {"DOOR_STATE_FL": 1}
  assert not c.step(frames=5).preapDoorOpened
  c.body = {"DOOR_STATE_FL": 1, "DOOR_STATE_RR": 1}
  assert c.step(frames=5).preapDoorOpened
