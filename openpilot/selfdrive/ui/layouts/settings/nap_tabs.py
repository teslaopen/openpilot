"""The 3X's Steering settings in tabs instead of one long page (NAPNewLook). The rows are the same ones."""
import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import DEFAULTS, NAPParamKeys as K
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_ACCEL_PROFILE, PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.scroller_tici import Scroller

HEIGHT = 116
GAP = 14
EXPERIMENTAL = " (experimental)"
CHOSEN = rl.Color(51, 171, 76, 255)
KEY = rl.Color(57, 57, 57, 255)
PRESSED = rl.Color(74, 74, 74, 255)
GREY = rl.Color(170, 170, 170, 255)

# Row title, and the param it changes. In the order they are shown. A row that isn't here comes last under REST.
REST = "Car and setup"
CHANGED = "Changed"
TABS: dict[str, dict[str, str | None]] = {
  "Speed": {
    "Follow the car in front": K.FOLLOW_LEAD_ENABLED, "Following gap": PARAM_FOLLOW_DISTANCE, "Top speed": K.FOLLOW_MAX_SPEED,
    "Acceleration": PARAM_ACCEL_PROFILE, "Braking feel": PARAM_DECEL_PROFILE, "When regen isn't enough": K.REGEN_ALARM,
    "Full stalk push": K.STALK_PUSH, "Say what a stalk pull did": K.PULL_ANSWER, "Say why it goes slower than MAX": K.WHY_SLOWER,
    "Speed limit assist": K.SPEED_LIMIT_ASSIST, "Speed limit offset": K.SPEED_LIMIT_OFFSET, "Where the limit isn't known": K.SPEED_LIMIT_UNKNOWN,
    "Speed limit map": None, "Stop signs on the map": K.MAP_STOP_SIGNS, "Curve speed": K.CURVE_SPEED, "Curve speed strength": K.CURVE_SPEED_STRENGTH,
    "Curve speed offset": K.CURVE_SPEED_OFFSET,
    "Conditional experimental": K.CONDITIONAL_EXPERIMENTAL, "Experimental on curves": K.COND_EXP_CURVE,
    "Experimental with car in front": K.COND_EXP_LEAD, "Experimental at stop signs/lights": K.COND_EXP_STOP,
  },
  "Steering": {
    "Warn when the car isn't steering": K.STEER_CHECK, "Lane position": PARAM_LANE_OFFSET_CM, "Steering stays on": K.STEERING_STAYS_ON, "When you brake": K.STEERING_BRAKE_BEHAVIOR,
    "Pause below": K.STEERING_PAUSE_SPEED, "Lane changes on the signal alone": K.SIGNAL_LANE_CHANGE,
    "Wait after the signal": K.SIGNAL_LANE_CHANGE_DELAY, "Pause steering while signalling": K.SIGNAL_PAUSE,
    "Signalling pause below": K.SIGNAL_PAUSE_SPEED, "Steer turns": K.TURN_STEERING,
  },
  "Screen and sound": {
    "New driving screen, numbers at the sides": K.NEW_LOOK, "Quick controls on the driving screen": K.QUICK_CONTROLS,
    "Say what is on": K.STATUS_LINE, "MARK key for the drive log": K.MARK_KEY,
    "How long you have been standing": K.STANDSTILL_TIMER,
    "Screen colors": K.SCREEN_COLORS,
    "Screen at night": K.SCREEN_NIGHT_DIM, "Color of the driving path": K.THEME, "Rainbow driving path": K.RAINBOW_PATH,
    "Volume of routine sounds": K.ROUTINE_ALERT_VOLUME, "Chime when the car ahead drives off": K.LEAD_DEPARTED_ALERT,
    "Chime to check the light": K.GREEN_LIGHT_ALERT,
  },
  REST: {
    "New menus": K.NEW_MENUS, "Pre-autopilot software flash": None, "Automatic wipers": K.AUTO_WIPERS, "Dip high beams for other cars": K.AUTO_BEAMS,
    "Service commands, parked diagnostics": K.DIAGNOSTIC_COMMANDS,
    "Save a copy of my settings": None, "Put my saved settings back": None, "Show my settings as a code": None, "Reset to Defaults": None, "Emergency Disable": None,
    "Extra cameras": None, "Driving model files": None, "Save steering copy (EPAS)": None, "Update steering software (EPAS)": None,
    "Put the original software back": None,
  },
}


