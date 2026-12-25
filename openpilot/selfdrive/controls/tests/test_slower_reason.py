import time
import unittest
from unittest import mock

from openpilot.cereal import log
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.controls.lib.slower_reason import CHANGE_S, NONE_S, Reason, SlowerReason
from openpilot.selfdrive.ui.lib.car_set_speed import WHY, car_set_text


class TestSlowerReason(unittest.TestCase):
  def setUp(self):
    self.slower = SlowerReason(DT_MDL)
    self.slower.enabled = True

  def run_for(self, seconds, *requests):
    for _ in range(round(seconds / DT_MDL)):
      self.slower.update(requests)
    return self.slower.reason

  def test_the_lowest_request_is_the_reason(self):
    free, traffic = (1.0, Reason.none), (0.1, Reason.traffic)
    assert self.run_for(1, free, (None, Reason.curve)) == Reason.none
    assert self.run_for(CHANGE_S - 0.1, free, traffic) == Reason.none
    assert self.run_for(0.2, free, traffic) == Reason.traffic
    assert self.run_for(1, free, traffic, (-0.5, Reason.curve)) == Reason.curve
    assert self.run_for(NONE_S - 0.1, free) == Reason.curve  # stays a moment
    assert self.run_for(0.2, free) == Reason.none

  def test_no_flicker(self):
    self.run_for(1, (0.0, Reason.traffic))
    seen = {self.run_for(DT_MDL * 3, (0.0, Reason.limit if i % 2 else Reason.traffic)) for i in range(40)}
    assert seen == {Reason.traffic}

  def test_off(self):
    self.run_for(1, (0.0, Reason.traffic))
    self.slower.enabled = False
    assert self.run_for(1, (0.0, Reason.traffic)) == Reason.none

  def test_every_reason_has_a_word(self):
    names = set(log.LongitudinalPlan.PreapSlower.schema.enumerants)
    assert names == set(WHY) | {"none"}
    plan = log.LongitudinalPlan.new_message()
    sm = mock.MagicMock(recv_time={'longitudinalPlan': time.monotonic()})
    sm.__getitem__.side_effect = lambda _: plan
    assert car_set_text(sm, 56, str) == "car set 56"
    for name in WHY:
      plan.preapSlower = name
      sm.recv_time['longitudinalPlan'] = time.monotonic()
      assert car_set_text(sm, 56, str) == f"56: {WHY[name]}"
    sm.recv_time['longitudinalPlan'] -= 1.0  # the planner is silent
    assert car_set_text(sm, 56, str) == "car set 56"


if __name__ == "__main__":
  unittest.main()
