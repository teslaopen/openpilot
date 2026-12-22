"""Software settings for the small screen (comma 4).

Mirrors the Software page on the other teslaopen branches: current
version and branch, "check for updates" with its plain state, install a
downloaded update, pick the software branch to download, and uninstall.
"""
import subprocess
import threading
import pyray as rl
from enum import IntEnum
from collections.abc import Callable

from openpilot.common.time_helpers import system_time_valid
from openpilot.selfdrive.ui.mici.layouts.settings.device import EngagedConfirmationButton
from openpilot.selfdrive.ui.mici.widgets.button import BigButton
from openpilot.selfdrive.ui.mici.widgets.dialog import BigDialog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import UnifiedLabel
from openpilot.system.ui.widgets.scroller import NavScroller

UPDATER_TIMEOUT = 10.0  # seconds to wait for updater to respond


def _split_description(desc: str) -> tuple[str, str, str, str] | None:
  # UpdaterCurrentDescription/UpdaterNewDescription format: "version / branch / commit / date"
  parts = [p.strip() for p in desc.split(" / ")]
  if len(parts) != 4:
    return None
  version, branch, commit, date = parts
  return version, branch, commit, date


class UpdaterState(IntEnum):
  IDLE = 0
  WAITING_FOR_UPDATER = 1
  UPDATER_RESPONDING = 2


class SoftwareInfoLayoutMici(Widget):
  def __init__(self):
    super().__init__()
    self.set_rect(rl.Rectangle(0, 0, 360, 180))

    max_width = int(self._rect.width - 20)
    subheader_color = rl.Color(255, 255, 255, int(255 * 0.9 * 0.65))
    self._version_label = UnifiedLabel("version", 48, max_width=max_width, font_weight=FontWeight.DISPLAY, wrap_text=False)
    self._version_text = UnifiedLabel("", 36, max_width=max_width, text_color=subheader_color,
                                      font_weight=FontWeight.ROMAN, wrap_text=False, scroll=True)
    self._branch_label = UnifiedLabel("branch", 48, max_width=max_width, font_weight=FontWeight.DISPLAY, wrap_text=False)
    self._branch_text = UnifiedLabel("", 36, max_width=max_width, text_color=subheader_color,
                                     font_weight=FontWeight.ROMAN, wrap_text=False, scroll=True)

  def _update_state(self):
    super()._update_state()

    desc = _split_description(ui_state.params.get("UpdaterCurrentDescription") or "")
    if desc is not None:
      version, branch, commit, date = desc
      self._version_text.set_text(f"{version} ({date})")
      self._branch_text.set_text(f"{branch} ({commit})")
    else:
      self._version_text.set_text(ui_state.params.get("Version") or "N/A")
      self._branch_text.set_text(ui_state.params.get("GitBranch") or "N/A")

  def _render(self, _):
    self._version_label.set_position(self._rect.x + 20, self._rect.y - 10)
    self._version_label.render()
    self._version_text.set_position(self._rect.x + 20, self._rect.y + 68 - 25)
    self._version_text.render()
    self._branch_label.set_position(self._rect.x + 20, self._rect.y + 114 - 30)
    self._branch_label.render()
    self._branch_text.set_position(self._rect.x + 20, self._rect.y + 161 - 25)
    self._branch_text.render()


