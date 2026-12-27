import threading
from collections.abc import Callable

from openpilot.common.time_helpers import system_time_valid
from openpilot.selfdrive.ui.lib.warning_gate import StandingGate
from openpilot.selfdrive.ui.lib.updater import BUSY, CHECK, Updater, UpdaterStatus
from openpilot.selfdrive.ui.mici.layouts.settings.device.device_layout import EngagedConfirmationButton
from openpilot.selfdrive.ui.mici.widgets.info import InfoLayoutMici
from openpilot.selfdrive.ui.mici.widgets.button import BigButton
from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.widgets.scroller import NavScroller

# The line under "check for updates", also why it can't be pressed. There is room for one line
STATUS_TEXT = {
  UpdaterStatus.DRIVING: "not while driving",
  UpdaterStatus.CAR_ON: "car counts as on, tap",
  UpdaterStatus.SWITCHED_OFF: "switched off",
  UpdaterStatus.CHECKING: "checking...",
  UpdaterStatus.DOWNLOADING: "downloading update...",
  UpdaterStatus.FINISHING: "finishing update...",
  UpdaterStatus.NO_ANSWER: "no answer, try again",
  UpdaterStatus.OFFLINE: "no internet, try again",
  UpdaterStatus.FAILED: "failed, tap to try again",
  UpdaterStatus.AVAILABLE: "new, tap to download",
  UpdaterStatus.READY: "ready to install",
  UpdaterStatus.UP_TO_DATE: "up to date",
  UpdaterStatus.NOT_CHECKED: "not checked yet",
}


def _split_description(desc: str) -> tuple[str, str, str, str] | None:
  # UpdaterCurrentDescription/UpdaterNewDescription format: "version / branch / commit / date"
  parts = [p.strip() for p in desc.split(" / ")]
  if len(parts) != 4:
    return None
  version, branch, commit, date = parts
  return version, branch, commit, date


class SoftwareInfoLayoutMici(InfoLayoutMici):
  def __init__(self):
    super().__init__("version", "", "branch", "")

  def _update_state(self):
    super()._update_state()

    desc = _split_description(ui_state.params.get("UpdaterCurrentDescription") or "")
    if desc is not None:
      version, branch, commit, date = desc
      self.subtext1.set_text(f"{version} ({date})")
      self.subtext2.set_text(f"{branch} ({commit})")
    else:
      self.subtext1.set_text(ui_state.params.get("Version") or "N/A")
      self.subtext2.set_text(ui_state.params.get("GitBranch") or "N/A")


class CheckUpdateButton(BigButton):
  """Always shown. The line under it says what the updater does, or why the button can't be pressed."""
  def __init__(self):
    self._txt_update_icon = gui_app.texture("icons_mici/settings/device/update.png", 64, 75)
    self._txt_up_to_date_icon = gui_app.texture("icons_mici/settings/device/up_to_date.png", 64, 64)
    super().__init__("check for updates", "", self._txt_update_icon)
    self._sub_label.set_font_size(30)
    self._updater = Updater(ui_state)

  def _get_label_font_size(self):
    # Smaller than usual so the title and the state line both fit
    return 38

  def _handle_mouse_release(self, mouse_pos: MousePos):
    super()._handle_mouse_release(mouse_pos)

    if not system_time_valid():
      dlg = BigDialog("", tr("Connect to Wi-Fi, then check again."))
      gui_app.push_widget(dlg)
      return
    self._updater.press(self._warn_while_on)

  def _warn_while_on(self, go_on: Callable[[], None]):
    gui_app.push_widget(RedWarning(go_on, "Only go on if the car is parked", f"Counts as on: {self._updater.why_on()}", gate=StandingGate()))

  @property
  def allowed(self) -> bool:
    return self._updater.allowed

  def check_for_update(self):
    self._updater.ask(CHECK)

  def _update_state(self):
    super()._update_state()

    status = self._updater.update()
    self.set_enabled(status.can_press)
    self.set_rotate_icon(status in BUSY)
    self.set_icon(self._txt_up_to_date_icon if status == UpdaterStatus.UP_TO_DATE else self._txt_update_icon)
    if self.get_value() != STATUS_TEXT[status]:
      self.set_value(STATUS_TEXT[status])


