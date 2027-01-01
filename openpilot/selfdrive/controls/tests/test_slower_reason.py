import time
import unittest
from unittest import mock

from opendbc.car import gen_empty_fingerprint
from opendbc.car.tesla.interface import CarInterface  # a car where openpilot can do gas and brake: on the Maverick it never does
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.realtime import DT_MDL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.lib.slower_reason import CHANGE_S, NONE_S, Reason, SlowerReason
from openpilot.selfdrive.controls.plannerd import make_submaster
from openpilot.selfdrive.controls.tests.test_speed_limit_cruise import run
from openpilot.selfdrive.ui.lib.slower_reason import WHY, why_slower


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
    assert why_slower(sm) == ""
    for name in WHY:
      plan.preapSlower = name
      sm.recv_time['longitudinalPlan'] = time.monotonic()
      assert why_slower(sm) == WHY[name]
    sm.recv_time['longitudinalPlan'] -= 1.0  # the planner is silent
    assert why_slower(sm) == ""


class TestInThePlanner(OpenpilotTestCase):
  def reason(self, on=True, speed_control=True, **kw):
    params = Params()
    params.put_bool("NAPWhySlower", on, block=True)
    params.put_bool("NAPSpeedLimitAssist", True, block=True)
    CP = CarInterface.get_params("TESLA_MODEL_3", gen_empty_fingerprint(), [], speed_control, False, False)
    p, sent = LongitudinalPlanner(CP, init_v=20.0, params=params), []

    def each(sm):
      p.update(sm)
      p.publish(sm, mock.Mock(send=lambda _, msg: sent.append(str(msg.longitudinalPlan.preapSlower))))
    run(make_submaster(), 8, each=each, **kw)
    return sent[-1]

  def test_limit_or_nothing(self):
    assert self.reason(missing=(), limit=13.4) == "limit"
    assert self.reason() == "none"
    assert self.reason(missing=(), limit=13.4, on=False) == "none"
    assert self.reason(missing=(), limit=13.4, speed_control=False) == "none"


if __name__ == "__main__":
  unittest.main()
