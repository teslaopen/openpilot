"""Rain on the windshield, from the road camera.

A drop on the glass is a few centimetres from the lens, so the camera sees a
soft round smudge several degrees wide. Compared with the road it is odd in two
ways: it is there from one picture to the next, and then it does not move. The
scene never does both, so drops are counted as they land. Water that is already
there looks too much like scenery to be told apart.
"""
from collections import deque

import numpy as np

CELL = 1.0            # degrees: the picture is reduced to cells this wide
ROWS, COLS = 26, 41   # at most

N = 3                 # pictures averaged on each side of a step
AFTER = 5             # groups of N that the step must hold still for
HISTORY = 3 * N + 1 + AFTER * N

MIN_STEP = 0.02       # change of log brightness
STEP_PER_NOISE = 6.0  # over what else moves there
MIN_CELLS, MAX_CELLS = 8, 80
DARK = 8.0            # added to the brightness: keeps noise in black areas small
WIPER_SHARE = 0.35    # so much of the picture changing at once is the wiper, a bridge or a tunnel


def _blur3(a):
  p = np.pad(a, 1, mode="edge")
  r = p[:-2] + p[1:-1] + p[2:]
  return (r[:, :-2] + r[:, 1:-1] + r[:, 2:]) / 9


def _blobs(mask):
  """Lists of the 4-connected cells of a small mask."""
  todo = set(zip(*(i.tolist() for i in np.nonzero(mask)), strict=True))
  out = []
  while todo:
    stack = [todo.pop()]
    blob = []
    while stack:
      r, c = stack.pop()
      blob.append((r, c))
      for n in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
        if n in todo:
          todo.remove(n)
          stack.append(n)
    out.append(blob)
  return out


def _round(blob):
  rows, cols = [r for r, _ in blob], [c for _, c in blob]
  h, w = max(rows) - min(rows) + 1, max(cols) - min(cols) + 1
  return MIN_CELLS <= len(blob) <= MAX_CELLS and min(h, w) >= 3 and max(h, w) <= 2 * min(h, w) and len(blob) > .55 * h * w


def reduce(y, focal):
  """The picture in quarter degree pixels, four each way to a cell."""
  size = max(16, round(focal * np.tan(np.radians(CELL)) / 16) * 16)
  rows, cols = min(ROWS, y.shape[0] // size), min(COLS, y.shape[1] // size)
  top, left = (y.shape[0] - rows * size) // 2, (y.shape[1] - cols * size) // 2
  part = y[top:top + rows * size:4, left:left + cols * size:2]
  return part.reshape(rows * 4, size // 16, cols * 4, size // 8).mean(axis=(1, 3), dtype=np.float32)


def cells(fine):
  return fine.reshape(fine.shape[0] // 4, 4, fine.shape[1] // 4, 4).mean(axis=(1, 3))


def detail(fine):
  """How crisp the picture is. Water smears it."""
  edges = np.abs(np.diff(fine, axis=1, append=fine[:, -1:]))
  return float((cells(edges) / (cells(fine) + DARK)).mean())


class DropCounter:
  """Feed every picture, in order. Returns how many drops landed about 0.8 s ago."""
  def __init__(self):
    self.reset()

  def reset(self):
    self.log = deque(maxlen=HISTORY)
    self.recent = deque(maxlen=2 * N)
    self.swept = False  # the wiper, or something as large, crossed the picture

  def update(self, grid):
    self.swept = False
    self.log.append(np.log(DARK + grid))
    if len(self.log) < HISTORY:
      return 0
    a = np.stack(self.log)
    t = 3 * N

    def group(s):
      return a[s:s + N].mean(axis=0)

    before, after = group(t - N), group(t + 1)
    step = after - before
    step -= np.median(step)
    noise = np.maximum(np.abs(before - group(t - 2 * N)), np.abs(before - group(t - 3 * N)))
    for i in range(1, AFTER):
      later = group(t + 1 + i * N) - after
      noise = np.maximum(noise, np.abs(later - np.median(later)))
    step, noise = np.abs(_blur3(step)), _blur3(noise) + .002
    newest = self.log[-1] - self.log[-2]
    self.swept = bool((np.abs(newest - np.median(newest)) > .25).mean() > WIPER_SHARE)

    found = [b for b in _blobs((step > MIN_STEP) & (step > STEP_PER_NOISE * noise)) if _round(b)]
    seen = set().union(*self.recent) if self.recent else set()
    new = [b for b in found if not seen.intersection(b)]
    self.recent.append({c for b in found for c in b})
    return len(new)


WATER_FIRST = 4.0      # drops counted before the first wipe
WATER_NEXT = 2.0       # and while it keeps raining
RAIN_MEMORY = 120.0    # s after a wipe for water, or one of the driver's, that still count as rain
WATER_HALF_LIFE = 60.0 # s: single wrong counts must not add up over a dry drive
MIN_WIPE_GAP = 2.5     # s between two wipes
BLIND_AFTER_WIPE = 1.0 # s the blade needs to cross and settle

# Many drops at once run together and can't be counted. While it rains, a
# picture this much duller than right after the last wipe is wiped too.
SMEARED = 0.78
SMEAR_TIME = 1.0       # s
CLEAN_TIME = 1.0       # s after a wipe that set what clean looks like


class WiperTimer:
  """Decides when to wipe once, from the water that lands."""
  def __init__(self):
    self.drops = DropCounter()
    self.water = 0.0
    self.last_t = None
    self.last_wipe = -1e9       # any wipe, the driver's too
    self.last_rain = -1e9       # last sign of rain
    self._clean()

  def _clean(self):
    self.clean_sum, self.clean_n, self.crisp, self.smeared_since = 0.0, 0, None, None

  def wiped(self, t, driver=False):
    """The blades just moved: the glass is clean and the picture useless for a moment."""
    self.last_wipe = t
    if driver:
      self.last_rain = t
    self.water = 0.0
    self.drops.reset()
    self._clean()

  @property
  def raining(self):
    return self.last_t is not None and self.last_t - self.last_rain < RAIN_MEMORY

  def _smeared(self, t, fine):
    now = detail(fine)
    if t - self.last_wipe < BLIND_AFTER_WIPE + CLEAN_TIME:
      self.clean_sum += now
      self.clean_n += 1
      return False
    if not self.clean_n:
      return False
    self.crisp = now if self.crisp is None else self.crisp + .1 * (now - self.crisp)
    if self.crisp >= SMEARED * self.clean_sum / self.clean_n:
      self.smeared_since = None
      return False
    if self.smeared_since is None:
      self.smeared_since = t
    return t - self.smeared_since >= SMEAR_TIME

  def update(self, t, fine):
    dt = 0.0 if self.last_t is None else min(max(t - self.last_t, 0.0), 1.0)
    if self.last_t is not None and not 0 < t - self.last_t < .5:
      self.drops.reset()  # pictures are missing
    self.last_t = t
    self.water *= .5 ** (dt / WATER_HALF_LIFE)
    if t - self.last_wipe < BLIND_AFTER_WIPE:
      return False
    self.water += self.drops.update(cells(fine))
    smeared = self._smeared(t, fine)
    if t - self.last_wipe < MIN_WIPE_GAP:
      return False
    enough = self.water >= (WATER_NEXT if self.raining else WATER_FIRST)
    if not enough and not (smeared and self.raining):
      return False
    if self.water >= 1:  # a dull picture alone doesn't keep the rain going
      self.last_rain = t
    self.wiped(t)
    return True
