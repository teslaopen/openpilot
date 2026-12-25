"""Host tests for the new-look 3X driving view. No raylib, no device:
layout, colours and state are pure, and the off-switch / banner-fill
properties are checked against the source that ships."""
import math
import pathlib
import unittest

from openpilot.selfdrive.ui.newlook import colors, layout, state

HERE = pathlib.Path(__file__).parent
REPO = HERE.parents[3]


class TestGeometry(unittest.TestCase):
  def test_speed_above_horizon_no_box(self):
    x, y, w, h = layout.LAYOUT.speed
    self.assertLessEqual(y + h, layout.HORIZON_Y)

  def test_no_overlap_with_lead_at_any_distance(self):
    protected = {
      "speed": layout.LAYOUT.speed, "max": layout.LAYOUT.max_card,
      "steering_pill": layout.LAYOUT.steering_pill, "following_pill": layout.LAYOUT.following_pill,
      "limit": layout.LAYOUT.limit_card, "tune": layout.LAYOUT.tune_button,
      "lane_position": layout.LAYOUT.lane_position,
    }
    for d in (3, 5, 8, 12, 20, 35, 50, 80, 120, 200):
      lead = layout.lead_rect(d)
      for name, rect in protected.items():
        self.assertFalse(layout.overlaps(rect, lead), f"{name} overlaps lead at {d} m")

  def test_controls_do_not_overlap_each_other(self):
    rects = [layout.LAYOUT.max_card, layout.LAYOUT.steering_pill, layout.LAYOUT.speed,
             layout.LAYOUT.following_pill, layout.LAYOUT.limit_card, layout.LAYOUT.tune_button,
             layout.LAYOUT.lane_position, layout.LAYOUT.lead_chip]
    for i, a in enumerate(rects):
      for b in rects[i + 1:]:
        self.assertFalse(layout.overlaps(a, b), f"{a} overlaps {b}")

  def test_pills_cost_no_height_and_tune_under_limit(self):
    speed = layout.LAYOUT.speed
    for pill in (layout.LAYOUT.steering_pill, layout.LAYOUT.following_pill):
      self.assertGreaterEqual(pill[1], speed[1])
      self.assertLessEqual(pill[1] + pill[3], speed[1] + speed[3])
    limit, tune = layout.LAYOUT.limit_card, layout.LAYOUT.tune_button
    self.assertEqual(limit[0], tune[0])
    self.assertGreaterEqual(tune[1], limit[1] + limit[3])
    # MAX left, LIMIT right, lane-position visible on the right, banner is a bottom band
    self.assertLess(layout.LAYOUT.max_card[0], layout.SCREEN_W / 3)
    self.assertGreater(limit[0], 2 * layout.SCREEN_W / 3)
    self.assertGreater(layout.LAYOUT.lane_position[0], layout.SCREEN_W / 2)
    banner = layout.LAYOUT.banner
    self.assertGreaterEqual(banner[1], layout.HORIZON_Y + 200)
    self.assertLessEqual(banner[1] + banner[3], layout.SCREEN_H)
    for rect in (layout.LAYOUT.max_card, layout.LAYOUT.speed, layout.LAYOUT.limit_card,
                 layout.LAYOUT.steering_pill, layout.LAYOUT.following_pill):
      self.assertFalse(layout.overlaps(rect, banner), "banner must not cover speed/MAX/LIMIT/pills")


class TestContrast(unittest.TestCase):
  def test_banner_white_text_bright_and_dark_road(self):
    self.assertGreaterEqual(colors.BANNER[3] / 255, 0.80)
    for behind in (colors.BRIGHT_ROAD, colors.DARK_ROAD):
      self.assertGreaterEqual(colors.contrast_over(colors.WHITE, colors.BANNER, behind), 4.5)

  def test_cards_and_pills(self):
    for panel in (colors.PANEL_DAY, colors.PANEL_NIGHT):
      for behind in (colors.BRIGHT_ROAD, colors.DARK_ROAD):
        self.assertGreaterEqual(colors.contrast_over(colors.WHITE, panel, behind), 4.5)
        self.assertGreaterEqual(colors.contrast_over(colors.SUB, panel, behind), 4.5)
    self.assertGreaterEqual(colors.contrast(colors.GREEN, colors.GREEN_BG), 4.5)
    self.assertGreaterEqual(colors.contrast(colors.AMBER, colors.AMBER_BG), 4.5)
    self.assertGreaterEqual(colors.contrast(colors.SUB, colors.GREY_BG), 4.5)
    self.assertGreaterEqual(colors.contrast(colors.BLUE, colors.PANEL_DAY[:3] + (255,)), 4.5)


