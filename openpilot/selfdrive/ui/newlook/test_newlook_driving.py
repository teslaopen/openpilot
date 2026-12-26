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
    for kwargs in (dict(age_s=None, valid=False), dict(age_s=5.0, valid=True)):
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
    # age only, and a dead radar never hides a live path (Claude review)
    self.assertTrue(state.path_known(model_age_s=0, model_valid=False, radar_age_s=None, radar_valid=False))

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
    self.assertLess(handover.index("return False"), handover.index("_render_b(view, rect)"))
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
    banner = src.split("def _draw_banner")[1].split("# --- Direction B")[0]
    self.assertIn("draw_rectangle_rec(box, C(colors.BANNER))", banner)
    self.assertNotIn("draw_rectangle_rounded_lines", banner)
    self.assertIn("view._live_tune.toggle()", src.split("banner and view._live_tune.is_open")[1][:120])


if __name__ == "__main__":
  unittest.main()


class TestQuickControlsB(unittest.TestCase):
  """Direction B: geometry, presets, steps, warning gate, off-path."""

  def test_every_target_at_least_160_high(self):
    for more in (False, True):
      for name, rect in layout.quick_targets(more).items():
        self.assertGreaterEqual(rect[3], 160, f"{name} target too short")
    for rect in layout.warning_button_rects().values():
      self.assertGreaterEqual(rect[3], 160)

  def test_minus_plus_gaps(self):
    for side in ("left", "right"):
      for row in (0, 1):
        r = layout.stepper_rects(layout.QUICK.card(side, row))
        self.assertGreaterEqual(r["value"][0] - (r["minus"][0] + r["minus"][2]), 28)
        self.assertGreaterEqual(r["plus"][0] - (r["value"][0] + r["value"][2]), 28)
    segs = layout.segment_rects(layout.QUICK.card("right", 1))
    for a, b in zip(segs, segs[1:]):
      self.assertGreaterEqual(b[0] - (a[0] + a[2]), 20)

  def test_rails_clear_of_speed_max_limit_lead_and_banner_over(self):
    Q = layout.QUICK
    rails = [Q.card(s, r) for s in ("left", "right") for r in (0, 1)] + [Q.button("left"), Q.button("right")]
    for rect in rails:
      for protected in (Q.speed, Q.max_card, Q.limit_card, Q.steering_pill, Q.following_pill):
        self.assertFalse(layout.overlaps(rect, protected), f"{rect} overlaps {protected}")
      # centre road stays clear: rails never enter the middle 1000 px
      self.assertTrue(rect[0] + rect[2] <= 580 or rect[0] >= 1580)
    for d in (12, 20, 35, 50, 80, 120, 200):  # lead at following distances
      lead = layout.lead_rect(d)
      for rect in rails:
        self.assertFalse(layout.overlaps(rect, lead), f"rail {rect} covers lead at {d} m")
    # banner is a bottom band drawn over the rails; speed/MAX/LIMIT above it
    self.assertLess(Q.speed[1] + Q.speed[3], Q.banner[1])
    self.assertLess(Q.max_card[1] + Q.max_card[3], Q.banner[1])
    self.assertLess(Q.limit_card[1] + Q.limit_card[3], Q.banner[1])
    self.assertTrue(any(layout.overlaps(Q.banner, r) for r in rails))
    # warning card leaves speed visible and sits inside the screen
    self.assertLess(Q.speed[1] + Q.speed[3], Q.warning_card[1])
    wx, wy, ww, wh = Q.warning_card
    self.assertTrue(0 <= wx and wx + ww <= layout.SCREEN_W and 0 <= wy and wy + wh <= layout.SCREEN_H)

  def test_targets_do_not_overlap_each_other(self):
    for more in (False, True):
      rects = list(layout.quick_targets(more).items())
      for i, (na, a) in enumerate(rects):
        for nb, b in rects[i + 1:]:
          self.assertFalse(layout.overlaps(a, b), f"{na} overlaps {nb}")

  def test_accel_presets_exact_and_own(self):
    from openpilot.selfdrive.ui.newlook import controls
    self.assertEqual(controls.ACCEL_PRESETS["Gentle"],
                     {"up_strength": 0.8, "jerk_up": 0.20, "up_soon": 0.7})
    self.assertEqual(controls.ACCEL_PRESETS["Standard"],
                     {"up_strength": 1.0, "jerk_up": 0.30, "up_soon": 1.0})
    self.assertEqual(controls.ACCEL_PRESETS["Quick"],
                     {"up_strength": 1.2, "jerk_up": 0.42, "up_soon": 1.4})
    for name, v in controls.ACCEL_PRESETS.items():
      self.assertEqual(controls.accel_preset_name(v["up_strength"], v["jerk_up"], v["up_soon"]), name)
    self.assertEqual(controls.accel_preset_name(1.1, 0.30, 1.0), "Own")
    # slowing values untouched by a preset
    saved = {"gain_down": 0.22, "jerk_down": 0.50, "up_strength": 0.9}
    out = controls.accel_preset_saved(saved, "Quick")
    self.assertEqual(out["gain_down"], 0.22)
    self.assertEqual(out["jerk_down"], 0.50)
    self.assertEqual(out["up_strength"], 1.2)

  def test_gap_seconds_and_steps(self):
    from openpilot.selfdrive.controls.lib.driving_prefs import preap_follow_seconds
    from openpilot.selfdrive.ui.newlook import controls
    self.assertEqual([preap_follow_seconds(i) for i in range(1, 8)],
                     [2.0, 2.2, 2.5, 2.8, 3.0, 3.5, 4.0])
    self.assertEqual(controls.step_gap(5, 1), 6)
    self.assertEqual(controls.step_gap(7, 1), 7)
    self.assertEqual(controls.step_gap(1, -1), 1)
    self.assertEqual(controls.step_lane_cm(0, -1), -10)
    self.assertEqual(controls.step_lane_cm(60, 1), 60)
    self.assertEqual(controls.step_limit_offset(15, 1), 15)
    self.assertEqual(controls.step_limit_offset(-10, -1), -10)

  def test_dm_off_prominence(self):
    from openpilot.selfdrive.ui.newlook import controls
    off = controls.dm_display(False)
    self.assertEqual(off["word"], "OFF")
    self.assertTrue(off["prominent_off"])
    self.assertEqual(off["ink"], "red")
    on = controls.dm_display(True)
    self.assertEqual(on["word"], "ON")
    self.assertFalse(on["prominent_off"])
    # red on panel, and white on red switch fill, both readable
    self.assertGreaterEqual(colors.contrast(colors.RED, colors.PANEL_NIGHT), 4.5)
    self.assertGreaterEqual(colors.contrast(colors.WHITE, colors.RED_BG), 4.5)
    # panel text over a bright road (see-through day rails)
    self.assertGreaterEqual(colors.contrast_over(colors.WHITE, colors.PANEL_DAY, colors.BRIGHT_ROAD), 4.5)
    self.assertGreaterEqual(colors.contrast_over(colors.GREEN, colors.PANEL_DAY, colors.BRIGHT_ROAD), 4.5)

  def test_warned_options_words_and_params(self):
    from openpilot.selfdrive.ui.newlook import controls
    self.assertEqual(controls.WARNINGS["lane_change_on_signal"]["param"], "NAPSignalLaneChange")
    self.assertIn("blind spot", controls.WARNINGS["lane_change_on_signal"]["why"])
    self.assertEqual(controls.WARNINGS["steering_stays_on"]["param"], "NAPSteeringStaysOn")

  def test_state_age_only_and_speed_clamp(self):
    # Claude review: one bad car message must not blank speed; a hair
    # below zero at a stop is 0, not unknown; path by model age only.
    d = state.speed_display(age_s=0.1, valid=False, v_ego=-0.02, v_ego_cluster=0.0, is_metric=False)
    self.assertEqual((d.text, d.unknown), ("0", False))
    d = state.speed_display(age_s=5.0, valid=True, v_ego=10.0, v_ego_cluster=0.0, is_metric=False)
    self.assertTrue(d.unknown)
    self.assertTrue(state.path_known(model_age_s=0.1, model_valid=False,
                                     radar_age_s=None, radar_valid=False))
    self.assertFalse(state.path_known(model_age_s=5.0, model_valid=True,
                                      radar_age_s=0.0, radar_valid=True))

  def test_b_off_path_and_wiring_source(self):
    src = (HERE / "driving.py").read_text()
    self.assertIn("_render_b(view, rect)", src)
    self.assertNotIn("def _render_a", src)  # A left out, per Claude
    self.assertIn("toggle_from_icon(params, critical_alert=critical)", src)
    self.assertIn("WarningDialog", src)  # shared warning rule, not our own
    self.assertIn("class QuickControl(Widget)", src)  # no tap-through
    self.assertNotIn("gui_app.mouse_events", src)
    self.assertIn("longActive", src)  # FOLLOWING means following, not engaged
    # no held files edited by this screen
    for held in ("engagement.py", "stalk_acc.py", "handover.py"):
      self.assertNotIn(held, src)
