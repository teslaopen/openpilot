"""Calm colors for the driving screen (NAPScreenColors, 0 calm is the default, 1 bright is how it looked before).

The owner, 2026-12-24: the bright colors distract, at night above all, and hide the camera picture. Everything
drawn over the picture passes its color through tone(): darker and more see-through by day, more so at night.
Nothing here touches the camera picture, sounds or driving. An alert the driver has to act on brings the bright
look back in the same frame, and it goes away slowly after it.

The controls also fade a few seconds after the last touch. They stay where they are and work on the first tap.
"""
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import raylib_nb as rl

LABELS = ("Calm", "Bright")
CALM, BRIGHT = 0, 1

# ui_state.light_sensor: 100 minus the road camera's exposure in percent of its longest. That is in proportion to the light,
# so all of the day is above 99 and a lit street at night still has 85 to 95. Worked out, not yet measured on drives:
# tools/scripts/preap_steer_log.py prints the exposure. The gap keeps street lamps and dusk from flickering
NIGHT_BELOW, DAY_ABOVE = 96.0, 98.8
SWITCH_AFTER_S = 3.0     # seen this long before it counts
NIGHT_FADE_S = 6.0       # from one to the other
CALM_DOWN_S = 2.0        # after an alert
TOUCH_S = 5.0            # controls fade after this
TOUCH_FADE_S = 0.8
FADED = (0.58, 0.42)     # what is left of a faded control, by day and at night


@dataclass(frozen=True)
class Tone:
  """What is left of a color by day and at night: of its light, and of its opacity. `grey` takes color out."""
  light: tuple[float, float] = (1.0, 1.0)
  alpha: tuple[float, float] = (1.0, 1.0)
  grey: float = 0.0


TEXT = Tone((0.96, 0.66))                             # the numbers read at a glance
SOFT = Tone((0.84, 0.56))                             # labels
ACCENT = Tone((0.80, 0.52), (1.0, 1.0), 0.30)         # green, blue, amber: on, following, held
PLATE = Tone((1.0, 1.0), (0.92, 0.62))                # dark boxes under text
KEY = Tone((1.0, 1.0), (0.60, 0.42))                  # light areas on them
LINE = Tone((1.0, 1.0), (0.60, 0.42))                 # thin outlines
HEADER = Tone((1.0, 1.0), (1.0, 0.50))
RAIL = Tone((0.75, 0.45))                             # the side view's panels: see-through toward the road
RAIL_ALPHA = (0.62, 0.60)                             # there
BORDER = Tone((0.72, 0.58), (1.0, 1.0), 0.20)
LANE = Tone((0.90, 0.72), (0.62, 0.46))
EDGE = Tone((0.80, 0.60), (0.50, 0.38), 0.35)
LEAD = Tone((0.82, 0.60), (0.66, 0.52), 0.30)
ALARM = Tone((0.90, 0.80))                            # something that matters is off
PATH = Tone((0.84, 0.60), (1.0, 1.0), 0.25)           # its opacity: calm_path()
FACE = Tone((0.84, 0.60), (0.80, 0.64), 0.20)


