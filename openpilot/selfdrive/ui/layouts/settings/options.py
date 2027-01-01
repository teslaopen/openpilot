"""The 3X's page for the options that Tesla Open adds (common/options.py). The comma 4's: mici/layouts/settings/options.py."""
from openpilot.common.options import (
  OptionKeys as K,
  LANE_CHANGE_DELAY_MAX, clamp_lane_change_delay,
  clamp_int,
)
from openpilot.common.params import Params
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_ACCEL_PROFILE, PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM
from openpilot.selfdrive.navigation.phone_code import PARAM_ON, switch
from openpilot.selfdrive.ui.layouts.settings import options_text as text
from openpilot.selfdrive.ui.lib.alert_volumes import ROUTINE_VOLUMES, clamp_routine_volume
from openpilot.selfdrive.ui.lib.calm import LABELS as SCREEN_COLOR_LABELS, clamp_screen_colors
from openpilot.selfdrive.ui.lib.model_status import model_status
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM_LABELS, clamp_night_dim
from openpilot.selfdrive.ui.lib.settings_backup import BACKUP_PARAM, apply_backup, backup_summary, copy_path, make_backup, parse_backup, saved_copy
from openpilot.selfdrive.ui.lib.settings_backup import option_keys, share_text, store_copy
from openpilot.selfdrive.ui.lib.speed_limit import can_request_map, map_status_text, read_map_status, request_map
from openpilot.selfdrive.ui.lib.theme_path import THEME_LABELS, clamp_theme_index
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.code_page import CodePage
from openpilot.selfdrive.ui.widgets.connect_phone import ConnectPhonePage
from openpilot.selfdrive.ui.widgets.driving_feel import HoldStepperAction
from openpilot.selfdrive.ui.widgets.driving_feel import StepperAction, stepper_item
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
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
      if warning is None or not on:
        self._params.put_bool(key, on)
        return
      item.action_item.set_state(False)
      gui_app.push_widget(WarningDialog(*warning, "Keep it off", accepted))

    def accepted(result: DialogResult):
      if result == DialogResult.CONFIRM:
        self._params.put_bool(key, True, block=True)
      refresh()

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

  def _stepper(self, key: str, title: str, description: str, clamp, label, low: int, high: int, step: int = 1, action=None):
    def saved() -> int:
      return clamp(self._params.get(key, return_default=True))
    stepper = (action or StepperAction)(value=saved(), min_value=low, max_value=high, step=step, label_fn=label, center_width=240,
                                        callback=lambda v: self._params.put(key, v))
    self._refreshers.append(lambda: stepper.set_value(saved()))
    self._items.append(stepper_item(title, description, stepper))

  def _only_with_openpilot_speed(self):
    """The last row does nothing while the truck's own cruise controls the speed."""
    self._items[-1].set_visible(lambda: ui_state.has_longitudinal_control)

  def _on_phone_page(self, on: bool):
    switch(self._params, on)
    if on and self._params.get_bool("NavigationEnabled"):
      gui_app.push_widget(ConnectPhonePage())

  def _build(self):
    self._toggle(K.NEW_MENUS, "New menus", text.NEW_MENUS)
    self._toggle(K.THIS_IS_A_MAVERICK, "This is a 2025-26 Maverick", text.MAVERICK, (text.MAVERICK_WARNING, text.MAVERICK_WARNING_WHY),
                 enabled=ui_state.is_offroad)

    self._toggle(K.SIGNAL_LANE_CHANGE, "Lane changes on the signal alone", text.LANE_CHANGE, (text.LANE_CHANGE_WARNING, text.LANE_CHANGE_WARNING_WHY))
    self._stepper(K.SIGNAL_LANE_CHANGE_DELAY, "Wait after the signal", text.LANE_CHANGE_DELAY, clamp_lane_change_delay, text.lane_change_delay_label,
                  0, LANE_CHANGE_DELAY_MAX, action=HoldStepperAction)

    self._toggle(K.STEER_CHECK, "Warn when the car isn't steering", text.STEER_CHECK)

    self._toggle(K.SPEED_LIMIT_ASSIST, "Speed limit assist", text.SPEED_LIMIT)
    low, high = text.SPEED_LIMIT_OFFSETS
    self._stepper(K.SPEED_LIMIT_OFFSET, "Speed limit offset", text.SPEED_LIMIT_OFFSET, lambda v: clamp_int(v, low, high, 0),
                  lambda v: text.speed_limit_offset_label(v, ui_state.is_metric), low, high)
    self._only_with_openpilot_speed()
    self._choice(K.SPEED_LIMIT_UNKNOWN, "Where the limit isn't known", text.SPEED_LIMIT_UNKNOWN, list(text.SPEED_LIMIT_UNKNOWN_LABELS),
                 lambda v: clamp_int(v, 0, 1, 0), 380)
    self._only_with_openpilot_speed()
    speed_limit_map = button_item("Speed limit map", "Get now", text.SPEED_LIMIT_MAP, callback=lambda: request_map(self._params),
                                  enabled=lambda: can_request_map(read_map_status(self._params), ui_state.started))
    speed_limit_map.action_item.set_value(lambda: map_status_text(read_map_status(self._params), ui_state.speed_limit_assist, ui_state.started))
    self._items.append(speed_limit_map)

    self._toggle(K.WHY_SLOWER, "Say why it goes slower than MAX", text.WHY_SLOWER)
    self._only_with_openpilot_speed()

    self._toggle(K.LEAD_DEPARTED_ALERT, "Chime when the car ahead drives off", text.LEAD_DEPARTED)
    self._toggle(K.GREEN_LIGHT_ALERT, "Chime to check the light", text.GREEN_LIGHT)
    self._choice(K.ROUTINE_ALERT_VOLUME, "Volume of routine sounds", text.ROUTINE_VOLUME, [f"{v:.0%}" for v in ROUTINE_VOLUMES], clamp_routine_volume, 180)

    self._toggle(K.NEW_LOOK, "New driving screen, numbers at the sides", text.NEW_LOOK)
    self._toggle(K.QUICK_CONTROLS, "Quick controls on the driving screen", text.QUICK_CONTROLS)
    self._toggle(K.STATUS_LINE, "Say what is on", text.STATUS_LINE)
    self._toggle(K.STANDSTILL_TIMER, "How long you have been standing", text.STANDSTILL_TIMER)
    self._toggle(K.MARK_KEY, "MARK key for the drive log", text.MARK_KEY)
    self._toggle(K.DEVELOPER_HUD, "Developer heads-up display (HUD)", text.DEVELOPER_HUD)

    self._choice(K.SCREEN_COLORS, "Screen colors", text.SCREEN_COLORS, list(SCREEN_COLOR_LABELS), clamp_screen_colors, 240)
    self._choice(K.SCREEN_NIGHT_DIM, "Screen at night", text.NIGHT_DIM, list(NIGHT_DIM_LABELS), clamp_night_dim, 240)
    self._choice(K.THEME, "Color of the driving path", text.THEME, list(THEME_LABELS), clamp_theme_index, 200)
    self._toggle(K.RAINBOW_PATH, "Rainbow driving path", text.RAINBOW)

    self._toggle("NavigationEnabled", "Navigation", text.NAVIGATION)
    phone_page = toggle_item("Send places from a phone", text.PHONE_PAGE, self._params.get_bool(PARAM_ON), callback=self._on_phone_page)
    self._refreshers.append(lambda: phone_page.action_item.set_state(self._params.get_bool(PARAM_ON)))
    self._items.append(phone_page)
    self._items.append(button_item("Connect a phone", "Show code", "Shows a code to scan or type. Each phone needs it once.",
                                   callback=lambda: gui_app.push_widget(ConnectPhonePage()),
                                   enabled=lambda: self._params.get_bool("NavigationEnabled") and self._params.get_bool(PARAM_ON)))

    self._items.append(button_item("Driving model files", "Check", text.MODEL_FILES,
                                   callback=lambda: tell("Driving model files", "".join(f"<p>{line}</p>" for line in model_status()))))

    save = button_item("Save a copy of my settings", "Save a copy", text.SAVE_COPY, callback=self._save_copy)
    save.action_item.set_value(lambda: backup_summary(parse_backup(self._params.get(BACKUP_PARAM))[0]))
    self._items += [
      save,
      button_item("Put my saved settings back", "Put back", text.PUT_BACK, callback=self._put_back, enabled=ui_state.is_offroad),
      button_item("Show my settings as a code", "Show", text.SHOW_CODE, callback=self._show_code),
    ]
    self._items.append(button_item("Reset to Defaults", "Reset", text.RESET_WARNING, callback=self._reset, enabled=ui_state.is_offroad))

  # a copy of the settings

  def _save_copy(self):
    backup = make_backup(self._params, option_keys())
    as_file = f" Also as a file, to copy to a computer: {copy_path()}." if store_copy(self._params, backup) else ""
    tell("Settings copy saved", f"<p>{backup_summary(backup)}{as_file} Accepted warnings, driver monitoring and calibration were not copied.</p>")

  def _show_code(self):
    gui_app.push_widget(CodePage("My settings", list(text.CODE_PAGE_LINES), share_text(self._params, option_keys(), text.default_of(self._params))))

  def _put_back(self):
    backup, errors, from_file = saved_copy(self._params)
    if backup is None:
      tell("Nothing to put back", f"<p>{'; '.join(errors)}.</p>")
      return

    def confirmed(result: DialogResult):
      if result != DialogResult.CONFIRM:
        return
      if not ui_state.is_offroad():  # the car started while the question was open
        tell("Park first", "<p>Settings are only put back while parked.</p>")
        return
      outcome = apply_backup(self._params, backup, option_keys())
      self.refresh()
      tell("Settings put back", f"<p>{len(outcome['applied'])} settings restored, {len(outcome['ignored'])} left out for safety. " +
                                "Check every option before driving.</p>")

    content = (f"<h1>Put saved settings back?</h1><br><p>{backup_summary(backup)}{' From the file you put here.' if from_file else ''} " +
               "Experimental options that were on will be on again. What stands behind a safety warning stays as it is now. " +
               "Only do this parked, then check every option.</p>")
    gui_app.push_widget(ConfirmDialog(content, "Put back", cancel_text="Keep current settings", rich=True, callback=confirmed))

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
