#!/usr/bin/env python3
"""Pre-AP carstate update tests.

Regression coverage for the class of bug where update_preap writes a field on
`ret` (the CarState capnp struct) without a matching schema entry in car.capnp.
These writes look like ordinary Python assignment but silently require the
schema to agree; the first update call crashes card with AttributeError, which
leaves the panda in elm327 safe mode and surfaces as 'Unknown Vehicle Variant'
(canError) in the UI.

See vault/lessons/agent-failure-modes/capnp-schema-write-without-field.md
and the regression report d0cdc986c5d023f5|4a5ffc1c21 (2026-04-20).
"""
import unittest
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch  # noqa: TID251

from opendbc.can import CANPacker
from opendbc.car.car_helpers import interfaces
from opendbc.car.tesla.preap.carstate import CRUISE_PEDAL_DECAY_MS, following_without_cruise, stock_cruise_owns_pedal

STANDBY, ENABLED, OVERRIDE = 1, 2, 4


class TestPreAPCarStateUpdate(unittest.TestCase):

  def _make_interface(self):
    CarInterface = interfaces["TESLA_MODEL_S_PREAP"]
    CP = CarInterface.get_params("TESLA_MODEL_S_PREAP",
                                 {i: {} for i in range(8)},
                                 [],
                                 alpha_long=False, is_release=False, docs=False)
    return CarInterface(CP)

  def test_update_runs_without_crashing(self):
    """update() with empty CAN must not raise — exercises every ret.X write path."""
    CI = self._make_interface()
    # Ten iterations; mirrors upstream test_car_interfaces pattern and catches
    # issues that only appear after state has accumulated.
    for _ in range(10):
      CI.update([])

  def test_the_start_leaves_the_chosen_gap_alone(self):
    """The dial on the stalk sets the gap, but only once the car has said where it stands."""
    CI, packer, saved = self._make_interface(), CANPacker("tesla_preap"), []
    with patch("opendbc.car.tesla.preap.carstate._nap_params", SimpleNamespace(put=lambda key, value: saved.append((key, value)))):
      for i, (dial, wanted) in enumerate(((None, []), (255, []), (133, [5]), (133, [5]), (0, [5, 1])), 1):
        msgs = [] if dial is None else [packer.make_can_msg("STW_ACTN_RQ", 0, {"DTR_Dist_Rq": dial, "MC_STW_ACTN_RQ": i})]
        CI.update([(i * int(1e8), msgs)])
        self.assertEqual(saved, [("NAPFollowGap", x) for x in wanted])

  def test_nap_specific_fields_on_carstate(self):
    """NAP-specific booleans written by update_preap must exist on the schema."""
    CI = self._make_interface()
    CS = CI.update([])
    for field in ("teslaCCEngaged", "teslaCCDisengaged", "teslaCCNotArmed",
                  "pedalMaxRegen", "pedalLongActive"):
      self.assertTrue(hasattr(CS, field), f"CarState schema missing {field}")

  def _gas(self, CI, cruise_state, pedal, frames=5):
    packer = CANPacker("tesla_preap")
    for _ in range(frames):
      self._t = getattr(self, "_t", 0) + int(1e7)
      msgs = [packer.make_can_msg("DI_state", 0, {"DI_cruiseState": cruise_state, "DI_cruiseSet": 40}),
              packer.make_can_msg("DI_torque1", 0, {"DI_pedalPos": pedal})]
      CS = CI.update([(self._t, msgs)])
    return CS.gasPressed

  def test_stock_cruise_power_is_not_a_foot_on_the_gas(self):
    """DI_pedalPos carries cruise's own request while ENABLED (seen on the car)."""
    CI = self._make_interface()
    self.assertTrue(self._gas(CI, STANDBY, 24.8))   # driver's foot, cruise not on
    self.assertFalse(self._gas(CI, ENABLED, 24.8))  # cruise pulling, no foot
    self.assertTrue(self._gas(CI, OVERRIDE, 48.4))  # DI says driver override

  def test_motor_torque_reaches_carstate(self):
    CI = self._make_interface()
    packer = CANPacker("tesla_preap")
    for i, nm in enumerate((91.75, -72.25)):
      CS = CI.update([(int((i + 1) * 1e7), [packer.make_can_msg("DI_torque1", 0, {"DI_torqueMotor": nm, "DI_torqueDriver": 300})])])
      self.assertAlmostEqual(CS.preapMotorTorque, nm)

  def test_pedal_decay_after_cruise_drops(self):
    cs = SimpleNamespace()
    self.assertTrue(stock_cruise_owns_pedal(cs, "ENABLED", 25.0, 10_000))
    self.assertTrue(stock_cruise_owns_pedal(cs, "STANDBY", 20.0, 10_300))
    # pedal reached zero: the next press is the driver, even inside the window
    self.assertFalse(stock_cruise_owns_pedal(cs, "STANDBY", 0.0, 10_500))
    self.assertFalse(stock_cruise_owns_pedal(cs, "STANDBY", 20.0, 10_600))
    # held past the window: that is a foot
    self.assertTrue(stock_cruise_owns_pedal(cs, "ENABLED", 25.0, 20_000))
    self.assertFalse(stock_cruise_owns_pedal(cs, "STANDBY", 25.0, 20_000 + CRUISE_PEDAL_DECAY_MS))

  def test_following_without_cruise_is_reported(self):
    def run(states, v_ego=15.0, follow=True, engaged=lambda t: True):
      cs = SimpleNamespace()
      with patch("opendbc.car.tesla.preap.nap_conf.NAPConf.follow_lead_enabled", new_callable=PropertyMock, return_value=follow):
        for t, state in states:
          cs.di_cruise_state = state
          out = following_without_cruise(cs, engaged(t), v_ego, t)
      return out
    self.assertFalse(run([(0, "STANDBY"), (1400, "STANDBY")]))  # engage hand-over
    self.assertTrue(run([(0, "STANDBY"), (1600, "STANDBY")]))   # cruise never came on
    self.assertFalse(run([(0, "STANDBY"), (1600, "ENABLED")]))
    self.assertFalse(run([(0, "STANDBY"), (9000, "ENABLED"), (10000, "STANDBY")]))
    self.assertFalse(run([(0, "STANDBY"), (1600, "STANDBY")], v_ego=5.0))   # too slow to set
    self.assertFalse(run([(0, "STANDBY"), (1600, "STANDBY")], follow=False))
    # steering only for a while, then a double pull: the wait starts at the pull
    late = [(t, "STANDBY") for t in range(0, 11000, 500)]
    self.assertFalse(run(late, engaged=lambda t: t >= 9500))


if __name__ == "__main__":
  unittest.main()
