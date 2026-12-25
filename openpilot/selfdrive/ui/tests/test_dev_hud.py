"""Developer heads-up display (HUD) plain-word lines. Pure logic, no car."""
import unittest

from openpilot.cereal import messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib.dev_hud import blocker_plain, collect_hud_lines, desired_gap_m, engagement_plain, hud_lines


class TestDevHud(OpenpilotTestCase):
  def test_blocker_plain_words(self):
    assert blocker_plain(["pcmDisable"]) == "Cruise is off - no speed control"
    assert blocker_plain(["unknownEvent", "seatbeltNotLatched"]) == "Seatbelt not latched"
    assert blocker_plain(["unknownEvent"], "Some alert") == "Some alert"
    assert blocker_plain([]) == ""

  def test_engagement_plain(self):
    assert engagement_plain(False, True, "") == "Off"
    assert engagement_plain(False, False, "Tesla") == "Off, Tesla cruise on"
    assert engagement_plain(True, True, "Tesla") == "Steering, speed by Tesla"
    assert engagement_plain(True, True, "") == "Steering only"
    assert engagement_plain(True, False, "openpilot") == "Speed by openpilot, not steering"
    assert engagement_plain(True, False, "") == "On, waiting"

  def test_desired_gap_grows_with_speed_and_setting(self):
    assert desired_gap_m(0, 3.0, 0) == 6.0
    assert desired_gap_m(20, 1.5, 20) == 36.0  # as fast as the car ahead: the time gap and 6 m
    assert desired_gap_m(20, 3.0, 20) > desired_gap_m(10, 3.0, 10) > desired_gap_m(10, 1.5, 10)
    assert desired_gap_m(20, 1.5, 10) == 96.0  # and room to brake for a slower one
    assert desired_gap_m(-5, -1, 0) == 6.0

  def test_lines_with_lead_imperial(self):
    lines = hud_lines(enabled=True, lat_active=True, speed_by="", v_ego_ms=20,
                      lead_present=True, lead_d_rel_m=40, lead_v_ms=18, lead_radar=False,
                      set_gap_s=3.0, event_names=["pcmDisable"])
    assert lines[0] == "Steering only"
    assert lines[1] == "Car ahead 131 ft at 40 mph (camera)"
    assert lines[2].startswith("Gap 2.0 s, set 3.00 s, want ~")
    assert lines[3] == "Cruise is off - no speed control"

  def test_lines_no_lead_metric(self):
    lines = hud_lines(enabled=False, lat_active=False, speed_by="", v_ego_ms=0,
                      lead_present=False, set_gap_s=2.0, is_metric=True)
    assert lines == ["Off", "No car ahead", "Set gap 2.00 s"]

  def test_from_the_messages(self):
    sm = {name: getattr(messaging.new_message(name), name) for name in ("selfdriveState", "carControl", "carState", "radarState")}
    sm["onroadEvents"] = messaging.new_message("onroadEvents", 1).onroadEvents
    sm["onroadEvents"][0].name = "seatbeltNotLatched"
    sm["carState"].cruiseState.enabled = True
    params = Params()
    assert collect_hud_lines(sm, params, False) == ["Off, Tesla cruise on", "No car ahead", "Seatbelt not latched"]
    assert collect_hud_lines(sm, params, True) == ["Off", "No car ahead", "Set gap 1.45 s", "Seatbelt not latched"]


if __name__ == "__main__":
  unittest.main()
