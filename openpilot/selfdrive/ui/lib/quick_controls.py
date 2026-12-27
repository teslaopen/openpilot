"""What the quick controls on the driving screen show and change. Every one of them is an
existing setting with its own limits, steps and warning, nothing here steers or drives."""
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from opendbc.car.tesla.preap.nap_params import NAPParamKeys
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.controls.lib.driving_prefs import (
  FOLLOW_DISTANCE_MAX, FOLLOW_DISTANCE_MIN, FOLLOW_DISTANCE_SHORTEST, LANE_OFFSET_MAX_CM, LANE_OFFSET_STEP_CM, PARAM_FOLLOW_DISTANCE,
  PARAM_LANE_OFFSET_CM, PARAM_SHORT_GAP_ACCEPTED, clamp_follow_distance, clamp_lane_offset_cm, follow_step, lane_offset_label, preap_follow_seconds, shortest_follow_step,
)
from openpilot.selfdrive.ui.layouts.settings.nap_content import (
  LANE_CHANGE_WARNING, LANE_CHANGE_WARNING_WHY, SHORT_GAP_WARNING, SHORT_GAP_WARNING_WHY, SIGNAL_PAUSE_WARNING, SIGNAL_PAUSE_WARNING_WHY, STEERING_STAYS_ON_WARNING,
  STEERING_STAYS_ON_WARNING_WHY, speed_limit_offset_label,
)
from openpilot.selfdrive.ui.lib.live_tune import LiveTune
from openpilot.selfdrive.ui.lib.calm import LABELS as SCREEN_COLOR_LABELS, clamp_screen_colors
from openpilot.selfdrive.ui.lib.speed_limit import LimitEditor, can_correct, is_corrected, limit_number, road_limit
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM_LABELS, clamp_night_dim
from openpilot.selfdrive.ui.lib.theme_path import THEME_LABELS, clamp_theme_index
from openpilot.selfdrive.ui.ui_state import ui_state

READ_EVERY_S = 1.0
LIMIT_SAVED_AFTER_S = 2.5  # the last press, there is no key for it
LIMIT_OFFSETS = (-10, 15, 5)  # least, most, step in mph, as in the settings

# How it speeds up, from the values of the TUNE panel. The slowing down values stay as they are.
SPEED_UP = (
  ("Gentle", {"up_strength": 0.8, "jerk_up": 0.20, "up_soon": 0.7}),
  ("Standard", {"up_strength": 1.0, "jerk_up": 0.30, "up_soon": 1.0}),
  ("Quick", {"up_strength": 1.2, "jerk_up": 0.42, "up_soon": 1.4}),
)
QUICK = SPEED_UP[-1][1]
PARAM_TRAFFIC_BEFORE = "NAPTrafficBefore"


@dataclass
class Item:
  label: str
  value: Callable[[], str]
  step: Callable[[int], None] | None = None   # with less and more, takes a whole row
  can_step: Callable[[int], bool] = lambda way: True
  tap: Callable[[], None] | None = None       # one key, takes half a row
  on: Callable[[], bool | None] = lambda: None  # None: neither on nor off
  alarming: Callable[[], bool] = lambda: False  # must stand out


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
    if value is None:
      self.params.remove(key)
    elif isinstance(value, bool):
      self.params.put_bool(key, value)
    else:
      self.params.put(key, value)
    self._read[key] = (time.monotonic(), value)


