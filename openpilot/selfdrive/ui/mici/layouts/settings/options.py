"""The comma 4's page for the options that Tesla Open adds (common/options.py). The 3X's: layouts/settings/options.py."""
import time

from openpilot.common.options import (
  OptionKeys as K,
  LANE_CHANGE_DELAY_MAX, clamp_lane_change_delay,
  clamp_int,
)
from openpilot.selfdrive.ui.layouts.settings import options_text as text
from openpilot.selfdrive.ui.lib.alert_volumes import ROUTINE_VOLUMES
from openpilot.selfdrive.ui.lib.calm import LABELS as SCREEN_COLOR_LABELS
from openpilot.selfdrive.ui.lib.model_status import model_status
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM_LABELS
from openpilot.selfdrive.ui.lib.settings_backup import (
  apply_backup, backup_summary, copy_path, make_backup, option_keys, saved_copy, share_text, store_copy,
)
from openpilot.selfdrive.ui.lib.speed_limit import can_request_map, map_status_text, read_map_status, request_map
from openpilot.selfdrive.ui.lib.theme_path import THEME_LABELS
from openpilot.selfdrive.ui.mici.layouts.settings.initial_cruise_speed import SpeedPicker
from openpilot.selfdrive.ui.mici.widgets.button import BigButton
from openpilot.selfdrive.ui.mici.widgets.button import BigMultiParamToggle
from openpilot.selfdrive.ui.mici.widgets.button import BigMultiToggle
from openpilot.selfdrive.ui.mici.widgets.button import BigParamControl
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.selfdrive.ui.mici.widgets.dialog import SettingDescriptionDialog
from openpilot.selfdrive.ui.mici.widgets.qr import CodeDialog
from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller


class WarnedParamControl(BigParamControl):
  """Off is one tap. On only after its warning is accepted."""
  def __init__(self, title: str, key: str, warning: tuple[str, str], description: str):
    super().__init__(title, key, description=description)
    self._warning = warning

  def _handle_mouse_release(self, mouse_pos):
    if self._checked:
      super()._handle_mouse_release(mouse_pos)
    else:
      gui_app.push_widget(RedWarning(self._accept, *self._warning))

  def _accept(self):
    self.params.put_bool(self.param, True, block=True)
    self.set_checked(True)


class StepsButton(BigMultiToggle):
  """A saved number that has its own words. A tap takes the next one."""
  def __init__(self, title: str, key: str, values: tuple[int, ...], label, clamp, description: str):
    self._key, self._values, self._words, self._clamp = key, values, label, clamp
    super().__init__(title, [label(v) for v in values], select_callback=self._select, description=description)
    self.refresh()

  def _select(self, label: str):
    ui_state.params.put(self._key, self._values[self._options.index(label)])

  def refresh(self):
    saved = self._clamp(ui_state.params.get(self._key, return_default=True))
    self._options = [self._words(v) for v in self._values]  # km/h or mph
    self.set_value(self._words(min(self._values, key=lambda v: abs(v - saved))))


class LaneChangeDelayPicker(SpeedPicker):
  def show_event(self):
    super().show_event()
    self._unit_label.set_text("seconds after the signal")


class LaneChangeDelayButton(BigButton):
  """Wait between the turn signal and a lane change by itself, in tenths of a second."""
  def __init__(self):
    super().__init__("wait after signal", " ", description="How long the signal is on before the car changes lanes by itself.\n" +
                                                           "Turn the signal off within that time to cancel. At 0 there is no time to.\n" +
                                                           "Light taps flash about 2 seconds. For a longer wait, use the full lever.")
    self._picker = LaneChangeDelayPicker(self.refresh, self._get_options, self._set_delay)
    self.set_click_callback(lambda: gui_app.push_widget(self._picker))
    self.refresh()

  @staticmethod
  def _saved() -> int:
    return clamp_lane_change_delay(ui_state.params.get(K.SIGNAL_LANE_CHANGE_DELAY, return_default=True))

  def _get_options(self) -> tuple[list[float], int]:
    return [tenths / 10 for tenths in range(LANE_CHANGE_DELAY_MAX + 1)], self._saved()

  def _set_delay(self, seconds: float):
    ui_state.params.put(K.SIGNAL_LANE_CHANGE_DELAY, round(seconds * 10), block=True)

  def refresh(self):
    self.set_value(text.lane_change_delay_label(self._saved()))


