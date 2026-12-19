#!/usr/bin/env python3
"""Tests for lateral_offset. Dependency-free: loads the module by file
path so it runs off-car with plain python3 -m unittest (also
pytest-compatible when the repo environment is available).

Shipped semantics: centering_at_zero=False (pref 0 = exactly zero
correction). Tests of the centering behaviour opt in explicitly.
"""
import importlib.util
import os
import sys
import unittest
from types import SimpleNamespace

_spec = importlib.util.spec_from_file_location(
  "lateral_offset",
  os.path.join(os.path.dirname(__file__), "..", "lib", "lateral_offset.py"))
_mod = importlib.util.module_from_spec(_spec)
sys.modules["lateral_offset"] = _mod  # dataclasses resolve annotations via sys.modules
_spec.loader.exec_module(_mod)
LateralOffsetCorrector = _mod.LateralOffsetCorrector
LateralOffsetInputs = _mod.LateralOffsetInputs
inputs_from_model = _mod.inputs_from_model
interp_y_at_x = _mod.interp_y_at_x
lookahead_x = _mod.lookahead_x
quantize_pref_cm = _mod.quantize_pref_cm
MAX_LAT_ACCEL_CORR = _mod.MAX_LAT_ACCEL_CORR
MAX_LAT_JERK_CORR = _mod.MAX_LAT_JERK_CORR

DT = 0.01


def base(**kw):
  """Centred car, 3.6 m lane, model path down the middle, 20 m/s.
  Device frame: y right-positive, so left line y<0, right line y>0."""
  d = dict(dt=DT, v_ego=20.0, pref_offset_cm=0, lat_active=True,
           left_line_y=-1.8, right_line_y=1.8,
           left_line_prob=0.95, right_line_prob=0.95,
           model_path_y=0.0, path_dev_near=0.0, path_dev_far=0.0)
  d.update(kw)
  return LateralOffsetInputs(**d)


def run(corr, inp, seconds):
  out = None
  for _ in range(int(seconds / DT)):
    out = corr.update(inp)
  return out


def engaged(pref=40):
  """Corrector already faded in with a steady rightward correction."""
  c = LateralOffsetCorrector()
  out = run(c, base(pref_offset_cm=pref), 15.0)
  assert out.fade > 0.99 and out.lat_accel_corr > 0.03, out
  return c, out


class TestBasics(unittest.TestCase):
  def test_centered_offset_zero_no_correction(self):
    out = run(LateralOffsetCorrector(), base(pref_offset_cm=0), 15.0)
    self.assertEqual(out.delta_curvature, 0.0)
    self.assertEqual(out.lat_accel_corr, 0.0)
    self.assertEqual(out.error_m, 0.0)

  def test_strict_zero_mode_is_exact_model_choice(self):
    # Edge-hugging geometry, but pref=0 + centering disabled => nothing.
    c = LateralOffsetCorrector(centering_at_zero=False)
    out = run(c, base(left_line_y=-2.5, right_line_y=1.1, model_path_y=0.0,
                      path_dev_near=0.7, path_dev_far=0.7), 15.0)
    self.assertEqual(out.delta_curvature, 0.0)

  def test_pref_quantization(self):
    self.assertEqual(quantize_pref_cm(0), 0)
    self.assertEqual(quantize_pref_cm(24), 20)
    self.assertEqual(quantize_pref_cm(26), 30)
    self.assertEqual(quantize_pref_cm(999), 60)
    self.assertEqual(quantize_pref_cm(-999), -60)
    self.assertEqual(quantize_pref_cm(float('nan')), 0)

  def test_pref_right_steers_right_and_vice_versa(self):
    right = run(LateralOffsetCorrector(), base(pref_offset_cm=30), 15.0)
    left = run(LateralOffsetCorrector(), base(pref_offset_cm=-30), 15.0)
    self.assertGreater(right.delta_curvature, 0.0)   # +curvature = right
    self.assertLess(left.delta_curvature, 0.0)
    self.assertAlmostEqual(right.lat_accel_corr, -left.lat_accel_corr, places=6)

  def test_invalid_input_fails_safe(self):
    c, _ = engaged()
    out = c.update(base(left_line_y=float('nan')))
    self.assertEqual(out.delta_curvature, 0.0)
    out = c.update(base(left_line_y=1.0, right_line_y=-1.0))  # inverted lane
    self.assertEqual(out.delta_curvature, 0.0)


