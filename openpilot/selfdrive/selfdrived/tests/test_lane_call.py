"""The alert for the lane that the route needs: when it sounds, and that it never starts anything."""
import itertools
from types import SimpleNamespace

from openpilot.cereal import log
from openpilot.common.realtime import DT_CTRL, DT_MDL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.desire_helper import DesireHelper
from openpilot.selfdrive.selfdrived.events import ET, EVENTS, Alert, Events
from openpilot.selfdrive.selfdrived.lane_call import ALERT_TYPE, SHOW_TIME, LaneCallAlert

EventName = log.OnroadEvent.EventName
LaneChangeState = log.LaneChangeState
CP = SimpleNamespace(brand="tesla", carFingerprint="TESLA_MODEL_S_PREAP")


class SM(dict):
  def __init__(self, stage="early", number=1, side="right", lanes=4):
    nav = log.NavInstruction.new_message()
    nav.laneCall = {"stage": stage, "number": number, "side": side, "distance": 1600., "outerLane": True, "lanesToCross": max(0, lanes - 1)}
    nav.lanes = [{"active": i == lanes - 1} for i in range(lanes)]
    model = log.ModelDataV2.new_message()
    model.init("roadEdges", 2)
    super().__init__(navInstruction=nav, modelV2=model, carControl=SimpleNamespace(latActive=True))
    self.alive, self.valid = {"navInstruction": True}, {"navInstruction": True}
    self.updated = {"modelV2": True}

  def road_edge(self, right: float):
    for edge, y in zip(self["modelV2"].roadEdges, (-8., right), strict=True):
      edge.x, edge.y = [float(x) for x in range(0, 100, 3)], [y] * 34
    self["modelV2"].roadEdgeStds = [.2, .2]


def seconds(alert, sm, time):
  """How long it was up during this time."""
  return sum(alert.update(sm, 29.) for _ in range(round(time / DT_CTRL))) * DT_CTRL


class TestLaneCall(OpenpilotTestCase):
  def test_once_for_each_stage(self):
    alert, sm = LaneCallAlert(CP, DT_CTRL), SM()
    self.assertAlmostEqual(seconds(alert, sm, 30), SHOW_TIME, delta=.05)
    sm["navInstruction"].laneCall.stage, sm["navInstruction"].laneCall.number = "now", 2
    self.assertAlmostEqual(seconds(alert, sm, 30), SHOW_TIME, delta=.05)
    for stage in ("shown", "none"):
      sm["navInstruction"].laneCall.stage, sm["navInstruction"].laneCall.number = stage, 3
      self.assertEqual(seconds(alert, sm, 1), 0)

  def test_gone_with_the_route(self):
    for lost in ("alive", "valid"):
      alert, sm = LaneCallAlert(CP, DT_CTRL), SM()
      self.assertTrue(alert.update(sm, 29.))
      getattr(sm, lost)["navInstruction"] = False
      self.assertFalse(alert.update(sm, 29.))

  def test_waits_for_a_lane_change(self):
    alert, sm = LaneCallAlert(CP, DT_CTRL), SM()
    sm["modelV2"].meta.laneChangeState = LaneChangeState.laneChangeStarting
    self.assertEqual(seconds(alert, sm, 5), 0)
    sm["modelV2"].meta.laneChangeState = LaneChangeState.off
    self.assertAlmostEqual(seconds(alert, sm, 30), SHOW_TIME, delta=.05)

  def test_the_signal_ends_it(self):
    alert, sm = LaneCallAlert(CP, DT_CTRL), SM()
    self.assertAlmostEqual(seconds(alert, sm, 2), 2, delta=.05)
    sm["modelV2"].meta.laneChangeState = LaneChangeState.preLaneChange
    self.assertEqual(seconds(alert, sm, 2), 0)
    sm["modelV2"].meta.laneChangeState = LaneChangeState.off
    self.assertEqual(seconds(alert, sm, 10), 0)

  def test_already_there(self):
    """In the outermost lane it doesn't ask for a signal, and doesn't sound again."""
    alert, sm = LaneCallAlert(CP, DT_CTRL), SM()
    sm.road_edge(right=2.5)
    seconds(alert, sm, 3)
    shown = self.shown(alert, sm)
    self.assertEqual(shown.alert_text_2, "Right lane")
    sm["navInstruction"].laneCall.stage, sm["navInstruction"].laneCall.number = "now", 2
    self.assertEqual(seconds(alert, sm, 10), 0)
    sm.road_edge(right=6.)  # another lane there
    seconds(alert, sm, 2)
    sm["navInstruction"].laneCall.number = 3
    self.assertAlmostEqual(seconds(alert, sm, 10), SHOW_TIME, delta=.05)

  @staticmethod
  def shown(alert, sm) -> Alert:
    events = Events()
    events.add(EventName.navLaneCall)
    alerts = events.create_alerts([ET.PERMANENT, ET.WARNING], [])
    alert.word(alerts, sm, False)
    assert [a.alert_type for a in alerts] == [ALERT_TYPE]
    return alerts[0]

  def test_words_by_setting(self):
    alert, sm = LaneCallAlert(CP, DT_CTRL), SM()
    self.assertEqual(self.shown(alert, sm).alert_text_2, "Up to 3 lanes right. Signal and nudge for each when clear")
    alert.by_itself = True
    self.assertEqual(self.shown(alert, sm).alert_text_2, "Up to 3 lanes right. Signal for each when clear")
    sm["carControl"].latActive = False
    self.assertEqual(self.shown(alert, sm).alert_text_2, "Up to 3 lanes right")
    other = LaneCallAlert(SimpleNamespace(brand="tesla", carFingerprint="TESLA_MODEL_3"), DT_CTRL)
    other.by_itself = True  # another car always needs the push
    sm["carControl"].latActive = True
    self.assertIn("nudge", self.shown(other, sm).alert_text_2)

  def test_every_other_alert_comes_first(self):
    ours = EVENTS[EventName.navLaneCall]
    self.assertEqual(list(ours), [ET.PERMANENT])  # it can't end or keep off steering
    self.assertEqual(ours[ET.PERMANENT].priority, min(a.priority for t in EVENTS.values() for a in t.values() if isinstance(a, Alert)))

  def test_three_lanes_on_the_signal(self):
    """The lane change that is there: one signal is one lane, also with a call up, and none without a signal."""
    for by_itself in (True, False):
      helper = DesireHelper(signal_start=True)
      helper.start_on_signal = by_itself
      changes = 0
      cs = SimpleNamespace(vEgo=29., aEgo=0., leftBlinker=False, rightBlinker=False, steeringPressed=False, steeringTorque=0.,
                           leftBlindspot=False, rightBlindspot=False)

      def run(time, prob=1., helper=helper, cs=cs):
        for _ in range(round(time / DT_MDL)):
          helper.update(cs, True, prob)
          yield helper.desire
      self.assertEqual(set(run(60)), {log.Desire.none})  # nobody signals
      for _ in range(3):
        cs.rightBlinker = True
        desires = list(run(1.))
        if not by_itself:
          self.assertEqual(set(desires), {log.Desire.none})
          cs.steeringPressed, cs.steeringTorque = True, -2.
        desires += list(run(1.))
        cs.steeringPressed, cs.steeringTorque = False, 0.
        desires += list(run(4.)) + list(run(.5, prob=0.))
        cs.rightBlinker = False
        desires += list(run(3., prob=0.))
        changes += sum(a != log.Desire.laneChangeRight and b == log.Desire.laneChangeRight for a, b in itertools.pairwise(desires))
      self.assertEqual(changes, 3)