class QuickControls:
  def __init__(self, params, tune: LiveTune, tap_face_icon: Callable[[], None], ask: Callable[[str, str, Callable[[], None]], None]):
    self.settings = QuickSettings(params)
    self.tune = tune
    self._ask = ask
    self._limit = LimitEditor(params)
    self._limit_pressed: float | None = None
    self._limit_from_map = False
    self._calm = False
    if self.traffic:  # it does not outlast a restart
      self.set_traffic(False)
    elif self.settings.get(PARAM_TRAFFIC_BEFORE) is not None:
      self.settings.put(PARAM_TRAFFIC_BEFORE, None)
    self.items = (
      Item("FOLLOWING", lambda: f"{preap_follow_seconds(self.follow):.1f} s", step=self._step_follow,
           can_step=lambda way: FOLLOW_DISTANCE_SHORTEST <= self.follow + way <= FOLLOW_DISTANCE_MAX),
      Item("SPEEDING UP", self.speed_up_name, step=self._step_speed_up, can_step=lambda way: self._next_speed_up(way) is not None),
      Item("DRIVER\nMONITOR", lambda: "ON" if ui_state.driver_monitoring_enabled else "OFF", tap=tap_face_icon,
           on=lambda: ui_state.driver_monitoring_enabled, alarming=lambda: not ui_state.driver_monitoring_enabled),
      Item("LIMIT OFFSET", lambda: speed_limit_offset_label(self.limit_offset, ui_state.is_metric), step=self._step_limit_offset,
           can_step=lambda way: LIMIT_OFFSETS[0] <= self.limit_offset + way * LIMIT_OFFSETS[2] <= LIMIT_OFFSETS[1]),
      Item("TRAFFIC", lambda: "ON" if self.traffic else "OFF", tap=lambda: self.set_traffic(not self.traffic), on=lambda: self.traffic),
      self._switch("LANE CHANGE\nON SIGNAL", NAPParamKeys.SIGNAL_LANE_CHANGE, (LANE_CHANGE_WARNING, LANE_CHANGE_WARNING_WHY)),
      self._switch("PAUSE WHILE\nSIGNALLING", NAPParamKeys.SIGNAL_PAUSE, (SIGNAL_PAUSE_WARNING, SIGNAL_PAUSE_WARNING_WHY)),
      self._switch("STEER WHILE\nBRAKING", NAPParamKeys.STEERING_STAYS_ON, (STEERING_STAYS_ON_WARNING, STEERING_STAYS_ON_WARNING_WHY)),
      Item("SCREEN\nAT NIGHT", lambda: NIGHT_DIM_LABELS[self.night_dim], tap=self._next_night_dim),
      Item("SCREEN\nCOLORS", lambda: SCREEN_COLOR_LABELS[self.screen_colors], tap=self._next_screen_colors),
      Item("PATH\nCOLOR", lambda: THEME_LABELS[self.theme], tap=self._next_theme),
      Item("CHIMES", lambda: "ON" if self.chimes else "OFF", tap=self._toggle_chimes, on=lambda: self.chimes),
    )
    # the comma 3X has its own control for this (onroad/lane_position.py)
    self.lane_position = Item("LANE POSITION", lambda: lane_offset_label(self.lane_offset), step=self._step_lane_offset,
                              can_step=lambda way: abs(self.lane_offset + way * LANE_OFFSET_STEP_CM) <= LANE_OFFSET_MAX_CM)
    # and for this (onroad/speed_limit_panel.py)
    self.road_limit = Item("LIMIT ON THIS ROAD", self._road_limit_text, step=self._step_road_limit, can_step=self._can_step_road_limit)

  def _switch(self, label: str, key: str, warning: tuple[str, str]) -> Item:
    """Off is one tap. On only after its warning is accepted."""
    def tap():
      if self.settings.get(key):
        self.settings.put(key, False)
      else:
        self._ask(*warning, lambda: self.settings.put(key, True))
    return Item(label, lambda: "ON" if self.settings.get(key) else "OFF", tap=tap, on=lambda: bool(self.settings.get(key)))

  # following distance

  @property
  def follow(self) -> int:
    return follow_step(self.settings.get(PARAM_FOLLOW_DISTANCE), self.short_gap_accepted)

  @property
  def short_gap_accepted(self) -> bool:
    return bool(self.settings.get(PARAM_SHORT_GAP_ACCEPTED))

  def _step_follow(self, way: int) -> None:
    new = clamp_follow_distance(self.follow + way, FOLLOW_DISTANCE_SHORTEST)

    def accept():
      self.settings.put(PARAM_SHORT_GAP_ACCEPTED, True)
      self.settings.put(PARAM_FOLLOW_DISTANCE, new)

    if new < shortest_follow_step(self.short_gap_accepted):
      self._ask(SHORT_GAP_WARNING, SHORT_GAP_WARNING_WHY, accept)
    else:
      self.settings.put(PARAM_FOLLOW_DISTANCE, new)

  # where the car sits in its lane. controlsd does all the limiting

  @property
  def lane_offset(self) -> int:
    return clamp_lane_offset_cm(self.settings.get(PARAM_LANE_OFFSET_CM))

  def _step_lane_offset(self, way: int) -> None:
    self.settings.put(PARAM_LANE_OFFSET_CM, clamp_lane_offset_cm(self.lane_offset + way * LANE_OFFSET_STEP_CM))

  # speeding up

  @property
  def speed_up(self) -> int | None:
    tune = self.tune.tune
    return next((i for i, (_, values) in enumerate(SPEED_UP) if all(getattr(tune, k) == v for k, v in values.items())), None)

  def speed_up_name(self) -> str:
    return "Own" if self.speed_up is None else SPEED_UP[self.speed_up][0]

  def _next_speed_up(self, way: int) -> int | None:
    if self.speed_up is None:
      return 1  # from own values to the standard ones
    new = self.speed_up + way
    return new if 0 <= new < len(SPEED_UP) else None

  def _step_speed_up(self, way: int) -> None:
    if (new := self._next_speed_up(way)) is not None:
      self.tune.change(SPEED_UP[new][1])

  # speed limit offset

  @property
  def limit_offset(self) -> int:
    value = self.settings.get(NAPParamKeys.SPEED_LIMIT_OFFSET)
    return max(LIMIT_OFFSETS[0], min(LIMIT_OFFSETS[1], value if isinstance(value, int) else 0))

  def _step_limit_offset(self, way: int) -> None:
    step = LIMIT_OFFSETS[2]
    new = (self.limit_offset // step + 1) * step if way > 0 else -(-self.limit_offset // step + 1) * step
    ui_state.speed_limit_offset = max(LIMIT_OFFSETS[0], min(LIMIT_OFFSETS[1], new))
    self.settings.put(NAPParamKeys.SPEED_LIMIT_OFFSET, ui_state.speed_limit_offset)

  # the driver's own limit for this road. Saves itself soon after the last press. One below the lowest is the map's own number

  def _road_limit_text(self) -> str:
    if self._limit_pressed is not None:
      return "map's" if self._limit_from_map else f"{self._limit.number}, saving"
    limit = road_limit(ui_state.sm)[0]
    return "not known" if limit <= 0 else f"{limit_number(limit, ui_state.is_metric)}{', yours' if is_corrected(ui_state.sm) else ''}"

  def _can_step_road_limit(self, way: int) -> bool:
    if self._limit_pressed is None:
      return ui_state.started and can_correct(ui_state.sm)
    return way > 0 if self._limit_from_map else way < 0 or self._limit.can_step(way)

  def _step_road_limit(self, way: int) -> None:
    if self._limit_pressed is None:
      self._limit.begin(road_limit(ui_state.sm)[0], ui_state.sm['carState'].vEgo, ui_state.is_metric)
      self._limit_from_map = False
    if self._limit_from_map:
      self._limit_from_map = way < 0
    elif way < 0 and not self._limit.can_step(way):
      self._limit_from_map = True
    else:
      self._limit.step(way)
    self._limit_pressed = time.monotonic()

  def save_road_limit(self) -> None:
    """Each frame, also when its page is no longer open."""
    if self._limit_pressed is not None and time.monotonic() - self._limit_pressed > LIMIT_SAVED_AFTER_S:
      self._limit_pressed = None
      (self._limit.use_map if self._limit_from_map else self._limit.save)()

  # traffic: 2 s, or the gap that is chosen if that is shorter, and quick to speed up, until it is switched off, changed by hand or restarted

  @property
  def traffic(self) -> bool:
    return isinstance(self.settings.get(PARAM_TRAFFIC_BEFORE), dict) and self.follow <= FOLLOW_DISTANCE_MIN and self.speed_up == len(SPEED_UP) - 1

  def set_traffic(self, on: bool) -> None:
    if on:
      saved = self.tune.saved
      self.settings.put(PARAM_TRAFFIC_BEFORE, {"follow": self.follow, "up": {k: saved[k] for k in QUICK if k in saved}})
      self.settings.put(PARAM_FOLLOW_DISTANCE, min(self.follow, FOLLOW_DISTANCE_MIN))
      self.tune.change(QUICK)
    else:
      before = self.settings.get(PARAM_TRAFFIC_BEFORE)
      up = before.get("up")
      self.settings.put(PARAM_FOLLOW_DISTANCE, follow_step(before.get("follow"), self.short_gap_accepted))
      self.tune.change({**SPEED_UP[1][1], **({k: v for k, v in up.items() if k in QUICK and isinstance(v, int | float)} if isinstance(up, dict) else {})})
      self.settings.put(PARAM_TRAFFIC_BEFORE, None)

  def see_calm_traffic(self) -> None:
    """Calm traffic of the full stalk push came on: only one of the two at a time. Each frame."""
    calm = ui_state.sm['carState'].preapStalkPush.calm
    if calm and not self._calm and self.traffic:
      self.set_traffic(False)
    self._calm = calm

  # screen and sound

  @property
  def night_dim(self) -> int:
    return clamp_night_dim(self.settings.get(NAPParamKeys.SCREEN_NIGHT_DIM))

  def _next_night_dim(self) -> None:
    ui_state.night_dim = (self.night_dim + 1) % len(NIGHT_DIM_LABELS)
    self.settings.put(NAPParamKeys.SCREEN_NIGHT_DIM, ui_state.night_dim)

  @property
  def screen_colors(self) -> int:
    return clamp_screen_colors(self.settings.get(NAPParamKeys.SCREEN_COLORS))

  def _next_screen_colors(self) -> None:
    ui_state.screen_colors = (self.screen_colors + 1) % len(SCREEN_COLOR_LABELS)
    self.settings.put(NAPParamKeys.SCREEN_COLORS, ui_state.screen_colors)

  @property
  def theme(self) -> int:
    return clamp_theme_index(self.settings.get(NAPParamKeys.THEME))

  def _next_theme(self) -> None:
    ui_state.theme = (self.theme + 1) % len(THEME_LABELS)
    self.settings.put(NAPParamKeys.THEME, ui_state.theme)

  @property
  def chimes(self) -> bool:
    return bool(self.settings.get(NAPParamKeys.LEAD_DEPARTED_ALERT)) and bool(self.settings.get(NAPParamKeys.GREEN_LIGHT_ALERT))

  def _toggle_chimes(self) -> None:
    on = not self.chimes
    self.settings.put(NAPParamKeys.LEAD_DEPARTED_ALERT, on)
    self.settings.put(NAPParamKeys.GREEN_LIGHT_ALERT, on)
