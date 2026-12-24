"""Lamps, rain and the beam decision, on made-up pictures."""
import math
from itertools import pairwise
from types import SimpleNamespace

import numpy as np
import pytest

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.selfdrive.glass.beams import CLEAR_TIME, MAX_CLEAR_TIME, BeamJudge, beams_for_car
from openpilot.selfdrive.glass.glassd import Glass, horizon_row, planes
from openpilot.selfdrive.glass.lights import MAX_SPOTS, find_lamps
from openpilot.selfdrive.glass.rain import MIN_WIPE_GAP, WiperTimer, reduce

W, H, F = 1928, 1208, 2648.0     # comma 3X road camera
DEG = F * math.tan(math.radians(1))
HORIZON = H / 2


def night():
  rng = np.random.default_rng(0)
  return rng.integers(8, 24, (H, W), dtype=np.uint8), np.full((H // 2, W // 2), 128, dtype=np.uint8)


def disc(y, v, right, up, size, white=250, red=0, glow=True):
  """A lamp: degrees right of the middle and above the horizon, degrees wide."""
  rows, cols = np.mgrid[:H, :W]
  far = np.hypot(cols - (W / 2 + right * DEG), rows - (HORIZON - up * DEG)) / (size * DEG / 2)
  if glow:
    y[:] = np.maximum(y, (white * np.exp(-np.maximum(far - 1, 0) * 1.2)).astype(np.uint8))
  y[far <= 1] = white
  if red:
    v[far[::2, ::2] <= 1] = 128 + red


# --- lamps ---

def test_empty_road():
  assert find_lamps(*night(), HORIZON, F) == ([], False)


@pytest.mark.parametrize("distance,size", [(50, .2), (150, .1), (400, .06)])
def test_headlights(distance, size):
  y, v = night()
  down = -math.degrees(math.atan(.6 / distance))
  for x in (-3 - .8 / distance * 57, -3 + .8 / distance * 57):
    disc(y, v, x, down, size)
  spots, crowded = find_lamps(y, v, HORIZON, F)
  assert spots and not crowded and not any(s.red for s in spots)
  assert all(abs(s.x + 3) < 1.5 and abs(s.y - down) < .3 for s in spots)


def test_dim_tail_light_counts_by_its_color():
  y, v = night()
  disc(y, v, 1, -.3, .12, white=120, red=60)
  assert [s.red for s in find_lamps(y, v, HORIZON, F)[0]] == [True]
  y, v = night()
  disc(y, v, 1, -.3, .12, white=120)
  assert not find_lamps(y, v, HORIZON, F)[0]


def test_lane_line_and_overhead_sign_are_not_lamps():
  y, v = night()
  y[int(HORIZON + .8 * DEG):int(HORIZON + 1.8 * DEG), 900:910] = 240
  assert not find_lamps(y, v, HORIZON, F)[0]
  y, v = night()
  y[int(HORIZON - 1.0 * DEG):int(HORIZON - .5 * DEG), 1100:1140] = 240
  assert not find_lamps(y, v, HORIZON, F)[0]


def test_lit_up_place_is_crowded():
  y, v = night()
  y[int(HORIZON):int(HORIZON) + 40:4, ::12] = 255
  assert (y == 255).sum() > MAX_SPOTS
  assert find_lamps(y, v, HORIZON, F) == ([], True)


def test_horizon_follows_the_mounting_angle():
  assert abs(horizon_row([0, 0, 0], F, H) - H / 2) < 1e-6
  # settings screens call a positive pitch "down": the horizon is then higher in the picture
  assert horizon_row([0, .03, 0], F, H) == pytest.approx(H / 2 - F * math.tan(.03))
  assert horizon_row([0, -.03, 0], F, H) == pytest.approx(H / 2 + F * math.tan(.03))


# --- beams ---

def run(judge, t0, seconds, **kw):
  out = []
  for i in range(int(seconds * 5)):
    out.append(judge.update(t0 + i / 5, **{"exposure": 100, "lamps": False, "lead": False, "v_ego": 25, **kw})[0])
  return out


def test_low_until_the_road_is_free_for_a_while():
  j = BeamJudge()
  out = run(j, 0, 10)
  assert out[0] == "dip" and out.index("clear") == pytest.approx(CLEAR_TIME * 5, abs=1)
  assert run(j, 10, 1, lamps=True)[1:] == ["dip"] * 4       # two pictures: 0.4 s
  assert run(j, 20, 30)[-1] == "clear"


def test_one_bright_picture_does_not_dip():
  j = BeamJudge()
  run(j, 0, 10)
  assert j.update(10, 100, True, False, 25)[0] == "clear" and j.update(10.2, 100, False, False, 25)[0] == "clear"


@pytest.mark.parametrize("why", [{"lead": True}, {"v_ego": 5}, {"raining": True}, {"camera_ok": False}, {"exposure": 15}])
def test_every_doubt_means_low(why):
  j = BeamJudge()
  run(j, 0, 10)
  assert set(run(j, 10, 5, **why)) == {"dip"}


def test_daylight_asks_for_nothing():
  assert set(run(BeamJudge(), 0, 20, exposure=1, lamps=True)) == {"none"}


def test_does_not_keep_blinking_at_a_reflector():
  j, t, waits = BeamJudge(), 0., []
  for _ in range(7):
    start = t
    while j.update(t, 100, False, False, 25)[0] != "clear":
      t += .2
    waits.append(t - start)
    for _ in range(3):
      t += .2
      j.update(t, 100, True, False, 25)
    t += .2
  assert all(b > a - .3 for a, b in pairwise(waits)) and waits[-1] == pytest.approx(MAX_CLEAR_TIME, abs=1)


def test_camera_process_gone():
  assert beams_for_car("none", False, False) == "none"      # never ran: switch is off
  assert beams_for_car("clear", True, False) == "dip"
  assert beams_for_car("none", True, False) == "none"       # daylight
  assert beams_for_car("clear", True, True) == "clear"


# --- rain ---

FINE = (26 * 4, 40 * 4)


class Road:
  """A textured scene that flows past, with drops that stay on the glass."""
  def __init__(self):
    self.rng = np.random.default_rng(3)
    big = self.rng.uniform(85, 115, (FINE[0], 4000))
    k = np.ones(9) / 9
    self.scene = np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 1, big)
    self.drops, self.k = [], 0

  def picture(self):
    self.k += 1
    off = (self.k * 3) % 3000
    img = self.scene[:, off:off + FINE[1]] + self.rng.normal(0, 1, FINE)
    rows, cols = np.mgrid[:FINE[0], :FINE[1]]
    for r, c, s, gain in self.drops:
      img = img * (1 + (gain - 1) * (np.hypot(rows - r, cols - c) < s))
    return img.astype(np.float32)

  def drop(self):
    self.drops.append((self.rng.uniform(15, FINE[0] - 15), self.rng.uniform(15, FINE[1] - 15), self.rng.uniform(9, 13), .6))


def test_dry_glass_never_wipes():
  road, timer = Road(), WiperTimer()
  assert not any(timer.update(i / 20, road.picture()) for i in range(20 * 60))
  assert not timer.raining


def test_drops_wipe_and_a_clean_glass_stops():
  road, timer, wipes = Road(), WiperTimer(), []
  for i in range(20 * 40):
    if i % 20 == 0 and 60 < i:
      road.drop()
    if timer.update(i / 20, road.picture()):
      wipes.append(i / 20)
      road.drops.clear()
  assert 3 <= len(wipes) <= 14 and timer.raining
  assert min(np.diff(wipes)) >= MIN_WIPE_GAP
  assert not any(timer.update(i / 20, road.picture()) for i in range(20 * 45, 20 * 75))


def test_reduce_keeps_brightness():
  y = np.full((H, W), 77, dtype=np.uint8)
  fine = reduce(y, F)
  assert fine.shape[0] % 4 == 0 and fine.shape[1] % 4 == 0 and np.allclose(fine, 77)


# --- the process ---

class SM(dict):
  def __init__(self, **kw):
    cal = log.ExtrinsicsCalibration.Status.calibrated
    super().__init__(carState=SimpleNamespace(vEgo=25., preapBody=SimpleNamespace(driverWipes=0, inDrive=True)),
                     narrowRoadCameraState=SimpleNamespace(exposureValPercent=100.),
                     extrinsicsCalibration=SimpleNamespace(calStatus=cal, rpyCalib=[0., 0., 0.]),
                     modelV2=SimpleNamespace(leadsV3=[SimpleNamespace(prob=0.)]), radarState=SimpleNamespace(leadOne=SimpleNamespace(present=False)))
    self.alive = dict.fromkeys(self, True)


def test_process_step():
  glass, sm = Glass(), SM()
  dark, lit = night(), night()
  disc(*lit, 2, -.3, .15)
  def go(n, pic, t0, **kw):
    msgs = [glass.step(sm, *pic, t0 + i / 20, F, kw.get("wipers", False), kw.get("beams", True)) for i in range(n)]
    return [m.glassState for m in msgs if m is not None]
  a = go(80, dark, 0)
  assert len(a) == 20 and str(a[0].beams) == "dip" and str(a[-1].beams) == "clear"
  b = go(12, lit, 4)
  assert str(b[-1].beams) == "dip" and str(b[-1].reason) == "lamps" and b[-1].lamps >= 1
  sm["extrinsicsCalibration"].calStatus = log.ExtrinsicsCalibration.Status.uncalibrated
  assert str(go(4, dark, 5)[-1].reason) == "camera"
  assert str(go(4, dark, 6, beams=False)[-1].beams) == "none"


def test_planes_of_a_padded_nv12_buffer():
  h, w, stride, uv_offset = 8, 12, 16, 16 * 10
  data = np.zeros(uv_offset + stride * h // 2, dtype=np.uint8)
  data[:stride * h].reshape(h, stride)[:, :w] = 5
  uv = data[uv_offset:].reshape(h // 2, stride)
  uv[:, 0:w:2], uv[:, 1:w:2] = 100, 200
  y, v = planes(SimpleNamespace(data=data.tobytes(), stride=stride, height=h, width=w, uv_offset=uv_offset))
  assert y.shape == (h, w) and (y == 5).all() and v.shape == (h // 2, w // 2) and (v == 200).all()


def test_off_by_default():
  params = Params()
  assert not params.get_bool("NAPAutoWipers") and not params.get_bool("NAPAutoBeams")
