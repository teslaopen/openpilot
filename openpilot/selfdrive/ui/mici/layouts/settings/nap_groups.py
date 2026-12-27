"""The comma 4's steering settings in groups instead of one row of fifty buttons (NAPNewLook). The buttons are the same ones,
and the groups are the 3X's tabs."""
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import CHANGED, REST, TABS, is_changed
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.scroller import NavScroller
from opendbc.car.tesla.preap.nap_params import NAPParamKeys as K

# Buttons that don't carry their param. A button that is nowhere here comes under REST.
KEYS = {
  "top speed": K.FOLLOW_MAX_SPEED, "full stalk push": K.STALK_PUSH, "when regen isn't enough": K.REGEN_ALARM,
  "wait after signal": K.SIGNAL_LANE_CHANGE_DELAY, "signalling pause below": K.SIGNAL_PAUSE_SPEED, "pause below": K.STEERING_PAUSE_SPEED,
  "curve speed offset": K.CURVE_SPEED_OFFSET,
  "speed limit offset": K.SPEED_LIMIT_OFFSET, "lane position": PARAM_LANE_OFFSET_CM, "following gap": PARAM_FOLLOW_DISTANCE,
}
SPEED = next(iter(TABS))
OTHER = {"speed limit map": SPEED, "show your speed": "Screen and sound"}  # not on the 3X


def title_of(button) -> str:
  return button.text.replace("\n", " ")


def key_of(button) -> str | None:
  return getattr(button, "param", None) or getattr(button, "_param", None) or KEYS.get(title_of(button))


def sort_buttons(buttons: list) -> dict[str, list]:
  order = [key for titles in TABS.values() for key in titles.values() if key]
  tab_of = {key: tab for tab, titles in TABS.items() for key in titles.values() if key}
  groups: dict[str, list] = {tab: [] for tab in TABS}
  for button in buttons:
    groups[OTHER.get(title_of(button)) or tab_of.get(key_of(button), REST)].append(button)
  for tab in groups:
    groups[tab].sort(key=lambda b: order.index(key_of(b)) if key_of(b) in order else len(order))
  return groups


def changed_buttons(buttons: list, params) -> list:
  return [b for b in buttons if is_changed(params, key_of(b))]


def fill(scroller, buttons: list[Widget]) -> None:
  """A button listens to the row it is in now, not to the ones before it, so that a drag is not a tap."""
  scroller.items.clear()
  for button in buttons:
    button._touch_valid_callback = None
  scroller.add_widgets(buttons)


class GroupPage(NavScroller):
  def __init__(self, buttons: list):
    super().__init__()
    fill(self._scroller, buttons)


__all__ = ["CHANGED", "GroupPage", "changed_buttons", "fill", "sort_buttons"]