def row_title(item) -> str:
  title = getattr(item, "title", "")
  return title.removesuffix(EXPERIMENTAL) if isinstance(title, str) else ""


def default_of(params):
  """key -> the value a new installation has."""
  return lambda key: DEFAULTS[key] if key in DEFAULTS else params.get_default_value(key)


def is_changed(params, key: str | None) -> bool:
  """Is this setting something else than what a new installation has?"""
  if key is None:
    return False
  default = default_of(params)(key)
  value = params.get(key, return_default=True)
  return value is not None and default is not None and value != default


def sort_rows(items: list) -> dict[str, list]:
  """All rows, each under one tab. The headers of the long page have no use here."""
  where = {title: (tab, i) for tab, titles in TABS.items() for i, title in enumerate(titles)}
  tabs: dict[str, list] = {tab: [] for tab in TABS}
  for item in items:
    if type(item).__name__ != "SectionHeader":
      tabs[where.get(row_title(item), (REST, 0))[0]].append(item)
  for rows in tabs.values():
    rows.sort(key=lambda item: where.get(row_title(item), (REST, 99))[1])
  return tabs


class SettingsTabs(Widget):
  def __init__(self, items: list, params):
    super().__init__()
    self._params = params
    self._items = items
    self._rows = sort_rows(items)
    self._keys = {title: key for titles in TABS.values() for title, key in titles.items()}
    self._names = [*TABS, CHANGED]
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self._chosen = self._names[0]
    self._pressed: str | None = None
    self._scroller: Scroller | None = None
    self._changed: list = []

  def show(self):
    """The page opens: count again, and take the rows over from the long page."""
    self._choose(self._chosen)

  def _choose(self, name: str):
    self._chosen = name
    self._changed = [item for item in self._items if is_changed(self._params, self._keys.get(row_title(item)))]
    # A row listens to the scroller it was put in last, so that a drag is not a tap
    self._scroller = Scroller(self._changed if name == CHANGED else self._rows[name], line_separator=True, spacing=0)

  def _keys_rects(self) -> list[tuple[str, str, rl.Rectangle]]:
    """Name, what it says, where. As wide as the words need, the rest shared."""
    labels = [f"{tr(name)} {len(self._changed)}" if name == CHANGED else tr(name) for name in self._names]
    size = 42
    while size > 28 and sum(measure_text_cached(self._font, label, size).x for label in labels) > self._rect.width - len(labels) * (GAP + 36):
      size -= 2
    self._size = size
    widths = [measure_text_cached(self._font, label, size).x for label in labels]
    pad = (self._rect.width - GAP * (len(labels) - 1) - sum(widths)) / len(labels)
    result, x = [], self._rect.x
    for name, label, width in zip(self._names, labels, widths, strict=True):
      result.append((name, label, rl.Rectangle(x, self._rect.y + 8, width + pad, HEIGHT - 24)))
      x += width + pad + GAP
    return result

  def _key_at(self, pos: MousePos) -> str | None:
    return next((name for name, _, r in self._keys_rects() if rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), r)), None)

  def _handle_mouse_press(self, mouse_pos: MousePos):
    self._pressed = self._key_at(mouse_pos)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    pressed, self._pressed = self._pressed, None
    if pressed is not None and pressed == self._key_at(mouse_pos):
      self._choose(pressed)

  def _render(self, rect: rl.Rectangle):
    if self._scroller is None:
      self.show()
    for name, label, r in self._keys_rects():
      color = CHOSEN if name == self._chosen else PRESSED if self.is_pressed and self._pressed == name else KEY
      rl.draw_rectangle_rounded(r, 0.4, 10, color)
      size = measure_text_cached(self._font, label, self._size)
      rl.draw_text_ex(self._font, label, rl.Vector2(r.x + (r.width - size.x) / 2, r.y + (r.height - size.y) / 2), self._size, 0, rl.WHITE)
    page = rl.Rectangle(rect.x, rect.y + HEIGHT, rect.width, rect.height - HEIGHT)
    if self._chosen == CHANGED and not self._changed:
      text = tr("Everything here is as it was installed.")
      rl.draw_text_ex(self._font, text, rl.Vector2(rect.x + 20, page.y + 40), 46, 0, GREY)
    self._scroller.render(page)
