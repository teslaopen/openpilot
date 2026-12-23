"""Turn logged speed tests into how the car answers cruise steps.

Input is what a log holds: exact speed, set speed and the times of our stalk
frames. Output is the response of each test and one set of values for the
cruise model in cruise_tune.py. numpy only, runs on the comma.

The model: stock cruise accelerates by so much per mph that the set speed is
away from the car's speed, after a delay and a lag, up to a limit.
"""
import math
from dataclasses import dataclass, field

import numpy as np

MPS_PER_MPH = 0.44704
FIT_DT = 0.05
STEP_BUTTONS = {16: 1, 32: -1, 8: -5}

# name: (first guess, min, max). Same limits as cruise_tune.py
MODEL = {
  "gain_up": (0.30, 0.10, 0.80),
  "gain_down": (0.30, 0.10, 0.80),
  "delay_s": (0.30, 0.0, 1.5),
  "lag_s": (0.70, 0.1, 3.0),
  "max_up": (1.5, 0.3, 1.5),
  "max_down": (1.5, 0.3, 1.5),
}
NAMES = tuple(MODEL)
# A limit only counts as measured if it explains the speed this much better
LIMIT_GAIN = 0.85
GOOD_FIT_MPH = 0.25
# Steps closer together than this ripple (peak to peak) feel like one change
SMOOTH_RIPPLE = 0.10  # m/s^2


@dataclass
class Run:
  """One test from the log. Speeds in mph, times in seconds from the start of the test."""
  test: int
  t: np.ndarray
  v: np.ndarray
  set_speed: np.ndarray
  taps: list            # (time, button)
  reason: str = "none"  # "none": finished
  unit: float = 1.0     # cluster units per mph
  when: str = ""


@dataclass
class Response:
  test: int
  readback_s: float | None = None  # step sent -> cluster shows it
  delay_s: float | None = None     # step sent -> a tenth of the change
  rise_s: float | None = None      # 10% to 90% of the change
  overshoot_mph: float | None = None
  peak_accel: float = 0.0          # m/s^2
  peak_jerk: float = 0.0           # m/s^3
  ripple: float | None = None      # m/s^2, how uneven the change was between the first and last step
  period_s: float | None = None    # bang-bang
  swing_mph: float | None = None   # bang-bang


@dataclass
class Fit:
  values: dict = field(default_factory=dict)      # only what the tests really measured
  spread: dict = field(default_factory=dict)      # plus or minus, two standard deviations
  error_mph: float = float("nan")
  ok: bool = False
  why: str = ""


def smooth_derivatives(t, v, window=0.6):
  """Speed (m/s), acceleration and jerk from a sliding cubic fit."""
  dt = float(np.median(np.diff(t)))
  half = max(3, int(round(window / 2 / dt)))
  x = np.arange(-half, half + 1) * dt
  coeffs = np.linalg.pinv(np.vander(x, 4, increasing=True))
  padded = np.concatenate([np.full(half, v[0]), v, np.full(half, v[-1])])
  out = [np.convolve(padded, coeffs[k][::-1], mode="valid") * f * MPS_PER_MPH for k, f in ((0, 1), (1, 1), (2, 2))]
  for k in (1, 2):  # the padding is not data
    out[k][:half] = out[k][half] if len(v) > 2 * half else 0.0
    out[k][-half:] = out[k][-half - 1] if len(v) > 2 * half else 0.0
  return out


def _changes(run):
  """(time, new set speed) for every change on the cluster."""
  i = np.flatnonzero(np.diff(run.set_speed)) + 1
  return [(float(run.t[k]), float(run.set_speed[k])) for k in i]