class SpeedLimitMapButton(BigButton):
  """The speed limit map on the comma. A tap gets it now, also over a phone's hotspot."""
  def __init__(self):
    super().__init__("speed limit map", " ", description="Speed limits around you, up to\n10 MB. Comes by itself, also over\na phone's hotspot. " +
                                                          "Outside the US,\na whole state, while parked.\nMap data: OpenStreetMap contributors")
    self._status: dict | None = None
    self._read_at = 0.0
    self.set_click_callback(lambda: request_map(ui_state.params))
    self.set_enabled(lambda: can_request_map(self._status, ui_state.started))

  def _update_state(self):
    super()._update_state()
    if time.monotonic() - self._read_at > 0.5:
      self._status, self._read_at = read_map_status(ui_state.params), time.monotonic()
      self.set_value(map_status_text(self._status, ui_state.speed_limit_assist, ui_state.started, small=True))


class OptionsLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    widgets = [
      BigParamControl("new menus", K.NEW_MENUS, description="On by default. All settings\nin eight groups.\nOff: the old settings pages."),
      WarnedParamControl("this is a\n2025-26 maverick", K.THIS_IS_A_MAVERICK, (text.MAVERICK_WARNING, text.MAVERICK_WARNING_WHY),
                         "Off by default. Only if the comma says that it\ndoesn't recognize the car. Counts from the\ntruck's next start."),
      WarnedParamControl("lane change on\nsignal alone", K.SIGNAL_LANE_CHANGE, (text.LANE_CHANGE_WARNING, text.LANE_CHANGE_WARNING_WHY),
                         "Off: signal, then push the wheel gently toward the lane.\n" +
                         "On: above 20 mph the car also changes lanes by itself after you signal, even for an exit or a turn.\n" +
                         "A push on the wheel starts it sooner. At the edge of the road it waits for one.\n" +
                         "Check your blind spot yourself."),
      LaneChangeDelayButton(),
      BigParamControl("warn when the\ncar isn't steering", K.STEER_CHECK,
                      description="Off by default. Experimental.\n\"Take control\" when the wheel stays\naway from where it was sent for\n" +
                                  "about a second. It can be wrong."),
      BigParamControl("speed limit assist", K.SPEED_LIMIT_ASSIST,
                      description="Off by default. Shows the road's limit,\nfrom a map on the comma. Nothing\nfollows it: Ford's cruise keeps the\n" +
                                  "speed you set. Limits can be wrong."),
      StepsButton("speed limit offset", K.SPEED_LIMIT_OFFSET, tuple(range(text.SPEED_LIMIT_OFFSETS[0], text.SPEED_LIMIT_OFFSETS[1] + 1, 5)),
                  lambda v: text.speed_limit_offset_label(v, ui_state.is_metric), lambda v: clamp_int(v, *text.SPEED_LIMIT_OFFSETS, 0),
                  "Added to the road's limit.\nNever above your MAX."),
      BigMultiParamToggle("if the limit\nisn't known", K.SPEED_LIMIT_UNKNOWN, ["hold last limit", "go to my max"],
                          description="Hold: never speeds up by itself.\nMax: climbs back to your set maximum,\nalso on a small street."),
      SpeedLimitMapButton(),
      BigParamControl("say why it's\nslower than MAX", K.WHY_SLOWER,
                      description="Off by default. While openpilot controls\nthe speed: traffic, curve, limit or stop.\nText only."),
      BigParamControl("car ahead\nmoved chime", K.LEAD_DEPARTED_ALERT,
                      description="Off by default. Experimental.\nStanding behind a car, engaged:\na soft chime when it drives off.\n" +
                                  "Your car does nothing by itself.\nLook, then go. It can be late\nor stay silent."),
      BigParamControl("check the\nlight chime", K.GREEN_LIGHT_ALERT,
                      description="Off by default. Experimental.\nStanding still, engaged: a chime\nwhen the wait may be over.\n" +
                                  "It does not see the color of the\nlight and can be wrong. Look.\nYour car does nothing by itself."),
      BigMultiParamToggle("volume of\nroutine sounds", K.ROUTINE_ALERT_VOLUME, [f"{v:.0%}" for v in ROUTINE_VOLUMES],
                          description="Only the engage sound and the\ntwo chimes. Every other sound\nkeeps its volume."),
      BigParamControl("quick controls\nbeside the road", K.QUICK_CONTROLS,
                      description="Off by default. On the driving\nscreen, swipe right: big keys for\nlane position, colors, sounds and\nmore. " +
                                  "They change the same settings\nas here. An alert, or 5 seconds\nwithout a touch, brings the road back."),
      BigParamControl("say what is on", K.STATUS_LINE,
                      description="Off by default. One line along the\nbottom of the driving screen: steering,\ncruise and the real gap.\nText only."),
      BigParamControl("show your speed", K.OWN_SPEED,
                      description="Off by default. Your speed in the\nupper right corner while driving.\nAn alert comes instead of it."),
      BigParamControl("how long you've\nbeen standing", K.STANDSTILL_TIMER,
                      description="Off by default. Minutes and seconds,\nafter 3 seconds at a stop.\nA display only."),
      BigParamControl("developer\nheads-up display", K.DEVELOPER_HUD,
                      description="Off by default. Steering, cruise,\nthe car ahead and what is wrong,\nin words. Text only."),
      BigMultiParamToggle("screen\ncolors", K.SCREEN_COLORS, [label.lower() for label in SCREEN_COLOR_LABELS],
                          description="Calm: softer path, lines and\nnumbers, more so at night, so you\nsee more of the camera picture.\n" +
                                      "Bright: the strong colors from before.\nWarnings that need you always come\nat full strength."),
      BigMultiParamToggle("screen\nat night", K.SCREEN_NIGHT_DIM, [label.lower() for label in NIGHT_DIM_LABELS],
                          description="Darker than normal when it is\ndark outside. Normal while an alert\nshows. Daylight does not change."),
      BigMultiParamToggle("driving path\ncolor", K.THEME, [label.lower() for label in THEME_LABELS],
                          description="Only the path on the driving\nscreen changes. The normal path\nturns from green to red as the car\n" +
                                      "slows, a fixed color hides that.\nRainbow path wins over this."),
      BigParamControl("rainbow path", K.RAINBOW_PATH,
                      description="Off by default. Display only:\na fixed rainbow instead of green.\nIt hides that the path turns\nred as the car slows."),
      self._model_files(),
      *self._copies(),
    ]
    for button in widgets:
      if button.text in ("speed limit offset", "if the limit\nisn't known", "say why it's\nslower than MAX"):
        button.set_visible(lambda: ui_state.has_longitudinal_control)  # the truck's own cruise doesn't know them
    self._scroller.add_widgets(widgets)

  @staticmethod
  def _model_files() -> BigButton:
    button = BigButton("driving\nmodel files", "check")
    button.set_click_callback(lambda: gui_app.push_widget(SettingDescriptionDialog("driving model files", "\n".join(model_status()))))
    return button

  def _copies(self) -> list[BigButton]:
    save, back, code = BigButton("save settings copy", " "), BigButton("put settings back", "parked only"), BigButton("show settings\nas a code", "for a phone")
    save.set_click_callback(self._save_copy)
    back.set_click_callback(self._put_back)
    code.set_click_callback(lambda: gui_app.push_widget(
      CodeDialog("my settings", "scan with a phone", share_text(ui_state.params, option_keys(), text.default_of(ui_state.params)))))
    return [save, back, code]

  @staticmethod
  def _save_copy():
    backup = make_backup(ui_state.params, option_keys())
    as_file = f"\nAlso as a file: {copy_path()}" if store_copy(ui_state.params, backup) else ""
    gui_app.push_widget(BigDialog("settings copy saved", f"{backup_summary(backup)}{as_file}\n" +
                                                          "Accepted warnings, driver monitoring\nand calibration were not copied."))

  @staticmethod
  def _put_back():
    def parked() -> bool:
      if not ui_state.is_offroad():
        gui_app.push_widget(BigDialog("park first", "Settings are only put back\nwhile parked."))
      return ui_state.is_offroad()

    def confirmed():
      if parked():  # the car may have started while the question was open
        outcome = apply_backup(ui_state.params, backup, option_keys())
        gui_app.push_widget(BigDialog("settings put back", f"{len(outcome['applied'])} restored, {len(outcome['ignored'])} left out for safety.\n" +
                                                            "Check every option before driving."))

    backup, errors, _ = saved_copy(ui_state.params)
    if backup is None:
      gui_app.push_widget(BigDialog("nothing to put back", "; ".join(errors) + "."))
    elif parked():
      icon = gui_app.texture("icons_mici/buttons/button_circle_red.png", 180, 180)
      gui_app.push_widget(BigConfirmationDialog("slide to put\nsettings back", icon, confirmed, red=True))