class TestEdgeHugging(unittest.TestCase):
  # Car hugging the right edge: lane centre is 0.7 m to the LEFT of the
  # car (centre y = -0.7), model path holds the current line (path_y = 0,
  # deviation +0.7 near and far = parallel, not manoeuvring).
  EDGE = dict(left_line_y=-2.5, right_line_y=1.1, model_path_y=0.0,
              path_dev_near=0.7, path_dev_far=0.7)

  def test_correction_toward_center(self):
    out = run(LateralOffsetCorrector(centering_at_zero=True), base(pref_offset_cm=0, **self.EDGE), 15.0)
    self.assertAlmostEqual(out.lane_center_y, -0.7)
    self.assertAlmostEqual(out.target_y, -0.7)
    self.assertLess(out.delta_curvature, 0.0)        # steer left, to centre
    self.assertGreater(abs(out.lat_accel_corr), 0.03)
    self.assertLessEqual(abs(out.lat_accel_corr), MAX_LAT_ACCEL_CORR)

  def test_correction_toward_center_plus_offset(self):
    out0 = run(LateralOffsetCorrector(centering_at_zero=True), base(pref_offset_cm=0, **self.EDGE), 15.0)
    out20 = run(LateralOffsetCorrector(), base(pref_offset_cm=20, **self.EDGE), 15.0)
    self.assertAlmostEqual(out20.target_y, -0.5)     # centre + 20 cm
    self.assertLess(out20.delta_curvature, 0.0)      # still leftward ...
    self.assertLess(abs(out20.lat_accel_corr),
                    abs(out0.lat_accel_corr))        # ... but gentler

  def test_parallel_bias_corrected_but_maneuver_yielded(self):
    # Same far deviation (+0.7); parallel path gets corrected, a path
    # crossing toward +0.7 along the horizon (obstacle dodge) does not.
    parallel = run(LateralOffsetCorrector(centering_at_zero=True), base(**self.EDGE), 15.0)
    maneuver = run(LateralOffsetCorrector(centering_at_zero=True),
                   base(**{**self.EDGE, 'path_dev_near': 0.0}), 15.0)
    self.assertGreater(abs(parallel.lat_accel_corr), 0.03)
    self.assertAlmostEqual(maneuver.lat_accel_corr, 0.0, places=3)
    self.assertEqual(maneuver.fade_factors['maneuver'], 0.0)


class TestYielding(unittest.TestCase):
  def test_obstacle_deviation_fades_to_zero(self):
    c, before = engaged()
    # Model swerves: far deviation 1.2 m, near 0.1 m (crossing the lane).
    out = run(c, base(pref_offset_cm=40, model_path_y=1.2,
                      path_dev_near=0.1, path_dev_far=1.2), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)
    self.assertLess(out.fade, 0.05)

  def test_extreme_steady_deviation_yields(self):
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, model_path_y=-1.7,
                      path_dev_near=-1.7, path_dev_far=-1.7), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)

  def test_lane_change_and_blinker_zero_with_holdoff(self):
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, left_blinker=True,
                      lane_change_active=True), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)
    # Blinker off but within holdoff: still no authority.
    out = run(c, base(pref_offset_cm=40), 2.0)
    self.assertLess(out.fade, 0.05)
    # Well after holdoff + slow fade-in: authority returns.
    out = run(c, base(pref_offset_cm=40), 15.0)
    self.assertGreater(out.fade, 0.95)
    self.assertGreater(out.lat_accel_corr, 0.03)

  def test_low_lane_prob_zero(self):
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, left_line_prob=0.2,
                      right_line_prob=0.9), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)

  def test_high_lane_std_zero(self):
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, left_line_std=0.8,
                      right_line_std=0.1), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)

  def test_low_speed_zero(self):
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, v_ego=3.0), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)
    out = run(LateralOffsetCorrector(), base(pref_offset_cm=60, v_ego=2.0), 15.0)
    self.assertEqual(out.delta_curvature, 0.0)

  def test_steering_override_and_lat_inactive_zero(self):
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, steering_pressed=True), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, lat_active=False), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)

  def test_desire_lane_change_yields(self):
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, desire_lane_change_prob=0.6), 2.0)
    self.assertLess(abs(out.lat_accel_corr), 0.01)


