"""Doors, hood and trunk through the real car interface: they warn and never block."""
import pytest

from opendbc.car.tesla.preap.tests.test_regen_drop import Car

SIDE = ("DOOR_STATE_FL", "DOOR_STATE_FR", "DOOR_STATE_RL", "DOOR_STATE_RR")
HOOD, TRUNK = "DOOR_STATE_FrontTrunk", "BOOT_STATE"


@pytest.mark.parametrize("part", [HOOD, TRUNK, *SIDE])
def test_open_before_engaging(monkeypatch, part):
  c = Car(monkeypatch)
  c.body = {part: 1}
  c.double_pull()
  assert c.CS.cruiseState.enabled and not c.CS.doorOpen
  assert c.CS.preapDoorOpen == (part in SIDE)
  assert c.CS.preapHoodOpen == (part == HOOD)
  assert not c.CS.preapDoorOpened and not c.CS.preapHoodOpened  # it was open all along


@pytest.mark.parametrize("part", [HOOD, TRUNK, *SIDE])
def test_opening_while_engaged(monkeypatch, part):
  c = Car(monkeypatch)
  c.double_pull()
  c.body = {part: 1}
  CS = c.step(frames=5)
  assert CS.cruiseState.enabled and not CS.doorOpen
  assert CS.preapHoodOpened == (part == HOOD)
  assert CS.preapDoorOpened == (part in SIDE)
  CS = c.step(frames=400)
  assert not CS.preapHoodOpened and not CS.preapDoorOpened  # the loud part ends, the small one stays
  assert CS.preapHoodOpen == (part == HOOD) and CS.preapDoorOpen == (part in SIDE)
  c.body = {}
  CS = c.step(frames=5)
  assert not CS.preapHoodOpen and not CS.preapDoorOpen and not CS.doorOpen


def test_no_opened_alert_when_parked(monkeypatch):
  c = Car(monkeypatch, mph=0)
  c.step(frames=5)
  c.body = {"DOOR_STATE_FL": 1, HOOD: 1}
  CS = c.step(frames=5)
  assert CS.preapDoorOpen and CS.preapHoodOpen
  assert not CS.preapDoorOpened and not CS.preapHoodOpened


def test_loose_sensor_does_not_chime_constantly(monkeypatch):
  c = Car(monkeypatch)
  c.step(frames=5)
  starts, prev = 0, False
  for i in range(200):  # 20 s of a sensor flipping every 0.1 s
    c.body = {"DOOR_STATE_RL": i % 2}
    now = c.step(frames=10).preapDoorOpened
    starts += now and not prev
    prev = now
  assert starts == 2


def test_second_door_still_alerts_while_a_broken_one_reads_open(monkeypatch):
  c = Car(monkeypatch)
  c.body = {"DOOR_STATE_FL": 1}
  assert not c.step(frames=5).preapDoorOpened
  c.body = {"DOOR_STATE_FL": 1, "DOOR_STATE_RR": 1}
  assert c.step(frames=5).preapDoorOpened
