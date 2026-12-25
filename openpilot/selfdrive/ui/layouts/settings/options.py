"""The 3X's page for the options that Tesla Open adds (common/options.py). The comma 4's: mici/layouts/settings/options.py."""
from openpilot.common.options import (
  OptionKeys as K,
)
from openpilot.common.params import Params
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_ACCEL_PROFILE, PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM
from openpilot.selfdrive.ui.layouts.settings import options_text as text
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets import DialogResult, Widget
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
from openpilot.system.ui.widgets.list_view import ListItem, button_item, multiple_button_item, toggle_item
from openpilot.system.ui.widgets.scroller_tici import Scroller

DRIVING_FEEL = (PARAM_LANE_OFFSET_CM, PARAM_FOLLOW_DISTANCE, PARAM_ACCEL_PROFILE, PARAM_DECEL_PROFILE)


def reset_options(params) -> None:
  for key in (*text.RESET_KEYS, *DRIVING_FEEL):
    default = text.default_of(params)(key)
    if isinstance(default, bool):
      params.put_bool(key, default)
    else:
      params.put(key, default)


def tell(title: str, body: str) -> None:
  gui_app.push_widget(ConfirmDialog(f"<h1>{title}</h1><br>{body}", "Done", cancel_text="", rich=True))


class OptionsLayout(Widget):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._items: list[ListItem] = []
    self._refreshers = []  # each puts the saved value into its row
    self._build()
    self._scroller = Scroller(self._items, line_separator=True, spacing=0)

  # rows

  def _toggle(self, key: str, title: str, description: str, warning: tuple[str, str] | None = None, enabled=True):
    """With a warning: off is one tap, on counts only after it is accepted."""
    def changed(on: bool):
        self._params.put_bool(key, on)

    def refresh():
      item.action_item.set_state(self._params.get_bool(key))

    item = toggle_item(title, description, self._params.get_bool(key), callback=changed, enabled=enabled)
    self._refreshers.append(refresh)
    self._items.append(item)

  def _choice(self, key: str, title: str, description: str, labels: list[str], clamp, button_width: int):
    def saved() -> int:
      return clamp(self._params.get(key, return_default=True))
    item = multiple_button_item(title, description, labels, saved(), button_width=button_width, callback=lambda i: self._params.put(key, i))
    self._refreshers.append(lambda: item.action_item.set_selected_button(saved()))
    self._items.append(item)


  def _build(self):
    self._toggle(K.NEW_MENUS, "New menus", text.NEW_MENUS)
    self._items.append(button_item("Reset to Defaults", "Reset", text.RESET_WARNING, callback=self._reset, enabled=ui_state.is_offroad))

  def _reset(self):
    def confirmed(result: DialogResult):
      if result == DialogResult.CONFIRM and ui_state.is_offroad():
        reset_options(self._params)
        self.refresh()
    gui_app.push_widget(ConfirmDialog(f"<h1>Reset to Defaults</h1><br><p>{text.RESET_WARNING}</p>", "Reset All", rich=True, callback=confirmed))

  # page

  def refresh(self):
    for refresh in self._refreshers:
      refresh()

  def show_event(self):
    super().show_event()
    self._scroller.show_event()
    self.refresh()

  def _render(self, rect):
    self._scroller.render(rect)