def set_timeline(run):
  """When each step was sent, with the set speed it brought. Falls back to the cluster's own times."""
  changes = _changes(run)
  used, points, lags = 0, [], []
  for time, _ in run.taps:
    while used < len(changes) and changes[used][0] < time - 0.02:
      points.append(changes[used])  # a change we did not send
      used += 1
    if used < len(changes) and changes[used][0] - time < 1.2:
      points.append((time, changes[used][1]))
      lags.append(changes[used][0] - time)
      used += 1
  points += changes[used:]
  return points, (float(np.median(lags)) if lags else None)


def _set_integral(run, points):
  """Integral of the set speed, so that a delay can be any fraction of a sample."""
  times = np.array([-1e3] + [p[0] for p in points] + [1e4])
  values = np.array([run.set_speed[0]] + [p[1] for p in points])
  area = np.concatenate([[0.0], np.cumsum(values * np.diff(times))])
  return lambda x: np.interp(x, times, area)


def simulate(values, integral, t, v0, a0, offset=0.0):
  """Speed (mph) of the modelled car at times t (FIT_DT apart)."""
  delay, lag = values["delay_s"], max(values["lag_s"], FIT_DT)
  set_speed = (integral(t + FIT_DT - delay) - integral(t - delay)) / FIT_DT + offset
  gain_up, gain_down, max_up, max_down = (values[k] for k in ("gain_up", "gain_down", "max_up", "max_down"))
  keep = math.exp(-FIT_DT / lag)
  v, a = v0, a0
  out = np.empty(len(t))
  for i, s in enumerate(set_speed.tolist()):
    out[i] = v
    error = s - v
    want = min(error * gain_up, max_up) if error > 0 else max(error * gain_down, -max_down)
    new = want + (a - want) * keep
    v += (a + new) / 2 / MPS_PER_MPH * FIT_DT
    a = new
  return out


class _Problem:
  def __init__(self, runs):
    self.runs = []
    for run in runs:
      points, _ = set_timeline(run)
      t = np.arange(0.0, run.t[-1], FIT_DT)
      v = np.interp(t, run.t, np.convolve(np.pad(run.v, 5, mode="edge"), np.ones(11) / 11, mode="valid"))
      _, accel, _ = smooth_derivatives(run.t, run.v, 1.0)
      self.runs.append((_set_integral(run, points), t, v, float(accel[0]), float(run.v[:50].mean() - run.set_speed[0])))

  def residual(self, params, names, fixed):
    values = {**fixed, **dict(zip(names, params, strict=False))}
    out = []
    for i, (integral, t, v, a0, _) in enumerate(self.runs):
      offset, v0 = params[len(names) + 2 * i], params[len(names) + 2 * i + 1]
      out.append(simulate(values, integral, t, v0, a0, offset) - v)
    return np.concatenate(out)

  def solve(self, names, fixed):
    low = np.array([MODEL[n][1] for n in names])
    high = np.array([MODEL[n][2] for n in names])
    extra = [x for _, _, v, _, offset in self.runs for x in (offset, v[0])]
    params = np.array([fixed.get(n, MODEL[n][0]) for n in names] + extra)
    n = len(names)
    steps = np.concatenate([np.full(n, 0.01), np.full(len(extra), 0.02)])

    def clip(p):
      return np.concatenate([np.clip(p[:n], low, high), p[n:]])

    params = clip(params)
    res = self.residual(params, names, fixed)
    cost, damp, jac = float(res @ res), 1e-2, None
    for _ in range(40):
      jac = np.empty((len(res), len(params)))
      for k in range(len(params)):
        moved = params.copy()
        moved[k] += steps[k] if k >= n or moved[k] + steps[k] <= high[k] else -steps[k]
        jac[:, k] = (self.residual(moved, names, fixed) - res) / (moved[k] - params[k])
      normal, gradient = jac.T @ jac, jac.T @ res
      improved = False
      for _ in range(8):
        change = np.linalg.solve(normal + damp * np.diag(np.diag(normal) + 1e-9), -gradient)
        trial = clip(params + change)
        trial_res = self.residual(trial, names, fixed)
        trial_cost = float(trial_res @ trial_res)
        if trial_cost < cost:
          improved = cost - trial_cost > 1e-5 * cost
          params, res, cost, damp = trial, trial_res, trial_cost, max(damp / 5, 1e-7)
          break
        damp *= 4
      if not improved:
        break
    # neighbouring samples are not independent: count one per second
    freedom = max(1.0, len(res) * FIT_DT - len(params))
    sigma2 = cost * FIT_DT / freedom
    var = np.diag(np.linalg.pinv(jac.T @ jac * FIT_DT)) * sigma2
    spread = np.where(var > 0, 2 * np.sqrt(np.maximum(var, 0)), np.inf)
    return dict(zip(names, params, strict=False)), dict(zip(names, spread, strict=False)), cost, len(res)