class CheckUpdateButton(BigButton):
  """Always shown. The title stays "check for updates" and the line under
  it says, in plain words, what is happening: checking, an update is
  available, up to date, or the check failed. While the car is on the
  button is disabled and that line says downloads only happen while the
  car is off.
  """
  UPDATER_PROC = "system.updated.updated"
  CHECK_FOR_UPDATE = "SIGUSR1"
  DOWNLOAD_UPDATE = "SIGHUP"

  # Updater internal states, in plain words
  STATE_TEXT = {
    "checking...": "checking...",
    "downloading...": "downloading update...",
    "finalizing update...": "finishing update...",
  }

  def __init__(self):
    self._txt_update_icon = gui_app.texture("icons_mici/settings/device/update.png", 64, 75)
    self._txt_up_to_date_icon = gui_app.texture("icons_mici/settings/device/up_to_date.png", 64, 64)
    super().__init__("check for updates", "", self._txt_update_icon)
    self._sub_label.set_font_size(30)

    self._waiting_for_updater_t: float | None = None
    self._state: UpdaterState = UpdaterState.IDLE
    self._updater_timed_out = False
    self._waiting_snapshot: tuple | None = None

  def _get_label_font_size(self):
    # Smaller than usual so the title and the state line both fit
    return 38

  def _handle_mouse_release(self, mouse_pos: MousePos):
    super()._handle_mouse_release(mouse_pos)

    if not system_time_valid():
      dlg = BigDialog("", tr("Connect to Wi-Fi, then check again."))
      gui_app.push_widget(dlg)
      return

    # Download only when an update is known to be available and the last
    # check did not fail; otherwise check again.
    failed_count = ui_state.params.get("UpdateFailedCount") or 0
    if ui_state.params.get_bool("UpdaterFetchAvailable") and int(failed_count) == 0 and not self._updater_timed_out:
      self._signal_updater(self.DOWNLOAD_UPDATE)
    else:
      self._signal_updater(self.CHECK_FOR_UPDATE)

  def check_for_update(self):
    self._signal_updater(self.CHECK_FOR_UPDATE)

  def _signal_updater(self, sig: str):
    self.set_enabled(False)
    self._state = UpdaterState.WAITING_FOR_UPDATER
    self._updater_timed_out = False
    self._waiting_for_updater_t = None
    self._waiting_snapshot = self._updater_snapshot()
    self.set_value("downloading update..." if sig == self.DOWNLOAD_UPDATE else "checking...")
    self.set_icon(self._txt_update_icon)

    def run():
      subprocess.run(f"pkill -{sig} -f {self.UPDATER_PROC}", shell=True)

    threading.Thread(target=run, daemon=True).start()

  def _updater_snapshot(self) -> tuple:
    # Changes when a check/download finishes, even if it finished before
    # we ever saw the updater leave "idle".
    return (str(ui_state.params.get("LastUpdateTime")),
            str(ui_state.params.get("UpdateFailedCount")),
            ui_state.params.get_bool("UpdaterFetchAvailable"))

  def _set_state_text(self, text: str):
    if self.get_value() != text:
      self.set_value(text)

  def _update_state(self):
    super()._update_state()

    if ui_state.started:
      # Still visible while the car is on, just not tappable, with the
      # reason on the button itself.
      self.set_rotate_icon(False)
      self.set_enabled(False)
      self._state = UpdaterState.IDLE
      self._updater_timed_out = False
      self._set_state_text("downloads only\nwhile the car is off")
      return

    updater_state = ui_state.params.get("UpdaterState") or ""
    failed_count = ui_state.params.get("UpdateFailedCount") or 0
    failed = int(failed_count) > 0 or self._updater_timed_out

    if self._state == UpdaterState.WAITING_FOR_UPDATER:
      self.set_enabled(False)
      self.set_rotate_icon(True)
      if updater_state != "idle":
        self._state = UpdaterState.UPDATER_RESPONDING
        self._set_state_text(self.STATE_TEXT.get(updater_state, updater_state))
      elif self._waiting_snapshot is not None and self._updater_snapshot() != self._waiting_snapshot:
        self._state = UpdaterState.IDLE

      # Recover from updater not responding (time invalid shortly after boot)
      if self._waiting_for_updater_t is None:
        self._waiting_for_updater_t = rl.get_time()

      if self._waiting_for_updater_t is not None and rl.get_time() - self._waiting_for_updater_t > UPDATER_TIMEOUT:
        self.set_rotate_icon(False)
        self._state = UpdaterState.IDLE
        self._updater_timed_out = True

    elif self._state == UpdaterState.UPDATER_RESPONDING:
      self.set_enabled(False)
      if updater_state == "idle":
        self.set_rotate_icon(False)
        self._state = UpdaterState.IDLE
      else:
        self.set_rotate_icon(True)
        self._set_state_text(self.STATE_TEXT.get(updater_state, updater_state))

    if self._state == UpdaterState.IDLE:
      failed = failed or self._updater_timed_out
      self.set_rotate_icon(False)
      self.set_enabled(True)
      if failed:
        self.set_icon(self._txt_update_icon)
        self._set_state_text("failed, tap to try again")
      elif ui_state.params.get_bool("UpdaterFetchAvailable"):
        self.set_icon(self._txt_update_icon)
        self._set_state_text("update available,\ntap to download")
      elif ui_state.params.get("LastUpdateTime"):
        self.set_icon(self._txt_up_to_date_icon)
        self._set_state_text("up to date")
      else:
        self.set_icon(self._txt_update_icon)
        self._set_state_text("not checked yet")

    if self._state != UpdaterState.WAITING_FOR_UPDATER:
      self._waiting_for_updater_t = None


class InstallUpdateButton(BigButton):
  def __init__(self):
    super().__init__("install update", "", gui_app.texture("icons_mici/settings/device/reboot.png", 64, 70))
    self._sub_label.set_font_size(28)
    self.set_visible(lambda: ui_state.is_offroad() and ui_state.params.get_bool("UpdateAvailable"))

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

    self.set_enabled(False)

    def run():
      ui_state.params.put_bool("DoReboot", True)

    threading.Thread(target=run, daemon=True).start()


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
    # Picking a branch checks for updates on that branch right away, so
    # switching branches needs no uninstall or reinstall.
    super().__init__("branch", ui_state.params.get("UpdaterTargetBranch") or "")
    self._check_update_btn = check_update_btn
    self.set_click_callback(self._on_click)
    self.set_visible(not ui_state.params.get_bool("IsTestedBranch"))
    self.set_enabled(lambda: ui_state.is_offroad())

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
    ui_state.params.put("UpdaterTargetBranch", branch)
    self.set_value(branch)
    self._check_update_btn.check_for_update()


class SoftwareLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()

    def uninstall_openpilot_callback():
      ui_state.params.put_bool("DoUninstall", True)

    uninstall_openpilot_btn = EngagedConfirmationButton("uninstall openpilot", "uninstall",
                                                        gui_app.texture("icons_mici/settings/device/uninstall.png", 64, 64),
                                                        uninstall_openpilot_callback, exit_on_confirm=False)

    check_update_btn = CheckUpdateButton()
    self._scroller.add_widgets([
      SoftwareInfoLayoutMici(),
      check_update_btn,
      InstallUpdateButton(),
      TargetBranchButton(check_update_btn),
      uninstall_openpilot_btn,
    ])
