"""Developer heads-up display (HUD) plain-word lines. Pure logic, no car."""
import unittest

from openpilot.selfdrive.ui.lib.dev_hud import blocker_plain, desired_gap_m, engagement_plain, hud_lines


class TestDevHud(unittest.TestCase):
  def test_blocker_plain_words(self):
    assert blocker_plain(["pcmDisable"]) == "Cruise is off - no speed control"
    assert blocker_plain(["unknownEvent", "seatbeltNotLatched"]) == "Seatbelt not latched"
    assert blocker_plain(["unknownEvent"], "Some alert") == "Some alert"
    assert blocker_plain([]) == ""

  def test_engagement_plain(self):
    assert engagement_plain(False, True, True) == "Off"
    assert engagement_plain(True, True, True) == "Steering + speed"
    assert engagement_plain(True, True, False) == "Steering only"
    assert engagement_plain(True, False, True) == "Speed only"
    assert engagement_plain(True, False, False) == "On, waiting"

  def test_desired_gap_grows_with_speed_and_setting(self):
    assert desired_gap_m(0, 3.0) == 6.0
    assert desired_gap_m(20, 3.0) > desired_gap_m(10, 3.0) > desired_gap_m(10, 1.5)
    assert desired_gap_m(-5, -1) == 6.0

  def test_lines_with_lead_imperial(self):
    lines = hud_lines(enabled=True, lat_active=True, long_active=False, v_ego_ms=20,
                      lead_present=True, lead_d_rel_m=40, lead_v_ms=18, lead_radar=False,
                      set_gap_s=3.0, event_names=["pcmDisable"])
    assert lines[0] == "Steering only"
    assert lines[1] == "Lead 131 ft at 40 mph (camera)"
    assert lines[2].startswith("Gap 2.0 s, set 3.0 s, want ~")
    assert lines[3] == "Cruise is off - no speed control"

  def test_lines_no_lead_metric(self):
    lines = hud_lines(enabled=False, lat_active=False, long_active=False, v_ego_ms=0,
                      lead_present=False, set_gap_s=2.0, is_metric=True)
    assert lines == ["Off", "No lead car", "Set gap 2.0 s"]


if __name__ == "__main__":
  unittest.main()
