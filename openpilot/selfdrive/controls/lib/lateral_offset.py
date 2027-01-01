#!/usr/bin/env python3
"""Bounded, yielding lateral-position-preference correction for e2e openpilot.

Pure Python, no dependencies, unit-tested off-car. Wired into controlsd on
this branch: controlsd instantiates LateralOffsetCorrector with
centering_at_zero=False, so the default preference (DrivingLaneOffsetCm=0)
produces exactly zero correction and current behaviour is unchanged; only a
non-zero left/right preference engages the corrector, and only while
openpilot is steering (latActive). The correction is added to the model's
desiredCurvature before clip_curvature, so existing lateral jerk/accel
limits still bound the total demand, and it yields (fades to zero) to lane
changes, blinkers, manoeuvring model paths, low lane-line confidence, and
steering override -- the preference never fights traffic or obstacles.

Idea
----
The driving model outputs ``modelV2.action.desiredCurvature`` and controlsd
passes it (after ``clip_curvature``) to the lateral controller. This module
computes a *small additive* curvature correction:

    desired_curvature_total = model_desired_curvature + delta_curvature

that nudges the car toward ``lane_center + preference_offset`` while
yielding (fading to exactly zero) whenever the model appears to be doing
something deliberate: lane change / blinker, a path that is manoeuvring
relative to the lane (obstacle / oncoming-traffic avoidance), low lane-line
probability, a narrow or implausible lane, low speed, steering override, or
high model lateral acceleration.

Sign conventions (verified in this tree: camera.py device frame,
ldw.py lane-line indices/signs, controlsd.py curvature negation)
-------------------------------------------------------------
* Device frame: x forward, **y to the right**, z down
  (``common/transformations/camera.py``: "device frame is x -> forward,
  y-> right, z -> down").
* Therefore ``modelV2.laneLines[1]`` (left line) has y < 0 and
  ``laneLines[2]`` (right line) has y > 0 for a centred car. LDW relies on
  exactly this: left line "close" iff ``laneLines[1].y[0] > -1.12`` and
  right line close iff ``laneLines[2].y[0] < +1.04``
  (``selfdrive/controls/lib/ldw.py``).
* ``desiredCurvature`` > 0 turns **right** (toward +y): it is derived from
  plan yaw in the z-down device frame (``curv_from_psis`` in
  ``selfdrive/controls/lib/drive_helpers.py``), and controlsd negates the
  steering-angle-derived curvature (positive steer angle = left) to match
  (``controlsd.py``: ``self.curvature = -VM.calc_curvature(...)``).
* Lateral acceleration a_lat = v^2 * curvature, positive to the right.
  Hence delta_curvature = a_lat_correction / v^2, same sign as the desired
  lateral shift. Preference offset > 0 means "right of lane centre".
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Tunables. Treat them as starting points for log-replay tuning, not as
# validated values. Hard cap: |lat accel correction| <= 0.15 m/s^2.
# --------------------------------------------------------------------------

PREF_MIN_CM = -60
PREF_MAX_CM = 60
PREF_STEP_CM = 10

# Half the width of a Model S. The Maverick is narrower, so a little more room is kept to the line than EDGE and LANE say.
CAR_HALF_WIDTH_M = 0.98
LANE_MARGIN_M = 0.20        # min gap kept between body side and lane line
EDGE_MARGIN_M = 0.15        # min gap kept between body side and road edge

# Controller (error e in metres -> lateral acceleration in m/s^2).
# Second-order target dynamics: wn ~ 0.30 rad/s (settles in ~8-12 s),
# zeta ~ 0.7. kp = wn^2, kd = 2*zeta*wn.
KP = 0.09                   # 1/s^2
KD = 0.42                   # 1/s
KI = 0.008                  # 1/s^3, slow integral to overcome model bias
INTEGRAL_CAP = 0.08         # m/s^2, max integral contribution
ERROR_DEADBAND_M = 0.05     # don't fight the model over <5 cm
MAX_LAT_ACCEL_CORR = 0.15   # m/s^2 hard cap on the whole correction
MAX_LAT_JERK_CORR = 0.15    # m/s^3 rate limit on the correction
MAX_DELTA_CURVATURE = 0.01  # 1/m absolute cap (binds only at low speed)

# Filtering / fading time constants (seconds).
ERROR_FILTER_TAU = 0.4
ERROR_RATE_FILTER_TAU = 1.0
FADE_IN_TAU = 3.0           # engage slowly ...
FADE_OUT_TAU = 0.35         # ... disengage fast (asymmetric on purpose)
INTEGRAL_DECAY_TAU = 1.0    # stored bias evaporates quickly while yielding
BLINKER_HOLDOFF_S = 4.0     # cf. LDW's 5 s blinker cooldown

# Fade thresholds.
SPEED_FADE_LO = 4.0         # m/s, zero correction at/below
SPEED_FADE_HI = 8.0         # m/s, full correction at/above
PROB_FADE_LO = 0.30         # min lane-line prob, zero at/below
PROB_FADE_HI = 0.60         # full at/above (LDW treats >0.5 as visible)
STD_FADE_LO = 0.30          # max lane-line std (m), full at/below
STD_FADE_HI = 0.60          # zero at/above
EDGE_STD_MAX = 0.50         # road edge only trusted for clamping below this
LANE_WIDTH_MIN = 2.6        # m, zero below (car + margins cannot fit)
LANE_WIDTH_FULL = 3.0       # m, full at/above
LANE_WIDTH_MAX = 4.8        # m, fade out above (intersection / merged lanes)
LANE_CENTER_MAX = 1.5       # m, |lane centre y| beyond this is implausible
# Yield-to-model geometry: model path deviation from lane centre.
DEV_FULL = 0.9              # m, |deviation| at/below -> full authority
DEV_ZERO = 1.6              # m, |deviation| at/above -> yield completely
MANEUVER_FULL = 0.25        # m, |dev_far - dev_near| at/below -> parallel
MANEUVER_ZERO = 0.70        # m, at/above -> path is crossing the lane, yield
MODEL_LAT_ACCEL_FULL = 2.2  # m/s^2, model demand at/below -> full
MODEL_LAT_ACCEL_ZERO = 3.0  # m/s^2, at/above -> yield (clip_curvature cap)
DESIRE_LANE_CHANGE_MAX = 0.30  # desirePrediction lane-change prob ceiling


def _clamp(x: float, lo: float, hi: float) -> float:
  return lo if x < lo else hi if x > hi else x


def _smoothstep(x: float, lo: float, hi: float) -> float:
  """0 at/below lo, 1 at/above hi, smooth (C1) in between. lo may be > hi
  for an inverted ramp."""
  if lo == hi:
    return 1.0 if x >= hi else 0.0
  t = _clamp((x - lo) / (hi - lo), 0.0, 1.0)
  return t * t * (3.0 - 2.0 * t)


def quantize_pref_cm(pref_cm: float) -> int:
  """Clamp a user preference to -60..+60 cm in 10 cm steps."""
  if not math.isfinite(pref_cm):
    return 0
  steps = round(_clamp(pref_cm, PREF_MIN_CM, PREF_MAX_CM) / PREF_STEP_CM)
  return int(steps * PREF_STEP_CM)


def interp_y_at_x(xs, ys, x_target: float) -> float | None:
  """Linear interpolation of y(x) for model XYZTData-style arrays.

  Returns None if the arrays are unusable. Used by the port layer to sample
  lane lines / road edges / model path at a common lookahead distance.
  """
  try:
    n = min(len(xs), len(ys))
  except TypeError:
    return None
  if n == 0 or not math.isfinite(x_target):
    return None
  if n == 1:
    y = float(ys[0])
    return y if math.isfinite(y) else None
  # x is monotonically increasing in model outputs (X_IDXS / T_IDXS-derived).
  if x_target <= xs[0]:
    y = float(ys[0])
    return y if math.isfinite(y) else None
  for i in range(1, n):
    if x_target <= xs[i]:
      x0, x1 = float(xs[i - 1]), float(xs[i])
      y0, y1 = float(ys[i - 1]), float(ys[i])
      if not (math.isfinite(y0) and math.isfinite(y1)):
        return None
      if x1 == x0:
        return y1
      t = (x_target - x0) / (x1 - x0)
      return y0 + t * (y1 - y0)
  y = float(ys[n - 1])
  return y if math.isfinite(y) else None


def lookahead_x(v_ego: float) -> float:
  """Distance ahead at which lane geometry and model path are compared.

  ~1.2 s of travel, clamped so geometry is neither noise-dominated (too
  near) nor extrapolation-dominated (too far)."""
  return _clamp(1.2 * v_ego, 12.0, 45.0)


@dataclass
class LateralOffsetInputs:
  """All lateral positions in metres, device frame (y right-positive),
  sampled at a common lookahead x (see lookahead_x / interp_y_at_x),
  except the near/far path deviations which are defined below."""
  dt: float                       # s since last update (DT_CTRL = 0.01)
  v_ego: float                    # m/s, carState.vEgo
  pref_offset_cm: float           # user preference, + = right of centre
  lat_active: bool                # carControl.latActive
  left_line_y: float              # laneLines[1].y at lookahead (< 0 centred)
  right_line_y: float             # laneLines[2].y at lookahead (> 0 centred)
  left_line_prob: float           # laneLineProbs[1]
  right_line_prob: float          # laneLineProbs[2]
  model_path_y: float             # position.y at lookahead (model's intent)
  # Lane centre y sampled NEAR the car (~0.3 s ahead). Car offset from
  # lane centre is -lane_center_near_y; this (not the model path) is what
  # the controller regulates, so the error vanishes at the target even if
  # the model permanently intends to be elsewhere. None -> fall back to
  # the lookahead centre (worse on curves).
  # Model path deviation from lane centre, near (~0.4 s ahead) and far
  # (lookahead). dev = path_y - lane_center_y at that x. Their difference
  # distinguishes a parallel-but-biased path (edge hugging: dev_near ~=
  # dev_far, correct it) from a manoeuvring path (obstacle avoidance:
  # dev changes along the horizon, yield). None = unknown -> treat the
  # lookahead deviation as both (no manoeuvre signal).
  lane_center_near_y: float | None = None
  path_dev_near: float | None = None
  path_dev_far: float | None = None
  left_line_std: float | None = None    # laneLineStds[1]
  right_line_std: float | None = None   # laneLineStds[2]
  left_edge_y: float | None = None      # roadEdges[0].y at lookahead
  right_edge_y: float | None = None     # roadEdges[1].y at lookahead
  left_edge_std: float | None = None    # roadEdgeStds[0]
  right_edge_std: float | None = None   # roadEdgeStds[1]
  left_blinker: bool = False            # carState.leftBlinker
  right_blinker: bool = False           # carState.rightBlinker
  lane_change_active: bool = False      # modelV2.meta.laneChangeState != off
  desire_lane_change_prob: float = 0.0  # max(laneChangeLeft, laneChangeRight)
  steering_pressed: bool = False        # carState.steeringPressed (override)
  model_desired_curvature: float = 0.0  # modelV2.action.desiredCurvature


@dataclass
class LateralOffsetOutput:
  delta_curvature: float = 0.0    # 1/m, ADD to model desiredCurvature
  lat_accel_corr: float = 0.0     # m/s^2 actually commanded (post fade/cap)
  fade: float = 0.0               # 0..1 overall authority actually applied
  error_m: float = 0.0            # target_y - model_path_y (pre-filter)
  target_y: float = 0.0           # clamped target lateral position
  lane_center_y: float = 0.0
  lane_width_m: float = 0.0
  target_clamped: bool = False    # preference did not fit inside the lane
  integral: float = 0.0           # m/s^2 integral term state (for logging)
  fade_factors: dict = field(default_factory=dict)  # per-cause, for logging


class LateralOffsetCorrector:
  """Stateful correction computer. Call update() once per control cycle.

  ``centering_at_zero``: if True (default), pref = 0 targets the lane
  centre whenever the model is lane-keeping, and yields to the model when
  it deviates -- this is what fixes edge-hugging at the default setting.
  If False, pref = 0 is bit-exact model choice (zero correction) and only
  a non-zero preference engages the corrector.
  """

  def __init__(self, centering_at_zero: bool = True,
               enable_integral: bool = True):
    self.centering_at_zero = centering_at_zero
    self.enable_integral = enable_integral
    self.reset()

  def reset(self) -> None:
    self._fade = 0.0
    self._error_filt: float | None = None
    self._error_rate_filt = 0.0
    self._integral = 0.0
    self._prev_lat_accel = 0.0
    self._blinker_holdoff = 0.0

  # -- fade computation ----------------------------------------------------

  def _fade_factors(self, inp: LateralOffsetInputs, lane_width: float,
                    lane_center: float) -> dict:
    f = {}
    f['speed'] = _smoothstep(inp.v_ego, SPEED_FADE_LO, SPEED_FADE_HI)
    f['lane_prob'] = _smoothstep(min(inp.left_line_prob, inp.right_line_prob),
                                 PROB_FADE_LO, PROB_FADE_HI)
    stds = [s for s in (inp.left_line_std, inp.right_line_std)
            if s is not None and math.isfinite(s)]
    f['lane_std'] = (_smoothstep(max(stds), STD_FADE_HI, STD_FADE_LO)
                     if stds else 1.0)
    width_fade = _smoothstep(lane_width, LANE_WIDTH_MIN, LANE_WIDTH_FULL)
    if lane_width > LANE_WIDTH_MAX:
      width_fade *= _smoothstep(lane_width, LANE_WIDTH_MAX + 1.2, LANE_WIDTH_MAX)
    f['lane_width'] = width_fade
    f['lane_center'] = _smoothstep(abs(lane_center), LANE_CENTER_MAX + 0.5,
                                   LANE_CENTER_MAX)

    dev_far = inp.path_dev_far
    if dev_far is None:
      dev_far = inp.model_path_y - lane_center
    dev_near = inp.path_dev_near if inp.path_dev_near is not None else dev_far
    # Extreme steady deviation: the model wants to be somewhere else
    # entirely (obstacle, parked car, oncoming traffic). Yield.
    f['deviation'] = _smoothstep(abs(dev_far), DEV_ZERO, DEV_FULL)
    # Path crossing the lane along the horizon: a manoeuvre in progress,
    # even if the lookahead deviation is still small. Yield.
    f['maneuver'] = _smoothstep(abs(dev_far - dev_near),
                                MANEUVER_ZERO, MANEUVER_FULL)
    # Model already demanding near-limit lateral acceleration: don't add.
    model_lat_accel = abs(inp.model_desired_curvature) * inp.v_ego ** 2
    f['model_lat_accel'] = _smoothstep(model_lat_accel,
                                       MODEL_LAT_ACCEL_ZERO,
                                       MODEL_LAT_ACCEL_FULL)
    f['desire'] = _smoothstep(inp.desire_lane_change_prob,
                              DESIRE_LANE_CHANGE_MAX + 0.2,
                              DESIRE_LANE_CHANGE_MAX)
    # Hard gates.
    f['lat_active'] = 1.0 if inp.lat_active else 0.0
    f['blinker'] = 0.0 if (inp.left_blinker or inp.right_blinker
                           or inp.lane_change_active
                           or self._blinker_holdoff > 0.0) else 1.0
    f['steering_override'] = 0.0 if inp.steering_pressed else 1.0
    pref_cm = quantize_pref_cm(inp.pref_offset_cm)
    f['preference'] = 0.0 if (pref_cm == 0 and not self.centering_at_zero) else 1.0
    return f

  # -- main update ----------------------------------------------------------

  def update(self, inp: LateralOffsetInputs) -> LateralOffsetOutput:
    out = LateralOffsetOutput()
    dt = inp.dt if (math.isfinite(inp.dt) and inp.dt > 0) else 0.01
    dt = min(dt, 0.1)  # a stalled loop must not produce a jump

    required = (inp.v_ego, inp.left_line_y, inp.right_line_y,
                inp.left_line_prob, inp.right_line_prob, inp.model_path_y)
    if (not all(isinstance(v, (int, float)) and math.isfinite(v) for v in required)
            or inp.right_line_y <= inp.left_line_y):
      # Fail safe: no correction, and forget stored bias.
      self.reset()
      out.fade_factors = {'invalid_input': 0.0}
      return out

    if inp.steering_pressed:
      # The driver's hands end it at once, with no fade that works against them
      self.reset()
      out.fade_factors = {'steering_override': 0.0}
      return out

    if inp.left_blinker or inp.right_blinker or inp.lane_change_active:
      self._blinker_holdoff = BLINKER_HOLDOFF_S
    elif self._blinker_holdoff > 0.0:
      self._blinker_holdoff = max(0.0, self._blinker_holdoff - dt)

    lane_center = 0.5 * (inp.left_line_y + inp.right_line_y)
    lane_width = inp.right_line_y - inp.left_line_y
    out.lane_center_y = lane_center
    out.lane_width_m = lane_width

    # Target: lane centre + preference, clamped so the car body keeps a
    # margin from both lane lines and (when confidently seen) road edges.
    pref_m = quantize_pref_cm(inp.pref_offset_cm) / 100.0
    lo = inp.left_line_y + CAR_HALF_WIDTH_M + LANE_MARGIN_M
    hi = inp.right_line_y - CAR_HALF_WIDTH_M - LANE_MARGIN_M
    if (inp.left_edge_y is not None and math.isfinite(inp.left_edge_y)
            and (inp.left_edge_std is not None and inp.left_edge_std < EDGE_STD_MAX)):
      lo = max(lo, inp.left_edge_y + CAR_HALF_WIDTH_M + EDGE_MARGIN_M)
    if (inp.right_edge_y is not None and math.isfinite(inp.right_edge_y)
            and (inp.right_edge_std is not None and inp.right_edge_std < EDGE_STD_MAX)):
      hi = min(hi, inp.right_edge_y - CAR_HALF_WIDTH_M - EDGE_MARGIN_M)
    desired_target = lane_center + pref_m
    if lo <= hi:
      target_y = _clamp(desired_target, lo, hi)
    else:
      # No position satisfies the margins (very narrow lane): aim at the
      # centre of the available space; the lane_width fade will normally
      # have removed authority anyway.
      target_y = _clamp(desired_target, min(lo, hi), max(lo, hi))
    out.target_y = target_y
    out.target_clamped = target_y != desired_target

    # Regulate the CAR's position in the lane: error = (clamped preference
    # relative to lane centre) - (car offset from lane centre). Sampling
    # the centre near the car avoids double-counting road curvature, which
    # the model's curvature already handles; the model's intent enters
    # only through the yield fades, not the error. (Regulating
    # target-minus-model-path instead would never reach zero error while
    # the model is biased, and would push the car past the target until
    # the model's own lateral stiffness cancelled the correction.)
    center_near = inp.lane_center_near_y
    if center_near is None or not math.isfinite(center_near):
      center_near = lane_center
    error = (target_y - lane_center) + center_near
    out.error_m = error

    # Filter error and its rate (model runs at 20 Hz, control at 100 Hz,
    # so raw differences are mostly quantisation/jitter).
    if self._error_filt is None:
      self._error_filt = error
      self._error_rate_filt = 0.0
    else:
      alpha = 1.0 - math.exp(-dt / ERROR_FILTER_TAU)
      prev = self._error_filt
      self._error_filt += alpha * (error - self._error_filt)
      raw_rate = (self._error_filt - prev) / dt
      alpha_r = 1.0 - math.exp(-dt / ERROR_RATE_FILTER_TAU)
      self._error_rate_filt += alpha_r * (raw_rate - self._error_rate_filt)

    # Fade: product of per-cause factors, then asymmetric smoothing --
    # authority is surrendered ~10x faster than it is (re)gained.
    factors = self._fade_factors(inp, lane_width, lane_center)
    out.fade_factors = factors
    fade_target = 1.0
    for v in factors.values():
      fade_target *= v
    tau = FADE_IN_TAU if fade_target > self._fade else FADE_OUT_TAU
    self._fade += (1.0 - math.exp(-dt / tau)) * (fade_target - self._fade)
    if fade_target == 0.0 and self._fade < 1e-3:
      self._fade = 0.0
    out.fade = self._fade

    # PD + slow integral on the (deadbanded) error.
    e = self._error_filt
    e_db = math.copysign(max(0.0, abs(e) - ERROR_DEADBAND_M), e)
    if self.enable_integral:
      if self._fade > 0.8 and not out.target_clamped:
        # Anti-windup: only integrate at (near) full authority, and not
        # while the target is clamped (error there is not achievable).
        self._integral = _clamp(self._integral + KI * e_db * dt,
                                -INTEGRAL_CAP, INTEGRAL_CAP)
      elif self._fade < 0.5:
        # Yielding: stored bias must not fight the model's manoeuvre.
        self._integral *= math.exp(-dt / INTEGRAL_DECAY_TAU)
    else:
      self._integral = 0.0
    out.integral = self._integral

    lat_accel = KP * e_db + KD * self._error_rate_filt + self._integral
    lat_accel = _clamp(lat_accel, -MAX_LAT_ACCEL_CORR, MAX_LAT_ACCEL_CORR)
    lat_accel *= self._fade

    # Jerk-limit the correction itself so engagement/fade transients are
    # imperceptible and never step the steering demand.
    max_delta = MAX_LAT_JERK_CORR * dt
    lat_accel = _clamp(lat_accel, self._prev_lat_accel - max_delta,
                       self._prev_lat_accel + max_delta)
    self._prev_lat_accel = lat_accel
    out.lat_accel_corr = lat_accel

    if inp.v_ego > 1.0:
      out.delta_curvature = _clamp(lat_accel / inp.v_ego ** 2,
                                   -MAX_DELTA_CURVATURE, MAX_DELTA_CURVATURE)
    else:
      out.delta_curvature = 0.0
    return out


def inputs_from_model(model_v2, car_state, pref_offset_cm: float,
                      lat_active: bool, dt: float = 0.01) -> LateralOffsetInputs | None:
  """Adapter for controlsd (duck-typed, no cereal import). ``model_v2`` is
  modelV2, ``car_state`` is carState. Returns None if the model message is
  too short/malformed to trust -- caller must then apply zero correction.

  Lane line indices: [1] = left, [2] = right (ldw.py, fill_model_msg.py
  fill_lane_line_meta). Road edge indices [0] = left, [1] = right are
  assumed by analogy with fill order in fill_model_msg.py -- VERIFY against
  a logged drive before relying on edge clamping (edges only ever tighten
  the target clamp, and only when roadEdgeStd < EDGE_STD_MAX).
  Desire indices: laneChangeLeft = 3, laneChangeRight = 4 (log.capnp
  enum Desire); laneChangeState off = 0.
  """
  try:
    if len(model_v2.laneLines) < 3 or len(model_v2.laneLineProbs) < 3:
      return None
    if len(model_v2.position.x) == 0 or len(model_v2.position.y) == 0:
      return None
    v = float(car_state.vEgo)
    if not math.isfinite(v):
      return None
    x_far = lookahead_x(v)
    x_near = _clamp(0.4 * v, 5.0, 15.0)
    x_center = _clamp(0.3 * v, 4.0, 10.0)

    def line_y(i, x):
      return interp_y_at_x(model_v2.laneLines[i].x, model_v2.laneLines[i].y, x)

    def edge_y(i, x):
      if len(model_v2.roadEdges) <= i:
        return None
      return interp_y_at_x(model_v2.roadEdges[i].x, model_v2.roadEdges[i].y, x)

    def path_y(x):
      return interp_y_at_x(model_v2.position.x, model_v2.position.y, x)

    def dev(x):
      l, r, p = line_y(1, x), line_y(2, x), path_y(x)
      if l is None or r is None or p is None:
        return None
      return p - 0.5 * (l + r)

    left_far, right_far, path_far = line_y(1, x_far), line_y(2, x_far), path_y(x_far)
    if left_far is None or right_far is None or path_far is None:
      return None

    desire = model_v2.meta.desirePrediction
    desire_lc = max(desire[3], desire[4]) if len(desire) > 4 else 0.0

    def opt(seq, i):
      return float(seq[i]) if len(seq) > i else None

    left_center, right_center = line_y(1, x_center), line_y(2, x_center)
    center_near = None
    if left_center is not None and right_center is not None:
      center_near = 0.5 * (left_center + right_center)

    return LateralOffsetInputs(
      dt=dt, v_ego=v, pref_offset_cm=pref_offset_cm, lat_active=lat_active,
      left_line_y=left_far, right_line_y=right_far,
      left_line_prob=float(model_v2.laneLineProbs[1]),
      right_line_prob=float(model_v2.laneLineProbs[2]),
      model_path_y=path_far,
      lane_center_near_y=center_near,
      path_dev_near=dev(x_near), path_dev_far=dev(x_far),
      left_line_std=opt(model_v2.laneLineStds, 1),
      right_line_std=opt(model_v2.laneLineStds, 2),
      left_edge_y=edge_y(0, x_far), right_edge_y=edge_y(1, x_far),
      left_edge_std=opt(model_v2.roadEdgeStds, 0),
      right_edge_std=opt(model_v2.roadEdgeStds, 1),
      left_blinker=bool(car_state.leftBlinker),
      right_blinker=bool(car_state.rightBlinker),
      # a capnp enum can't be an int(), .raw is its number
      lane_change_active=getattr(model_v2.meta.laneChangeState, 'raw', model_v2.meta.laneChangeState) != 0,
      desire_lane_change_prob=float(desire_lc),
      steering_pressed=bool(car_state.steeringPressed),
      model_desired_curvature=float(model_v2.action.desiredCurvature),
    )
  except (AttributeError, IndexError):  # other errors go to controlsd, which tells the driver that the setting is off
    return None