class TestClampingAndCaps(unittest.TestCase):
  def test_narrow_lane_target_clamped_and_faded(self):
    # 3.0 m lane: body+margin inset is 1.18 m, so target <= +0.32 m.
    out = run(LateralOffsetCorrector(),
              base(pref_offset_cm=60, left_line_y=-1.5, right_line_y=1.5), 15.0)
    self.assertTrue(out.target_clamped)
    self.assertAlmostEqual(out.target_y, 0.32, places=6)
    # 2.4 m lane: below minimum width, no authority at all.
    out = run(LateralOffsetCorrector(),
              base(pref_offset_cm=60, left_line_y=-1.2, right_line_y=1.2), 15.0)
    self.assertAlmostEqual(out.lat_accel_corr, 0.0, places=3)

  def test_road_edge_clamps_target(self):
    out = run(LateralOffsetCorrector(),
              base(pref_offset_cm=60, right_edge_y=1.3, right_edge_std=0.2), 15.0)
    self.assertTrue(out.target_clamped)
    self.assertAlmostEqual(out.target_y, 1.3 - 0.98 - 0.15, places=6)
    # Uncertain edge (high std) is ignored for clamping.
    out = run(LateralOffsetCorrector(),
              base(pref_offset_cm=60, right_edge_y=1.3, right_edge_std=0.9), 15.0)
    self.assertAlmostEqual(out.target_y, 0.6, places=6)

  def test_lat_accel_cap_at_various_speeds(self):
    for v in (5.0, 8.0, 15.0, 25.0, 35.0):
      out = run(LateralOffsetCorrector(),
                base(pref_offset_cm=60, v_ego=v, left_line_y=-1.0,
                     right_line_y=2.6, model_path_y=0.0,
                     path_dev_near=-0.8, path_dev_far=-0.8), 20.0)
      self.assertLessEqual(abs(out.lat_accel_corr),
                           MAX_LAT_ACCEL_CORR + 1e-9, f'v={v}')
      self.assertAlmostEqual(out.delta_curvature,
                             out.lat_accel_corr / v ** 2, places=9)

  def test_jerk_limit_during_engagement(self):
    c = LateralOffsetCorrector()
    prev, inp = 0.0, base(pref_offset_cm=60, left_line_y=-1.0,
                          right_line_y=2.6, model_path_y=0.0,
                          path_dev_near=-0.8, path_dev_far=-0.8)
    for _ in range(2000):
      out = c.update(inp)
      self.assertLessEqual(abs(out.lat_accel_corr - prev),
                           MAX_LAT_JERK_CORR * DT + 1e-9)
      prev = out.lat_accel_corr

  def test_fade_in_is_slow_fade_out_is_fast(self):
    c = LateralOffsetCorrector()
    out = run(c, base(pref_offset_cm=40), 1.0)
    self.assertLess(out.fade, 0.4)          # ~1 s in, still ramping
    c, _ = engaged()
    out = run(c, base(pref_offset_cm=40, left_blinker=True), 1.0)
    self.assertLess(out.fade, 0.1)          # ~1 s to surrender authority