class InstallUpdateButton(BigButton):
  def __init__(self):
    super().__init__("install update", "", gui_app.texture("icons_mici/settings/device/reboot.png", 64, 70),
                     description="Restart to install the downloaded update.")
    self._sub_label.set_font_size(28)
    self._updater = Updater(ui_state)
    self.set_visible(lambda: self._updater.allowed and ui_state.params.get_bool("UpdateAvailable"))

  def _get_label_font_size(self):
    return 38

  def _update_state(self):
    super()._update_state()

    desc = _split_description(ui_state.params.get("UpdaterNewDescription") or "")
    value = f"{desc[0]} ({desc[1]})" if desc is not None else ""
    if self.get_value() != value:
      self.set_value(value)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    super()._handle_mouse_release(mouse_pos)

    def restart():
      if self._updater.allowed:  # the car may have been turned on while this waited
        self.set_enabled(False)
        threading.Thread(target=self._updater.install, daemon=True).start()

    if not ui_state.is_offroad():
      gui_app.push_widget(RedWarning(restart, "Restarts the comma: only go on if the car is parked", "It doesn't steer until it's back", gate=StandingGate()))
      return
    icon = gui_app.texture("icons_mici/settings/device/reboot.png", 64, 70)
    gui_app.push_widget(BigConfirmationDialog("slide to\nupdate", icon, restart))


class BranchSelectPage(NavScroller):
  def __init__(self, on_select: Callable[[str], None]):
    super().__init__()

    params = ui_state.params
    current_git_branch = params.get("GitBranch") or ""
    branches_str = params.get("UpdaterAvailableBranches") or ""
    branches = [b for b in branches_str.split(",") if b]

    for b in [current_git_branch, "devel-staging", "devel", "nightly", "nightly-dev", "master"]:
      if b in branches:
        branches.remove(b)
        branches.insert(0, b)

    current_target = params.get("UpdaterTargetBranch") or ""
    check_icon = gui_app.texture("icons_mici/settings/device/up_to_date.png", 64, 64)

    buttons = []
    for branch in branches:
      btn = BigButton(branch, "", check_icon if branch == current_target else None, scroll=True)
      btn.set_click_callback(lambda b=branch: self.dismiss(lambda: on_select(b)))
      buttons.append(btn)
    self._scroller.add_widgets(buttons)


class TargetBranchButton(BigButton):
  def __init__(self, check_update_btn: CheckUpdateButton):
    super().__init__("branch", ui_state.params.get("UpdaterTargetBranch") or "",
                     description="Pick the software branch to download. Picking one checks for "
                                 "updates on that branch right away, so switching branches "
                                 "needs no uninstall or reinstall.")
    self._check_update_btn = check_update_btn
    self.set_click_callback(self._on_click)
    self.set_visible(not ui_state.params.get_bool("IsTestedBranch"))
    self.set_enabled(lambda: check_update_btn.allowed)

  def _update_state(self):
    super()._update_state()

    target = ui_state.params.get("UpdaterTargetBranch") or ""
    if self.get_value() != target:
      self.set_value(target)
    # Shrink long branch names so the full name fits instead of being cut off
    self._sub_label.set_font_size(36 if len(target) <= 20 else 30 if len(target) <= 28 else 26)

  def _on_click(self):
    if not ui_state.params.get("UpdaterAvailableBranches"):
      gui_app.push_widget(BigDialog("", tr("Could not get the list of branches. Connect to the internet and try again.")))
      return
    gui_app.push_widget(BranchSelectPage(self._on_select))

  def _on_select(self, branch: str):
    ui_state.params.put("UpdaterTargetBranch", branch, block=True)
    self.set_value(branch)
    self._check_update_btn.check_for_update()


class SoftwareLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()

    def uninstall_openpilot_callback():
      ui_state.params.put_bool("DoUninstall", True, block=True)

    uninstall_openpilot_btn = EngagedConfirmationButton("uninstall openpilot", "uninstall",
                                                        gui_app.texture("icons_mici/settings/device/uninstall.png", 64, 64),
                                                        uninstall_openpilot_callback, exit_on_confirm=False,
                                                        description="Remove openpilot from this device.",
                                                        description_icon=gui_app.texture("icons_mici/setup/factory_reset.png", 64, 64))

    check_update_btn = CheckUpdateButton()
    self._scroller.add_widgets([
      SoftwareInfoLayoutMici(),
      check_update_btn,
      InstallUpdateButton(),
      TargetBranchButton(check_update_btn),
      uninstall_openpilot_btn,
    ])