class TestMissingData(unittest.TestCase):
  def test_speed_unknown_never_zero_or_frozen(self):
    for kwargs in (dict(age_s=None, valid=False), dict(age_s=5.0, valid=True),
                   dict(age_s=0.0, valid=False)):
      d = state.speed_display(v_ego=29.0, v_ego_cluster=29.0, is_metric=False, **kwargs)
      self.assertEqual((d.text, d.unit_line, d.unknown), ("—", "no speed signal", True))
    d = state.speed_display(age_s=0.0, valid=True, v_ego=float("nan"), v_ego_cluster=0.0, is_metric=False)
    self.assertTrue(d.unknown)
    d = state.speed_display(age_s=0.0, valid=True, v_ego=25.0, v_ego_cluster=0.0, is_metric=False)
    self.assertEqual((d.text, d.unit_line, d.unknown), ("56", "mph", False))

  def test_max_and_pills_unknown(self):
    self.assertTrue(state.max_display(age_s=None, valid=False, v_cruise_cluster=65, is_metric=False).unknown)
    self.assertEqual(state.max_display(age_s=0, valid=True, v_cruise_cluster=255, is_metric=False).text, "–")
    self.assertEqual(state.max_display(age_s=0, valid=True, v_cruise_cluster=105, is_metric=False).text, "65")
    self.assertEqual(state.pill_display("STEERING", age_s=9, valid=True, active=True).state, "UNKNOWN")
    self.assertEqual(state.pill_display("STEERING", age_s=0, valid=True, active=True).state, "ON")
    self.assertEqual(state.pill_display("FOLLOWING", age_s=0, valid=True, active=False).state, "OFF")

  def test_lead_never_faked(self):
    base = dict(present=False, d_rel_m=0, v_lead_ms=0, v_ego_ms=25, is_metric=False, banner_showing=False)
    self.assertFalse(state.lead_display(age_s=0, valid=True, **base).show_chip)  # fresh, no lead
    stale = state.lead_display(age_s=3, valid=True, **base)
    self.assertTrue(stale.show_chip and stale.unknown)  # stale: unknown, not "no car ahead"
    never = state.lead_display(age_s=None, valid=False, **base)
    self.assertTrue(never.show_chip and never.unknown)
    lead = state.lead_display(age_s=0, valid=True, present=True, d_rel_m=75, v_lead_ms=25,
                              v_ego_ms=25, is_metric=False, banner_showing=False)
    self.assertEqual(lead.text, "Car ahead 3.0 s · 56 mph")
    self.assertFalse(state.lead_display(age_s=0, valid=True, present=True, d_rel_m=75, v_lead_ms=25,
                                        v_ego_ms=25, is_metric=False, banner_showing=True).show_chip)

  def test_path_gated_on_freshness(self):
    self.assertTrue(state.path_known(model_age_s=0, model_valid=True, radar_age_s=0, radar_valid=True))
    self.assertFalse(state.path_known(model_age_s=2, model_valid=True, radar_age_s=0, radar_valid=True))
    self.assertFalse(state.path_known(model_age_s=0, model_valid=True, radar_age_s=None, radar_valid=False))

  def test_limit_states(self):
    known = state.limit_display(limit_ms=29, why=("not", "known"), held=False, assist_on=True,
                                number_text="65", offset_text="+3")
    self.assertEqual((known.title, known.body, known.kind), ("LIMIT", "65", "known"))
    held = state.limit_display(limit_ms=29, why=("not", "known"), held=True, assist_on=True,
                               number_text="65", offset_text="")
    self.assertEqual((held.title, held.kind), ("HELD", "held"))
    for why, kind in ((("not", "known"), "not-known"), (("no", "map"), "no-map"), (("no", "GPS"), "no-gps")):
      d = state.limit_display(limit_ms=0, why=why, held=False, assist_on=False, number_text="", offset_text="")
      self.assertEqual(d.kind, kind)
      self.assertIn("OFF", d.state_line)

  def test_car_facts(self):
    self.assertTrue(state.STEERING_STAYS_ON_DEFAULT)
    self.assertEqual((state.FOLLOW_GAP_MIN_S, state.FOLLOW_GAP_DEFAULT_S, state.FOLLOW_GAP_MAX_S), (2.0, 3.0, 4.0))


class TestOffSwitchAndBannerSource(unittest.TestCase):
  def test_param_off_by_default(self):
    keys = (REPO / "openpilot/common/params_keys.h").read_text()
    line = next(l for l in keys.splitlines() if '"NAPNewLook"' in l)
    self.assertIn("BOOL", line)
    self.assertNotIn('"1"', line)  # no default-on

  def test_handover_returns_before_drawing_when_off(self):
    src = (HERE / "driving.py").read_text()
    handover = src.split("def handover")[1].split("def _age")[0]
    self.assertLess(handover.index("return False"), handover.index("_render(view, rect)"))
    road = (REPO / "openpilot/selfdrive/ui/onroad/augmented_road_view.py").read_text()
    # stock draw calls all still present, in order, after the handover
    stock = ["super()._render(self._content_rect)", "self.model_renderer.render(self._content_rect)",
             "self._hud_renderer.render(self._content_rect)", "self.alert_renderer.render(self._content_rect)",
             "self._lane_position.render(self._lane_position.place(self._content_rect))",
             "self._speed_limit.render(self._speed_limit.place(self._content_rect))",
             "self._live_tune.render(self._live_tune.place(self._content_rect))",
             "self._live_tune_button.render(self._live_tune_button.place(self._content_rect))",
             "self._draw_border(rect)"]
    positions = [road.index(s) for s in stock]
    self.assertEqual(positions, sorted(positions))
    self.assertLess(road.index("newlook_driving.handover"), positions[0])

  def test_banner_is_filled_not_outline(self):
    src = (HERE / "driving.py").read_text()
    banner = src.split("def _draw_banner")[1].split("def _handle_taps")[0]
    self.assertIn("draw_rectangle_rec(box, C(colors.BANNER))", banner)
    self.assertNotIn("draw_rectangle_rounded_lines", banner)
    self.assertIn("view._live_tune.toggle()", src.split("banner and view._live_tune.is_open")[1][:120])


if __name__ == "__main__":
  unittest.main()
