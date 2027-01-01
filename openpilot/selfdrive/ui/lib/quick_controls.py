"""What the quick controls on the driving screen show and change. Every one of them is an
existing setting with its own limits, steps and warning, nothing here steers or drives."""
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from openpilot.common.options import OptionKeys as K
from openpilot.common.options import clamp_int
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.controls.lib.driving_prefs import (
  FOLLOW_MAX, FOLLOW_MIN, LANE_OFFSET_MAX_CM, LANE_OFFSET_STEP_CM, PARAM_ACCEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM,
  clamp_follow_distance, clamp_lane_offset_cm, clamp_profile, follow_seconds,
)
from openpilot.selfdrive.ui.layouts.settings import options_text as text
from openpilot.selfdrive.ui.layouts.settings.driving_feel import lane_offset_label
from openpilot.selfdrive.ui.lib.calm import LABELS as SCREEN_COLOR_LABELS, clamp_screen_colors
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM_LABELS, clamp_night_dim
from openpilot.selfdrive.ui.lib.theme_path import THEME_LABELS, clamp_theme_index
from openpilot.selfdrive.ui.ui_state import ui_state

READ_EVERY_S = 1.0
ACCEL_LABELS = ("Gentle", "Standard", "Brisk")
LIMIT_OFFSET_STEP = 5  # mph


@dataclass
class Item:
  label: str
  value: Callable[[], str]
  step: Callable[[int], None] | None = None   # with less and more, takes a whole row
  can_step: Callable[[int], bool] = lambda way: True
  tap: Callable[[], None] | None = None       # one key, takes half a row
  on: Callable[[], bool | None] = lambda: None  # None: neither on nor off
  counts: Callable[[], bool] = lambda: True   # not shown where it would do nothing


@dataclass
class QuickSettings:
  """The saved settings, read once a second. A change shows at once."""
  params: object
  _read: dict = field(default_factory=dict)

  def get(self, key: str):
    now = time.monotonic()
    if key not in self._read or now - self._read[key][0] > READ_EVERY_S:
      try:
        value = self.params.get(key, return_default=True)
      except Exception:
        cloudlog.exception(f"could not read {key}")
        value = None
      self._read[key] = (now, value)
    return self._read[key][1]

  def put(self, key: str, value) -> None:
    if isinstance(value, bool):
      self.params.put_bool(key, value)
    else:
      self.params.put(key, value)
    self._read[key] = (time.monotonic(), value)


def _with_openpilot_speed() -> bool:
  """With the truck's own cruise these do nothing."""
  return ui_state.has_longitudinal_control