def fit(runs):
  """One set of values for all finished (or nearly finished) runs."""
  runs = [r for r in runs if len(r.taps) > 0 and r.t[-1] > 6.0]
  ups = any(STEP_BUTTONS.get(b, 0) > 0 for r in runs for _, b in r.taps)
  downs = any(STEP_BUTTONS.get(b, 0) < 0 for r in runs for _, b in r.taps)
  if not runs or not (ups and downs):
    return Fit(why="No test with steps down and up yet")
  problem = _Problem(runs)
  base = ("gain_up", "gain_down", "delay_s", "lag_s")
  limits = {"max_up": MODEL["max_up"][2], "max_down": MODEL["max_down"][2]}
  values, spread, cost, count = problem.solve(base, limits)
  # Does a limit on acceleration explain the speed better?
  for name in ("max_down", "max_up"):
    names = tuple(k for k in values if k not in limits) + tuple(k for k in values if k in limits) + (name,)
    start = {**limits, **values, name: 0.6}
    trial, trial_spread, trial_cost, _ = problem.solve(names, start)
    if trial_cost < LIMIT_GAIN * cost and trial[name] < MODEL[name][2] * 0.95:
      values, spread, cost = trial, trial_spread, trial_cost
  error = math.sqrt(cost / count)
  result = Fit(values={k: float(v) for k, v in values.items()}, spread={k: float(v) for k, v in spread.items()}, error_mph=error)
  stuck = [k for k in base if values[k] >= MODEL[k][2] * 0.99 or (values[k] <= MODEL[k][1] * 1.01 and k != "delay_s")]
  if error > GOOD_FIT_MPH:
    result.why = f"The car did not behave like the model ({error:.2f} mph off). Hills or wind? Repeat on a flat road"
  elif stuck:
    result.why = f"{stuck[0]} ended at its limit. Repeat the tests"
  elif any(spread[k] > 0.35 * max(values[k], 0.3) for k in base):
    result.why = "Too few tests to be sure. Run more of them"
  else:
    result.ok = True
  return result


def response(run):
  """What happened in one run, without any model."""
  out = Response(test=run.test)
  points, out.readback_s = set_timeline(run)
  _, accel, jerk = smooth_derivatives(run.t, run.v)
  out.peak_accel, out.peak_jerk = float(np.max(np.abs(accel))), float(np.max(np.abs(jerk)))
  if not points:
    return out
  first = points[0][0]
  # the first run of steps in one direction, up to the next change of direction
  direction = np.sign(points[0][1] - run.set_speed[0])
  last, end, value = points[0][0], run.t[-1], points[0][1]
  for time, new in points[1:]:
    if np.sign(new - value) != direction:
      end = time
      break
    last, value = time, new
  part = (run.t >= first) & (run.t < end)
  t, v = run.t[part], np.convolve(np.pad(run.v, 10, mode="edge"), np.ones(21) / 21, mode="valid")[part]
  if len(t) < 100:
    return out
  start, change = v[0], value - run.set_speed[0]
  moved = (v - start) / change
  low, high = np.flatnonzero(moved >= 0.1), np.flatnonzero(moved >= 0.9)
  if len(low):
    out.delay_s = float(t[low[0]] - first)
  if len(low) and len(high):
    out.rise_s = float(t[high[0]] - t[low[0]])
    settled = float(v[-50:].mean())
    out.overshoot_mph = float(max(0.0, np.max((v - settled) * direction)))
  middle = (run.t >= first + 2.0) & (run.t <= last + 0.5)
  if last - first >= 3.0 and np.sum(middle) > 100:
    out.ripple = float(np.max(accel[middle]) - np.min(accel[middle]))
  return out


