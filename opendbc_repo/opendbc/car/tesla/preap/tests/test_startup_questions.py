"""At the start openpilot asks every bus which car it is. On a pre-AP car that said so, nothing goes to bus 1: that is where the
powertrain bus is once somebody wires it up to read the battery."""
import unittest
from unittest import mock

from opendbc.car import car_helpers
from opendbc.car.can_definitions import CanData


class TestStartupQuestions(unittest.TestCase):
  def sent(self, opt_in: bool):
    sent = []
    with mock.patch.object(car_helpers, "_preap_opt_in", return_value=opt_in), \
         mock.patch.object(car_helpers, "can_fingerprint", return_value=(None, {0: {}, 1: {}, 2: {}})), \
         mock.patch("time.sleep"):
      car_helpers.fingerprint(lambda wait_for_one=False: [], sent.extend, lambda on: None, None)
    return sent

  def test_none_for_the_battery_bus(self):
    before, after = self.sent(False), self.sent(True)
    assert len([m for m in before if m[2] == 1]) > 20  # what every other car gets
    assert after and not any(m[2] == 1 for m in after)
    assert {(m[0], bytes(m[1]), m[2]) for m in before if m[2] != 1} == {(m[0], bytes(m[1]), m[2]) for m in after}

  def test_nothing_left_is_not_sent(self):
    calls = []
    send = car_helpers._keep_off_bus(calls.append, 1)
    send([CanData(0x7E0, b"", 1)])
    send([CanData(0x7E0, b"", 1), CanData(0x7E0, b"", 0)])
    assert calls == [[CanData(0x7E0, b"", 0)]]


if __name__ == "__main__":
  unittest.main()