class Calm:
  def __init__(self):
    self.reset()

  def reset(self) -> None:
    self.amount = 0.0      # 0 bright, 1 calm
    self.night = 0.0       # 0 day, 1 night
    self.is_night = False
    self._light_seen = False
    self._other_s = 0.0
    self._untouched_s = 0.0
    self._fade = 1.0       # of what is drawn right now
    self._toned: dict[tuple, rl.Color] = {}  # colors already worked out for this amount and night
    self._toned_for = (0.0, 0.0)

  @property
  def on(self) -> bool:
    return self.amount > 0.0

  def update(self, dt: float, wanted: bool, alert: bool, light: float, touching: bool) -> None:
    """Once a frame. light: ui_state.light_sensor, below 0 when unknown."""
    dt = min(max(dt, 0.0), 0.2)
    if not wanted or alert:
      self.amount = 0.0
    else:
      self.amount = min(1.0, self.amount + dt / CALM_DOWN_S)

    if not self._light_seen and light >= 0:  # the first picture of a drive: no fading from day to night
      self._light_seen, self.is_night = True, light < NIGHT_BELOW
      self.night = 1.0 if self.is_night else 0.0
    other = light >= 0 and (light > DAY_ABOVE if self.is_night else light < NIGHT_BELOW)
    self._other_s = self._other_s + dt if other else 0.0
    if self._other_s >= SWITCH_AFTER_S:
      self.is_night, self._other_s = not self.is_night, 0.0
    step = dt / NIGHT_FADE_S
    self.night = min(1.0, self.night + step) if self.is_night else max(0.0, self.night - step)

    self._untouched_s = 0.0 if touching else self._untouched_s + dt

  def start(self, wanted: bool) -> None:
    """A drive begins: no fading in from the bright look."""
    self.reset()
    self.amount = 1.0 if wanted else 0.0

  @property
  def controls(self) -> float:
    """What is left of the controls now."""
    gone = min(1.0, max(0.0, (self._untouched_s - TOUCH_S) / TOUCH_FADE_S)) * self.amount
    return 1.0 - gone * (1.0 - (FADED[0] + (FADED[1] - FADED[0]) * self.night))

  @contextmanager
  def fading(self, left: float) -> Iterator[None]:
    before, self._fade = self._fade, left
    try:
      yield
    finally:
      self._fade = before

  def mix(self, bright: float, day: float, night: float | None = None) -> float:
    """A size or an opacity."""
    calm = day + ((day if night is None else night) - day) * self.night
    return bright + (calm - bright) * self.amount

  def tone(self, c: rl.Color, kind: Tone) -> rl.Color:
    if self.amount <= 0.0:
      return c if self._fade >= 1.0 else with_alpha(c, self._fade)
    if self._toned_for != (self.amount, self.night) or len(self._toned) > 500:
      self._toned, self._toned_for = {}, (self.amount, self.night)
    key = (c.r, c.g, c.b, c.a, id(kind), self._fade)
    if key not in self._toned:
      self._toned[key] = self._tone(c, kind)
    return self._toned[key]

  def _tone(self, c: rl.Color, kind: Tone) -> rl.Color:
    light, alpha, grey = self.mix(1.0, *kind.light), self.mix(1.0, *kind.alpha), kind.grey * self.amount
    luma = 0.30 * c.r + 0.59 * c.g + 0.11 * c.b
    r, g, b = (min(255, round((x + (luma - x) * grey) * light)) for x in (c.r, c.g, c.b))
    return rl.Color(r, g, b, min(255, round(c.a * alpha * self._fade)))


calm = Calm()


class Palette:
  """Named colors that come out toned: Palette(WHITE=(rl.WHITE, TEXT)).WHITE"""
  def __init__(self, **colors: tuple[rl.Color, Tone]):
    self._colors = colors

  def __getattr__(self, name: str) -> rl.Color:
    try:
      return calm.tone(*self._colors[name])
    except KeyError:
      raise AttributeError(name) from None

  def plain(self, name: str) -> rl.Color:
    return self._colors[name][0]


def calm_path(colors: list[rl.Color], slowing: bool) -> tuple[list[rl.Color], list[rl.Color]]:
  """The path as a light tint, and its two thin edges. slowing: these colors turn red where the car plans to slow, and
  the tint gets stronger there."""
  fill, edge = [], []
  for c in colors:
    red = min(1.0, max(0.0, (c.r - c.g) / 110)) if slowing else 0.0
    toned = calm.tone(c, PATH)
    fill.append(with_alpha(toned, calm.mix(1.0, 0.24 + 0.36 * red, 0.18 + 0.34 * red)))
    edge.append(with_alpha(toned, calm.amount * calm.mix(1.0, 1.50 + 0.6 * red, 1.15 + 0.6 * red)))
  return fill, edge


def clamp_screen_colors(value) -> int:
  return value if value in range(len(LABELS)) else CALM


def with_alpha(c: rl.Color, factor: float) -> rl.Color:
  return rl.Color(c.r, c.g, c.b, min(255, max(0, round(c.a * factor))))
