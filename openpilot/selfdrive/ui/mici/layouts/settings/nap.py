"""NAP settings panel for the comma 4 / mici UI tree.

Mirrors selfdrive/ui/layouts/settings/nap.py for the BigButton/NavScroller
vocabulary used on the comma 4. Phase 1 stub: three controls (pedal
interceptor toggle, radar enabled toggle, flash EPAS button).
Subsequent phases add the rest.
"""
from openpilot.common.params import Params
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigButton
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.common.extra_cameras import check_extra_cameras
from openpilot.selfdrive.ui.mici.layouts.settings.nap_script import launch_script
from openpilot.selfdrive.ui.layouts.settings.nap_content import (
  BACKUP_EPAS_INSTRUCTIONS,
  FLASH_EPAS_INSTRUCTIONS,
  RESTORE_EPAS_INSTRUCTIONS,
  CALIBRATE_PEDAL_INSTRUCTIONS,
)
from openpilot.selfdrive.ui.layouts.settings.nap_setup import GuidedSetup, SetupAdapter
from opendbc.car.tesla.preap.nap_params import NAPParamKeys


def _reboot_dialog() -> None:
  def confirm():
    Params().put_bool("DoReboot", True)
  icon = gui_app.texture("icons_mici/settings/device/reboot.png", 64, 70)
  gui_app.push_widget(BigConfirmationDialog("slide to\nreboot now", icon, confirm))


def _reboot_on_toggle(_):
  _reboot_dialog()


def _confirm_then_flash(slider_title: str, runner_title: str, instructions: str, module: str):
  """Slide-to-confirm dialog before launching a destructive EPAS script.

  Adds a deliberate gesture before an irreversible firmware operation.
  Read-only operations (extract, calibration, test) skip this.
  """
  def confirm():
    launch_script(runner_title, instructions, module)
  icon = gui_app.texture("icons_mici/buttons/button_circle_red.png", 180, 180)
  gui_app.push_widget(BigConfirmationDialog(slider_title, icon, confirm, red=True))


class NAPLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._setup = SetupAdapter()
    self._params.put_bool(NAPParamKeys.FORCE_PRE_AP, True)

    # EPAS is gated on live Park/zero-speed state, not offroad: the ECU
    # only answers when the car is on. The script rechecks direct CAN.

    guided_btn = BigButton("guided setup", "start here")
    guided_btn.set_click_callback(lambda: gui_app.push_widget(GuidedSetup({
      "backup_epas": lambda: launch_script("Save a copy of the steering software", BACKUP_EPAS_INSTRUCTIONS, "scripts.nap.extract_epas"),
      "flash_epas": lambda: _confirm_then_flash("slide to\nupdate steering", "Update the steering software", FLASH_EPAS_INSTRUCTIONS, "scripts.nap.flash_epas"),
      "calibrate_pedal": lambda: launch_script("Teach the comma pedal", CALIBRATE_PEDAL_INSTRUCTIONS, "scripts.nap.calibrate_pedal"),
    })))

    # ── Advanced ─────────────────────────────────────
    backup_epas_btn = BigButton("save steering copy", "changes nothing")
    backup_epas_btn.set_click_callback(
      lambda: launch_script("Save a copy of the steering software", BACKUP_EPAS_INSTRUCTIONS,
                            "scripts.nap.extract_epas",
                            ))
    backup_epas_btn.set_enabled(self._setup.epas_ready)

    flash_epas_btn = BigButton("update steering", "software")
    flash_epas_btn.set_click_callback(
      lambda: _confirm_then_flash(
        "slide to\nupdate steering",
        "Update the steering software", FLASH_EPAS_INSTRUCTIONS, "scripts.nap.flash_epas",
      ))
    flash_epas_btn.set_enabled(self._setup.epas_ready)

    restore_epas_btn = BigButton("undo steering", "put original back")
    restore_epas_btn.set_click_callback(
      lambda: _confirm_then_flash(
        "slide to\nundo steering",
        "Put the original software back", RESTORE_EPAS_INSTRUCTIONS, "scripts.nap.restore_epas",
      ))
    restore_epas_btn.set_enabled(self._setup.epas_ready)

    def _extra_cameras():
      result = check_extra_cameras()
      gui_app.push_widget(BigDialog("extra cameras", f"{result.title}. {result.body}\n{result.detail}"))

    extra_cameras_btn = BigButton("extra cameras", "check backup / mirror")
    extra_cameras_btn.set_click_callback(_extra_cameras)

    self._scroller.add_widgets([
      guided_btn,
      backup_epas_btn,
      flash_epas_btn,
      restore_epas_btn,
      extra_cameras_btn,
    ])
