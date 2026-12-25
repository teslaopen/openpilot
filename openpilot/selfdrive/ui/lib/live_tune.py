"""Live adjustment of how cruise slows down and speeds up, for the driving screen of the comma 3X.

Everything is kept in one saved setting, NAPCruiseTune. The car process reads it twice a
second and eases over to a change (opendbc preap/cruise_tune.py and stalk_acc.py), so
nothing here can make the car jump. What was in it when a drive's first change was made
is kept as well, for one tap back.
"""
import time
from dataclasses import dataclass

from openpilot.common.swaglog import cloudlog
from opendbc.car.tesla.preap.cruise_tune import FROM_TEST_DRIVES, TUNE_LIMITS, CruiseTune
from opendbc.car.tesla.preap.nap_params import NAPParamKeys

PARAM_TUNE = NAPParamKeys.CRUISE_TUNE
PARAM_BEFORE = NAPParamKeys.CRUISE_TUNE_BEFORE  # cleared when a drive starts
READ_EVERY_S = 1.0


@dataclass(frozen=True)
class Control:
  """One thing to adjust. `levels` run from `less` to `more`, and one of them is the standard value."""
  name: str
  title: tuple[str, str]
  feel: tuple[str, ...]  # what the driver notices, in short lines
  less: str
  more: str
  levels: tuple[float, ...]

  @property
  def standard(self) -> int:
    return self.levels.index(getattr(CruiseTune(), self.name))

  def level(self, tune: CruiseTune) -> int:
    """The nearest one: a measured value can lie between two."""
    value = getattr(tune, self.name)
    return min(range(len(self.levels)), key=lambda i: abs(self.levels[i] - value))

  def level_text(self, tune: CruiseTune) -> str:
    steps = self.level(tune) - self.standard
    return "Standard" if steps == 0 else f"{self.more if steps > 0 else self.less} {abs(steps)}"


CONTROLS = (
  Control("gain_down", ("Slowing down:", "how strong"),
          ("How much it slows for a car ahead", "or a lower speed. Gets too close?", "Go stronger."),
          "Softer", "Stronger", (0.40, 0.34, 0.30, 0.26, 0.22, 0.19, 0.16)),
  Control("jerk_down", ("Slowing down:", "how it starts"),
          ("Gentler: it eases into slowing.", "Quicker: it slows right away and", "keeps more distance."),
          "Gentler", "Quicker", (0.26, 0.32, 0.40, 0.50, 0.64)),
  Control("up_strength", ("Speeding up:", "how strong"),
          ("How hard it pulls to get back up", "to speed, like after a slow car", "has moved over."),
          "Softer", "Stronger", (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3)),
  Control("jerk_up", ("Speeding up:", "how it starts"),
          ("Gentler: the pull builds up slowly.", "Quicker: you feel it sooner, and", "a little more of a push."),
          "Gentler", "Quicker", (0.15, 0.20, 0.30, 0.42, 0.60)),
  Control("up_soon", ("Speeding up:", "how soon"),
          ("How long it waits when the car ahead", "pulls away. Later is calmer in", "traffic, sooner keeps up better."),
          "Later", "Sooner", (0.5, 0.7, 1.0, 1.4, 2.0)),
)


class LiveTune:
  def __init__(self, params):
    self._params = params
    self._read: dict[str, tuple[float, dict | None]] = {}
    self._after: dict | None = None  # what "before" replaced, to go forth again

  def _get(self, key: str) -> dict | None:
    now = time.monotonic()
    if key not in self._read or now - self._read[key][0] > READ_EVERY_S:  # the screen asks every frame
      try:
        value = self._params.get(key)
      except Exception:
        cloudlog.exception(f"could not read {key}")
        value = None
      self._read[key] = (now, value if isinstance(value, dict) else None)
    return self._read[key][1]

  def _put(self, key: str, value: dict) -> None:
    self._params.put(key, value)
    self._read[key] = (time.monotonic(), value)

  @property
  def saved(self) -> dict:
    return {k: v for k, v in (self._get(PARAM_TUNE) or {}).items() if k in TUNE_LIMITS}

  @property
  def tune(self) -> CruiseTune:
    return CruiseTune.from_json(self.saved)

  def _write(self, values: dict) -> None:
    """Values as they are saved: only what differs from the standard, within the limits."""
    new = {}
    for name, value in values.items():
      low, high = TUNE_LIMITS[name]
      value = round(min(high, max(low, value)), 3)
      if value != getattr(CruiseTune(), name):
        new[name] = value
    old = self.saved
    if CruiseTune.from_json(new) == CruiseTune.from_json(old):
      return
    if self._get(PARAM_BEFORE) is None:
      self._put(PARAM_BEFORE, {"tune": old})
    self._put(PARAM_TUNE, new)

  def step(self, control: Control, direction: int) -> None:
    level = control.level(self.tune) + direction
    if 0 <= level < len(control.levels):
      self._after = None
      self._write({**self.saved, control.name: control.levels[level]})

  def change(self, values: dict) -> None:
    """Some of the values, the others stay."""
    self._after = None
    self._write({**self.saved, **values})

  # one tap back

  @property
  def is_standard(self) -> bool:
    return self.tune == CruiseTune()

  def standard(self) -> None:
    self._after = None
    self._write({})

  @property
  def _before(self) -> dict | None:
    before = self._get(PARAM_BEFORE)
    return None if before is None or not isinstance(before.get("tune"), dict) else {k: v for k, v in before["tune"].items() if k in TUNE_LIMITS}

  @property
  def can_go_back(self) -> bool:
    return self._before is not None and CruiseTune.from_json(self._before) != self.tune

  @property
  def can_go_forth(self) -> bool:
    return not self.can_go_back and self._after is not None

  def before(self) -> None:
    """To the values from before this drive's first change. Once more: to the changes again."""
    if self.can_go_back:
      after, before = self.saved, self._before
      self._write(before)
      self._after = after
    elif self.can_go_forth:
      after, self._after = self._after, None
      self._write(after)

  # what the speed tests found

  @property
  def is_from_test_drives(self) -> bool:
    return self.tune == CruiseTune.from_json(FROM_TEST_DRIVES)

  def from_test_drives(self) -> None:
    self._after = None
    self._write(dict(FROM_TEST_DRIVES))
