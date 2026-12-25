"""The comma 4's page for the options that Tesla Open adds (common/options.py). The 3X's: layouts/settings/options.py."""

from openpilot.common.options import (
  OptionKeys as K,
)
from openpilot.selfdrive.ui.layouts.settings import options_text as text
from openpilot.selfdrive.ui.lib.alert_volumes import ROUTINE_VOLUMES
from openpilot.selfdrive.ui.lib.calm import LABELS as SCREEN_COLOR_LABELS
from openpilot.selfdrive.ui.lib.model_status import model_status
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM_LABELS
from openpilot.selfdrive.ui.lib.settings_backup import (
  apply_backup, backup_summary, copy_path, make_backup, option_keys, saved_copy, share_text, store_copy,
)
from openpilot.selfdrive.ui.lib.theme_path import THEME_LABELS
from openpilot.selfdrive.ui.mici.widgets.button import BigButton
from openpilot.selfdrive.ui.mici.widgets.button import BigMultiParamToggle
from openpilot.selfdrive.ui.mici.widgets.button import BigParamControl
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.selfdrive.ui.mici.widgets.dialog import SettingDescriptionDialog
from openpilot.selfdrive.ui.mici.widgets.qr import CodeDialog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller


class OptionsLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._scroller.add_widgets([
      BigParamControl("new menus", K.NEW_MENUS, description="On by default. All settings\nin eight groups.\nOff: the old settings pages."),
      BigParamControl("warn when the\ncar isn't steering", K.STEER_CHECK,
                      description="Off by default. Experimental.\n\"Take control\" when the wheel stays\naway from where it was sent for\n" +
                                  "about a second. It can be wrong."),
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
    ])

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