def bang_bang(run):
  """Relay test: period and size of the swing, and the PI values the textbook gives for them."""
  points, _ = set_timeline(run)
  turns, value, direction = [], run.set_speed[0], 0.0
  for time, new in points:
    now = np.sign(new - value)
    if now != direction and direction != 0:
      turns.append(time)
    direction, value = now, new
  if len(turns) < 3:
    return None
  period = 2 * float(np.diff(turns).mean())
  part = (run.t >= turns[0]) & (run.t <= turns[-1])
  swing = float(np.max(run.v[part]) - np.min(run.v[part]))
  half_step = (float(np.max(run.set_speed)) - float(np.min(run.set_speed))) / 2
  if swing <= 0.05 or half_step <= 0:
    return None
  ultimate = 4 * half_step / (math.pi * swing / 2)
  # Tyreus-Luyben: the gentle version of Ziegler-Nichols
  return {"period_s": period, "swing_mph": swing, "kp": ultimate / 3.2, "ti_s": 2.2 * period}


def _train(values, size, gap, near, count):
  """Steady slowing by equal steps: (acceleration after settling, time per step)."""
  full = {**{k: MODEL[k][2] for k in ("max_up", "max_down")}, **values}
  delay, lag = full["delay_s"], full["lag_s"]
  dt, v, a, s, wait, sent = 0.01, 60.0, 0.0, 60.0, 1e9, 0
  queue, accel, times, t = [], [], [], 0.0
  shown = s
  while sent < count and t < 200.0:
    wait += dt
    if (near is None and wait >= gap - 1e-9) or (near is not None and v - s <= near and wait > 0.2):
      s -= size
      queue.append((t + delay, s))
      wait, sent = 0.0, sent + 1
      times.append(t)
    while queue and queue[0][0] <= t:
      shown = queue.pop(0)[1]
    error = shown - v
    want = min(error * full["gain_up"], full["max_up"]) if error > 0 else max(error * full["gain_down"], -full["max_down"])
    a += (want - a) * dt / (lag + dt)
    v += a / MPS_PER_MPH * dt
    t += dt
    accel.append(a)
  late = slice(int(times[count // 2] / dt), int(times[-1] / dt))
  return np.array(accel[late]), (times[-1] - times[count // 2]) / (count - 1 - count // 2)


def step_timing(values):
  """Timing that follows from the fitted car: the slowest smooth 1 mph taps, and when to send the next 5."""
  out = {}
  for gap in np.arange(3.0, 0.25, -0.1):
    accel, _ = _train(values, 1, float(gap), None, 16)
    if np.ptp(accel) <= SMOOTH_RIPPLE:
      out["tap_gap_s"] = round(float(gap), 1)
      out["tap_ripple"] = float(np.ptp(accel))
      break
  if "max_down" not in values:  # 5 mph steps run into that limit, so a guess would be worthless
    return out
  best = None
  for near in np.arange(0.5, 5.01, 0.25):
    accel, every = _train(values, 5, None, float(near), 10)
    if len(accel) < 10:
      continue
    ripple = float(np.ptp(accel))
    if best is None or ripple < best[1] - 0.005:
      best = (float(near), ripple, every, float(accel.mean()))
  if best is not None:
    out.update(five_near_mph=best[0], five_ripple=best[1], five_every_s=round(best[2], 1), five_accel=round(best[3], 2))
  return out
