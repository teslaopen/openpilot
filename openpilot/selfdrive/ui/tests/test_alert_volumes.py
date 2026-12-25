import unittest

import numpy as np

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib.alert_volumes import ROUTINE_ALERT_TYPES, ROUTINE_VOLUMES, clamp_routine_volume, volume_factor
from openpilot.selfdrive.ui.soundd import Soundd

AudibleAlert = log.SelfdriveState.AudibleAlert
SOUNDS = [s for name, s in AudibleAlert.schema.enumerants.items() if name != "none"]


class TestAlertVolumes(OpenpilotTestCase):
  def test_only_routine_sounds(self):
    assert Params().get("NAPRoutineAlertVolume", return_default=True) == 3
    for setting in range(4):
      for sound in SOUNDS:
        for alert_type in ("", "preapBrakeSoon/warning", "preapBrakeNow/permanent", "somethingNew/warning", *ROUTINE_ALERT_TYPES):
          routine = sound == AudibleAlert.engage or (sound == AudibleAlert.preAlert and alert_type in ROUTINE_ALERT_TYPES)
          assert volume_factor(sound, alert_type, setting) == (ROUTINE_VOLUMES[setting] if routine else 1.0)
    for bad in (-1, 4, None, "x"):
      assert clamp_routine_volume(bad) == 3

  def test_what_is_played(self):
    def loudest(s):
      return float(np.abs(s.get_sound_data(4800)).max())

    for setting in range(4):
      s, stock = Soundd(), Soundd()
      s.routine_volume, stock.routine_volume = setting, 3
      for sound, alert_type, routine in ((AudibleAlert.engage, "", True), (AudibleAlert.disengage, "", False),
                                         (AudibleAlert.preAlert, ROUTINE_ALERT_TYPES[0], True),
                                         (AudibleAlert.preAlert, "preapBrakeSoon/warning", False),  # same sound, right after the chime
                                         (AudibleAlert.warningImmediateUser, "", False)):
        for x in (s, stock):
          x.update_alert(sound, alert_type=alert_type)
        with self.subTest(setting=setting, sound=str(sound), alert_type=alert_type):
          np.testing.assert_allclose(loudest(s), loudest(stock) * (ROUTINE_VOLUMES[setting] if routine else 1.0), rtol=1e-6)


if __name__ == "__main__":
  unittest.main()