class TestClosedLoop(unittest.TestCase):
  def _simulate(self, enable_integral, seconds=90.0):
    """Car lateral position y (right+ from lane centre). The model is a
    PD lateral controller biased to hug the right side at y=+0.7; our
    correction is added on top. Geometry fed to the corrector shifts
    with the car, as it would in the device frame."""
    c = LateralOffsetCorrector(centering_at_zero=True, enable_integral=enable_integral)
    y, vy = 0.7, 0.0
    km, cm = 0.12, 0.5     # assumed model lateral stiffness/damping (1/s^2, 1/s)
    for _ in range(int(seconds / DT)):
      inp = base(pref_offset_cm=0, left_line_y=-1.8 - y, right_line_y=1.8 - y,
                 model_path_y=0.7 - y, lane_center_near_y=-y,
                 path_dev_near=0.7, path_dev_far=0.7)
      out = c.update(inp)
      a = km * (0.7 - y) - cm * vy + out.lat_accel_corr
      vy += a * DT
      y += vy * DT
    return y

  def test_integral_overcomes_model_bias(self):
    self.assertLess(abs(self._simulate(enable_integral=True)), 0.15)

  def test_without_integral_only_partial_centering(self):
    # P-only correction reaches a compromise with the biased model --
    # the safe failure mode if integral is disabled / capped too low.
    y = self._simulate(enable_integral=False)
    self.assertGreater(y, 0.25)
    self.assertLess(y, 0.7)


class TestHelpers(unittest.TestCase):
  def test_interp_and_lookahead(self):
    self.assertAlmostEqual(interp_y_at_x([0, 10, 20], [0.0, 1.0, 3.0], 15), 2.0)
    self.assertAlmostEqual(interp_y_at_x([0, 10], [0.0, 1.0], -5), 0.0)
    self.assertIsNone(interp_y_at_x([], [], 5))
    self.assertEqual(lookahead_x(5.0), 12.0)
    self.assertEqual(lookahead_x(20.0), 24.0)
    self.assertEqual(lookahead_x(50.0), 45.0)


class TestShippedDefaults(unittest.TestCase):
  def test_pref_zero_edge_hugging_exactly_zero(self):
    # Default (centering_at_zero=False): pref 0 is bit-exact model choice
    # even when the car hugs the edge.
    out = run(LateralOffsetCorrector(),
              base(pref_offset_cm=0, left_line_y=-2.5, right_line_y=1.1,
                   model_path_y=0.0, path_dev_near=0.7, path_dev_far=0.7), 15.0)
    self.assertEqual(out.delta_curvature, 0.0)
    self.assertEqual(out.lat_accel_corr, 0.0)
    self.assertEqual(out.fade, 0.0)

  def test_inputs_from_model_guards(self):
    cs = SimpleNamespace(vEgo=20.0, leftBlinker=False, rightBlinker=False,
                         steeringPressed=False)
    line = lambda y: SimpleNamespace(x=[0.0, 50.0], y=[y, y])
    model = SimpleNamespace(
      laneLines=[line(-3.6), line(-1.8), line(1.8), line(3.6)],
      laneLineProbs=[0.1, 0.95, 0.95, 0.1], laneLineStds=[0.1] * 4,
      roadEdges=[line(-2.2), line(2.2)], roadEdgeStds=[0.2, 0.2],
      position=SimpleNamespace(x=[0.0, 50.0], y=[0.0, 0.0]),
      meta=SimpleNamespace(desirePrediction=[0.0] * 8, laneChangeState=0),
      action=SimpleNamespace(desiredCurvature=0.0))
    inp = inputs_from_model(model, cs, 20, True)
    self.assertIsNotNone(inp)
    self.assertAlmostEqual(inp.left_line_y, -1.8)
    self.assertAlmostEqual(inp.right_line_y, 1.8)
    # Short/missing model output fails safe (None -> no correction).
    model.laneLines = model.laneLines[:2]
    self.assertIsNone(inputs_from_model(model, cs, 20, True))
    model.laneLines = [line(-3.6), line(-1.8), line(1.8), line(3.6)]
    model.position = SimpleNamespace(x=[], y=[])
    self.assertIsNone(inputs_from_model(model, cs, 20, True))


if __name__ == '__main__':
  unittest.main()