class QuickControls:
  def __init__(self, params, ask: Callable[[str, str, Callable[[], None]], None]):
    self.settings = QuickSettings(params)
    self._ask = ask
    self._all = (
      Item("FOLLOWING", lambda: f"{follow_seconds(self.follow):.2f} s", step=self._step_follow,
           can_step=lambda way: FOLLOW_MIN <= self.follow + way <= FOLLOW_MAX, counts=_with_openpilot_speed),
      Item("SPEEDING UP", lambda: ACCEL_LABELS[self.speed_up], step=lambda way: self.settings.put(PARAM_ACCEL_PROFILE, self.speed_up + way),
           can_step=lambda way: 0 <= self.speed_up + way < len(ACCEL_LABELS), counts=_with_openpilot_speed),
      Item("SPEED\nLIMIT", lambda: "ON" if self.settings.get(K.SPEED_LIMIT_ASSIST) else "OFF", tap=self._toggle_limit,
           on=lambda: bool(self.settings.get(K.SPEED_LIMIT_ASSIST))),
      Item("LIMIT OFFSET", lambda: text.speed_limit_offset_label(self.limit_offset, ui_state.is_metric), step=self._step_limit_offset,
           can_step=lambda way: text.SPEED_LIMIT_OFFSETS[0] <= self.limit_offset + way * LIMIT_OFFSET_STEP <= text.SPEED_LIMIT_OFFSETS[1],
           counts=_with_openpilot_speed),
      self._switch("LANE CHANGE\nON SIGNAL", K.SIGNAL_LANE_CHANGE, (text.LANE_CHANGE_WARNING, text.LANE_CHANGE_WARNING_WHY)),
      Item("SCREEN\nAT NIGHT", lambda: NIGHT_DIM_LABELS[self.night_dim], tap=self._next_night_dim),
      Item("SCREEN\nCOLORS", lambda: SCREEN_COLOR_LABELS[self.screen_colors], tap=self._next_screen_colors),
      Item("PATH\nCOLOR", lambda: THEME_LABELS[self.theme], tap=self._next_theme),
      Item("CHIMES", lambda: "ON" if self.chimes else "OFF", tap=self._toggle_chimes, on=lambda: self.chimes),
    )
    # the comma 3X has its own control for this (onroad/lane_position.py)
    self.lane_position = Item("LANE POSITION", lambda: lane_offset_label(self.lane_offset), step=self._step_lane_offset,
                              can_step=lambda way: abs(self.lane_offset + way * LANE_OFFSET_STEP_CM) <= LANE_OFFSET_MAX_CM)

  @property
  def every_item(self) -> tuple[Item, ...]:
    return self._all

  @property
  def items(self) -> tuple[Item, ...]:
    return tuple(item for item in self._all if item.counts())

  def _switch(self, label: str, key: str, warning: tuple[str, str]) -> Item:
    """Off is one tap. On only after its warning is accepted."""
    def tap():
      if self.settings.get(key):
        self.settings.put(key, False)
      else:
        self._ask(*warning, lambda: self.settings.put(key, True))
    return Item(label, lambda: "ON" if self.settings.get(key) else "OFF", tap=tap, on=lambda: bool(self.settings.get(key)))

  # following distance and speeding up, while openpilot controls the speed

  @property
  def follow(self) -> int:
    return clamp_follow_distance(self.settings.get(PARAM_FOLLOW_DISTANCE))

  def _step_follow(self, way: int) -> None:
    self.settings.put(PARAM_FOLLOW_DISTANCE, clamp_follow_distance(self.follow + way))

  @property
  def speed_up(self) -> int:
    return clamp_profile(self.settings.get(PARAM_ACCEL_PROFILE))

  # where the car sits in its lane. controlsd does all the limiting

  @property
  def lane_offset(self) -> int:
    return clamp_lane_offset_cm(self.settings.get(PARAM_LANE_OFFSET_CM))

  def _step_lane_offset(self, way: int) -> None:
    self.settings.put(PARAM_LANE_OFFSET_CM, clamp_lane_offset_cm(self.lane_offset + way * LANE_OFFSET_STEP_CM))

  # speed limits

  def _toggle_limit(self) -> None:
    ui_state.speed_limit_assist = not self.settings.get(K.SPEED_LIMIT_ASSIST)
    self.settings.put(K.SPEED_LIMIT_ASSIST, ui_state.speed_limit_assist)

  @property
  def limit_offset(self) -> int:
    return clamp_int(self.settings.get(K.SPEED_LIMIT_OFFSET), *text.SPEED_LIMIT_OFFSETS, 0)

  def _step_limit_offset(self, way: int) -> None:
    step = LIMIT_OFFSET_STEP
    new = (self.limit_offset // step + 1) * step if way > 0 else -(-self.limit_offset // step + 1) * step
    ui_state.speed_limit_offset = clamp_int(new, *text.SPEED_LIMIT_OFFSETS, 0)
    self.settings.put(K.SPEED_LIMIT_OFFSET, ui_state.speed_limit_offset)

  # screen and sound

  @property
  def night_dim(self) -> int:
    return clamp_night_dim(self.settings.get(K.SCREEN_NIGHT_DIM))

  def _next_night_dim(self) -> None:
    ui_state.night_dim = (self.night_dim + 1) % len(NIGHT_DIM_LABELS)
    self.settings.put(K.SCREEN_NIGHT_DIM, ui_state.night_dim)

  @property
  def screen_colors(self) -> int:
    return clamp_screen_colors(self.settings.get(K.SCREEN_COLORS))

  def _next_screen_colors(self) -> None:
    ui_state.screen_colors = (self.screen_colors + 1) % len(SCREEN_COLOR_LABELS)
    self.settings.put(K.SCREEN_COLORS, ui_state.screen_colors)

  @property
  def theme(self) -> int:
    return clamp_theme_index(self.settings.get(K.THEME))

  def _next_theme(self) -> None:
    ui_state.theme = (self.theme + 1) % len(THEME_LABELS)
    self.settings.put(K.THEME, ui_state.theme)

  @property
  def chimes(self) -> bool:
    return bool(self.settings.get(K.LEAD_DEPARTED_ALERT)) and bool(self.settings.get(K.GREEN_LIGHT_ALERT))

  def _toggle_chimes(self) -> None:
    on = not self.chimes
    self.settings.put(K.LEAD_DEPARTED_ALERT, on)
    self.settings.put(K.GREEN_LIGHT_ALERT, on)
