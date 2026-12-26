import unittest
from types import SimpleNamespace

from opendbc.car.tesla.values import TeslaSafetyFlags
from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.selfdrive.car.tesla_aeb import (PARAM_TESLA_STOCK_AEB_ENABLED, STOCK_AEB_DISABLED_FLAG,
                                               apply_stock_aeb_option, stock_aeb_enabled)


def make_cp(fingerprint="TESLA_MODEL_S_HW1", long_control=True, dashcam=False, safety_param=1 | 4):
  return SimpleNamespace(carFingerprint=fingerprint, openpilotLongitudinalControl=long_control,
                         dashcamOnly=dashcam, safetyConfigs=[SimpleNamespace(safetyParam=safety_param)])


class TestTeslaAebOption(unittest.TestCase):
  def test_default_on_never_sets_bit(self):
    cp = make_cp()
    self.assertFalse(apply_stock_aeb_option(cp, aeb_enabled=True))
    self.assertEqual(cp.safetyConfigs[0].safetyParam, 1 | 4)

  def test_off_sets_bit_only_hw1_alpha_long(self):
    cp = make_cp()
    self.assertTrue(apply_stock_aeb_option(cp, aeb_enabled=False))
    self.assertEqual(cp.safetyConfigs[0].safetyParam, 1 | 4 | STOCK_AEB_DISABLED_FLAG)

  def test_off_in_stock_tacc_clears_bit(self):
    # Stock TACC forwards DAS_control always; the option must not leak in.
    cp = make_cp(long_control=False, safety_param=4 | STOCK_AEB_DISABLED_FLAG)
    self.assertFalse(apply_stock_aeb_option(cp, aeb_enabled=False))
    self.assertEqual(cp.safetyConfigs[0].safetyParam, 4)

  def test_off_non_hw1_and_dashcam_clear_bit(self):
    for cp in (make_cp(fingerprint="TESLA_MODEL_3", safety_param=1 | STOCK_AEB_DISABLED_FLAG),
               make_cp(dashcam=True, safety_param=1 | 4 | STOCK_AEB_DISABLED_FLAG)):
      self.assertFalse(apply_stock_aeb_option(cp, aeb_enabled=False))
      self.assertEqual(cp.safetyConfigs[0].safetyParam & STOCK_AEB_DISABLED_FLAG, 0)

  def test_reenable_clears_stale_cached_bit(self):
    cp = make_cp(safety_param=1 | 4 | STOCK_AEB_DISABLED_FLAG)
    self.assertFalse(apply_stock_aeb_option(cp, aeb_enabled=True))
    self.assertEqual(cp.safetyConfigs[0].safetyParam, 1 | 4)

  def test_flag_is_its_own_bit(self):
    self.assertEqual(STOCK_AEB_DISABLED_FLAG & (TeslaSafetyFlags.HW1 | TeslaSafetyFlags.LONG_CONTROL), 0)

  def test_missing_setting_keeps_aeb(self):
    with OpenpilotPrefix():
      params = Params()
      self.assertTrue(stock_aeb_enabled(params))
      params.put_bool(PARAM_TESLA_STOCK_AEB_ENABLED, False, block=True)
      self.assertFalse(stock_aeb_enabled(params))
      params.put_bool(PARAM_TESLA_STOCK_AEB_ENABLED, True, block=True)
      self.assertTrue(stock_aeb_enabled(params))
    self.assertTrue(stock_aeb_enabled(None))


if __name__ == "__main__":
  unittest.main()
