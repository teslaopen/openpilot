"""The numbers in log.capnp that this branch has in common with the pre-AP one. A log is read by number, so a changed one turns an
old drive's messages into something else, and the other car's tools would read this car's logs wrong."""
from openpilot.cereal import custom, log
from openpilot.common.test import OpenpilotTestCase

EVENTS = {
  "laneOffsetUnavailable": 115, "preapLeadDeparted": 141, "preapCheckTheLight": 142, "preapSignalPaused": 143, "preapSignalPauseOver": 144,
  "preapNotSteering": 147, "preapNotAnswering": 148, "navLaneCall": 149,
}
FIELDS = {
  "event": (log.Event, {"speedLimitMap": 108}),
  "modelV2.meta": (log.ModelDataV2.MetaData, {"laneChangeStartsByItself": 10, "turnState": 11, "turnDirection": 12}),
  "longitudinalPlan": (log.LongitudinalPlan, {"preapStopAhead": 41, "preapStopTargets": 42, "preapSlower": 43}),
  "controlsState": (log.ControlsState, {"laneOffsetUnavailable": 67}),
  "speedLimitMap": (custom.SpeedLimitMap, {"speedLimit": 0, "status": 1}),
}


def number(schema, name: str) -> int:
  return next(f.ordinal.explicit for f in schema.node.struct.fields if f.name == name)


class TestSharedNumbers(OpenpilotTestCase):
  def test_events(self):
    enumerants = log.OnroadEvent.EventName.schema.enumerants
    assert {name: enumerants[name] for name in EVENTS} == EVENTS
    assert max(enumerants.values()) == 149, "a new event: take a number that the pre-AP branch doesn't have either"

  def test_fields(self):
    for where, (struct, fields) in FIELDS.items():
      with self.subTest(where):
        assert {name: number(struct.schema, name) for name in fields} == fields

  def test_reasons(self):
    assert log.LongitudinalPlan.PreapSlower.schema.enumerants == {"none": 0, "traffic": 1, "curve": 2, "limit": 3, "stop": 4, "model": 5}
    assert custom.SpeedLimitMap.Status.schema.enumerants == {"noMap": 0, "noGps": 1, "noRoad": 2, "noLimit": 3, "known": 4, "held": 5}
