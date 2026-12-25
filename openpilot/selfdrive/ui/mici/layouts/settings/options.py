"""The comma 4's page for the options that Tesla Open adds (common/options.py). The 3X's: layouts/settings/options.py."""

from openpilot.common.options import (
  OptionKeys as K,
)
from openpilot.selfdrive.ui.layouts.settings import options_text as text
from openpilot.selfdrive.ui.lib.settings_backup import (
  apply_backup, backup_summary, copy_path, make_backup, option_keys, saved_copy, share_text, store_copy,
)
from openpilot.selfdrive.ui.mici.widgets.button import BigButton
from openpilot.selfdrive.ui.mici.widgets.button import BigParamControl
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.selfdrive.ui.mici.widgets.qr import CodeDialog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller


class OptionsLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._scroller.add_widgets([
      BigParamControl("new menus", K.NEW_MENUS, description="On by default. All settings\nin eight groups.\nOff: the old settings pages."),
      *self._copies(),
    ])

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
