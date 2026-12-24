"""Other cars' lamps in a dark road camera picture.

No model output says "headlights ahead", and at night a lamp is visible long
before the driving model calls the car a lead. A lamp is a small, very bright
or red spot close to the horizon: headlights and tail lights sit below the
camera, so a car can only be above the horizon on a hill. Anything that might
be a lamp counts, because the only cost is low beams.
"""
import math
from dataclasses import dataclass

import numpy as np

# Rows looked at, degrees from the horizon. A headlight 0.6 m below the camera
# is 1.7 degrees down at 20 m. Closer cars are the driving model's leads.
BAND_UP = 1.3
BAND_DOWN = 2.0

WHITE_PEAK = 215     # brightness of a headlight's core
RED_CHROMA = 14      # V above neutral of a tail light,
RED_PER_PEAK = 0.12  # plus this much of its brightness: yellow paint and amber reflectors have less
RED_PEAK = 60        # and its brightness
MAX_SPOTS = 250      # runs of bright pixels: more than this is a lit up place

MARKING_BELOW = 0.35  # degrees under the horizon where road markings begin
MARKING_RATIO = 2.2   # markings and rails are long, lamps are round
LAMP_PER_DROP = 0.125 # a lamp 1 degree down is about 35 m away and must look at least this wide: road studs don't
SIGN_SIZE = 0.2       # degrees: a lamp that looks this wide glows into its surroundings,
SIGN_EDGE = 45        # a sign ends at a sharp edge (brightness just outside it)


@dataclass
class Spot:
  x: float      # degrees right of the picture's middle
  y: float      # degrees above the horizon
  size: float   # degrees, longer side
  peak: int
  red: bool


def _components(mask):
  """Boxes and pixel lists of the 8-connected spots in a sparse mask, or None if there are too many."""
  pad = np.zeros((mask.shape[0], mask.shape[1] + 2), dtype=np.int8)
  pad[:, 1:-1] = mask
  edge = np.diff(pad, axis=1)
  rows, starts = np.nonzero(edge == 1)
  ends = np.nonzero(edge == -1)[1]  # exclusive
  n = len(rows)
  if n > MAX_SPOTS:
    return None
  parent = list(range(n))

  def root(i):
    while parent[i] != i:
      parent[i] = parent[parent[i]]
      i = parent[i]
    return i

  first = {}
  for i, r in enumerate(rows.tolist()):
    first.setdefault(r, []).append(i)
  for r, runs in first.items():
    for i in runs:
      for j in first.get(r - 1, ()):
        if starts[i] <= ends[j] and starts[j] <= ends[i]:
          parent[root(i)] = root(j)
  groups = {}
  for i in range(n):
    groups.setdefault(root(i), []).append(i)
  return [[(int(rows[i]), int(starts[i]), int(ends[i])) for i in g] for g in groups.values()]


def _outside(peak, r0, r1, c0, c1):
  """Brightness a little outside a box, on its brighter side."""
  gap = 3
  sides = []
  mid_r, mid_c = slice((3 * r0 + r1) // 4, (r0 + 3 * r1) // 4 + 1), slice((3 * c0 + c1) // 4, (c0 + 3 * c1) // 4 + 1)
  if c0 >= gap:
    sides.append(peak[mid_r, c0 - gap])
  if c1 + gap <= peak.shape[1]:
    sides.append(peak[mid_r, c1 + gap - 1])
  if r0 >= gap:
    sides.append(peak[r0 - gap, mid_c])
  return max((float(np.median(x)) for x in sides if x.size), default=255.)


def find_lamps(y, v, horizon, focal):
  """Lamps in one picture.

  y: brightness plane, v: red chroma plane at half size, horizon: its row in y,
  focal: focal length in pixels of y. Returns (spots, crowded).
  """
  deg = focal * math.tan(math.radians(1.0))
  top = int(max(0, horizon - BAND_UP * deg)) // 2 * 2
  bottom = int(min(y.shape[0], horizon + BAND_DOWN * deg)) // 2 * 2
  if bottom - top < deg:
    return [], False
  band = y[top:bottom, :v.shape[1] * 2]
  # brightest of each 2x2: a far lamp may be a single pixel
  peak = np.maximum(np.maximum(band[::2, ::2], band[1::2, ::2]), np.maximum(band[::2, 1::2], band[1::2, 1::2]))
  red = (v[top // 2:bottom // 2] >= 128 + RED_CHROMA + peak * RED_PER_PEAK) & (peak >= RED_PEAK)
  mask = (peak >= WHITE_PEAK) | red
  groups = _components(mask)
  if groups is None:
    return [], True

  spots = []
  for g in groups:
    r0, r1 = min(r for r, _, _ in g), max(r for r, _, _ in g) + 1
    c0, c1 = min(s for _, s, _ in g), max(e for _, _, e in g)
    area = sum(e - s for _, s, e in g)
    h, w = 2 * (r1 - r0) / deg, 2 * (c1 - c0) / deg
    up = (horizon - top - (r0 + r1)) / deg
    is_red = sum(int(red[r, s:e].sum()) for r, s, e in g) > area / 2
    p = int(max(peak[r, s:e].max() for r, s, e in g))
    if up < -MARKING_BELOW:
      # road marking or guard rail: long, or a thin slanted line in its box
      if area >= 6 and (max(h, w) > MARKING_RATIO * min(h, w) or area < .45 * (r1 - r0) * (c1 - c0)):
        continue
      if is_red and _outside(peak, r0, r1, c0, c1) > p / 2:  # a red speck in yellow paint or a curb
        continue
    if up < -MARKING_BELOW and max(h, w) < LAMP_PER_DROP * -up:
      continue
    if not is_red and up > 0 and max(h, w) > SIGN_SIZE and _outside(peak, r0, r1, c0, c1) < SIGN_EDGE:
      continue
    spots.append(Spot(((c0 + c1) - y.shape[1] / 2) / deg, up, max(h, w), p, is_red))
  return spots, False
