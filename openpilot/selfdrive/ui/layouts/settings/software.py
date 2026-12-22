import subprocess
import time
import datetime
from openpilot.common.swaglog import cloudlog
from openpilot.common.time_helpers import system_time_valid
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.multilang import tr, trn
from openpilot.system.ui.widgets import Widget, DialogResult
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
from openpilot.system.ui.widgets.list_view import button_item, text_item, ListItem
from openpilot.system.ui.widgets.option_dialog import MultiOptionDialog
from openpilot.system.ui.widgets.scroller_tici import Scroller

# TODO: remove this. updater fails to respond on startup if time is not correct
UPDATED_TIMEOUT = 10  # seconds to wait for updated to respond

# Mapping updater internal states to plain, translated display strings
STATE_TO_DISPLAY_TEXT = {
  "checking...": tr("checking for updates..."),
  "downloading...": tr("downloading update..."),
  "finalizing update...": tr("finishing update..."),
}


def time_ago(date: datetime.datetime | None) -> str:
  if not date:
    return tr("never")

  if not system_time_valid():
    return date.strftime("%a %b %d %Y")

  now = datetime.datetime.now(datetime.UTC)
  if date.tzinfo is None:
    date = date.replace(tzinfo=datetime.UTC)

  diff_seconds = int((now - date).total_seconds())
  if diff_seconds < 60:
    return tr("now")
  if diff_seconds < 3600:
    m = diff_seconds // 60
    return trn("{} minute ago", "{} minutes ago", m).format(m)
  if diff_seconds < 86400:
    h = diff_seconds // 3600
    return trn("{} hour ago", "{} hours ago", h).format(h)
  if diff_seconds < 604800:
    d = diff_seconds // 86400
    return trn("{} day ago", "{} days ago", d).format(d)
  return date.strftime("%a %b %d %Y")


class SoftwareLayout(Widget):
  def __init__(self):
    super().__init__()

    self._onroad_label = ListItem(lambda: tr("Updates are only downloaded while the car is off."), action_item=None)
    self._version_item = text_item(lambda: tr("Current Version"), ui_state.params.get("UpdaterCurrentDescription") or "")
    # Always shown, even while the car is on (then it is disabled and the
    # warning above it explains why). The state next to it says, in plain
    # words, whether it is checking, an update is available, it is up to
    # date, or the check failed.
    self._download_btn = button_item(lambda: tr("Check for updates"), lambda: tr("CHECK"),
                                     description=lambda: tr("See whether a newer version is ready. "
                                                            "Downloads only happen while the car is off."),
                                     callback=self._on_download_update)

    # Install button is initially hidden
    self._install_btn = button_item(lambda: tr("Install Update"), lambda: tr("INSTALL"), callback=self._on_install_update)
    self._install_btn.set_visible(False)

    # Track waiting-for-updater transition to avoid brief re-enable while still idle
    self._waiting_for_updater = False
    self._waiting_start_ts: float = 0.0
    self._waiting_action = "check"  # "check" or "download", for the state text
    self._updater_timed_out = False
    self._waiting_snapshot: tuple | None = None

    # Branch switcher. Short title so the full branch name next to it has
    # room; tapping the row also shows the full name in the description.
    self._branch_btn = button_item(lambda: tr("Branch"), lambda: tr("SELECT"),
                                   description=lambda: tr("Software branch to download: {}").format(
                                     ui_state.params.get("UpdaterTargetBranch") or tr("not set")),
                                   callback=self._on_select_branch)
    self._branch_btn.set_visible(not ui_state.params.get_bool("IsTestedBranch"))
    self._branch_btn.action_item.set_value(ui_state.params.get("UpdaterTargetBranch") or "")
    self._branch_dialog: MultiOptionDialog | None = None

    self._scroller = Scroller([
      self._onroad_label,
      self._version_item,
      self._download_btn,
      self._install_btn,
      self._branch_btn,
      button_item(lambda: tr("Uninstall"), lambda: tr("UNINSTALL"), callback=self._on_uninstall),
    ], line_separator=True, spacing=0)

  def show_event(self):
    super().show_event()
    self._scroller.show_event()

  def _render(self, rect):
    self._scroller.render(rect)

  def _update_state(self):
    # Show/hide onroad warning
    self._onroad_label.set_visible(ui_state.is_onroad())

    # Update current version and release notes
    current_desc = ui_state.params.get("UpdaterCurrentDescription") or ""
    current_release_notes = (ui_state.params.get("UpdaterCurrentReleaseNotes") or b"").decode("utf-8", "replace")
    self._version_item.action_item.set_text(current_desc)
    self._version_item.set_description(current_release_notes)

    # "Check for updates" is always visible. While the car is on it is
    # disabled and the warning above it says downloads only happen while
    # the car is off.
    self._download_btn.set_visible(True)
    if ui_state.is_onroad():
      self._waiting_for_updater = False

    updater_state = ui_state.params.get("UpdaterState") or "idle"
    failed_count = ui_state.params.get("UpdateFailedCount") or 0
    fetch_available = ui_state.params.get_bool("UpdaterFetchAvailable")
    update_available = ui_state.params.get_bool("UpdateAvailable")

    if updater_state != "idle":
      # Updater responded
      self._waiting_for_updater = False
      self._updater_timed_out = False
      self._download_btn.action_item.set_enabled(False)
      # Use the mapping, with a fallback to the original state string
      display_text = STATE_TO_DISPLAY_TEXT.get(updater_state, updater_state)
      self._download_btn.action_item.set_value(display_text)
    elif self._waiting_for_updater and self._waiting_snapshot is not None and \
        self._updater_snapshot() != self._waiting_snapshot:
      # Finished before we ever saw the updater leave "idle"; fall through
      # to the plain idle states below on the next frame.
      self._waiting_for_updater = False
      self._download_btn.action_item.set_enabled(ui_state.is_offroad())
    elif self._waiting_for_updater:
      # Tapped, but the updater has not answered yet: say so right away
      # instead of leaving the old state on screen.
      self._download_btn.action_item.set_enabled(False)
      self._download_btn.action_item.set_value(
        tr("downloading update...") if self._waiting_action == "download" else tr("checking for updates..."))
      if time.monotonic() - self._waiting_start_ts > UPDATED_TIMEOUT:
        cloudlog.info("software: Timed out waiting for updater state change")
        self._waiting_for_updater = False
        self._updater_timed_out = True
    else:
      if failed_count > 0 or self._updater_timed_out:
        self._download_btn.action_item.set_value(tr("failed to check for update"))
        self._download_btn.action_item.set_text(tr("CHECK"))
      elif fetch_available:
        self._download_btn.action_item.set_value(tr("update available"))
        self._download_btn.action_item.set_text(tr("DOWNLOAD"))
      else:
        last_update = ui_state.params.get("LastUpdateTime")
        if last_update:
          formatted = time_ago(last_update)
          self._download_btn.action_item.set_value(tr("up to date, last checked {}").format(formatted))
        else:
          self._download_btn.action_item.set_value(tr("not checked yet"))
        self._download_btn.action_item.set_text(tr("CHECK"))

      self._download_btn.action_item.set_enabled(ui_state.is_offroad())

    # Update target branch button value (full branch name; the list row
    # shrinks the text to fit instead of cutting it off)
    current_branch = ui_state.params.get("UpdaterTargetBranch") or ""
    self._branch_btn.action_item.set_value(current_branch)
    self._branch_btn.action_item.set_enabled(ui_state.is_offroad())

    # Update install button
    self._install_btn.set_visible(ui_state.is_offroad() and update_available)
    if update_available:
      new_desc = ui_state.params.get("UpdaterNewDescription") or ""
      new_release_notes = (ui_state.params.get("UpdaterNewReleaseNotes") or b"").decode("utf-8", "replace")
      self._install_btn.action_item.set_text(tr("INSTALL"))
      self._install_btn.action_item.set_value(new_desc)
      self._install_btn.set_description(new_release_notes)
      # Enable install button for testing (like Qt showEvent)
      self._install_btn.action_item.set_enabled(True)
    else:
      self._install_btn.set_visible(False)

  def _updater_snapshot(self) -> tuple:
    return (str(ui_state.params.get("LastUpdateTime")),
            str(ui_state.params.get("UpdateFailedCount")),
            ui_state.params.get_bool("UpdaterFetchAvailable"))

  def _start_updater(self, action: str):
    self._waiting_action = action
    self._waiting_for_updater = True
    self._waiting_start_ts = time.monotonic()
    self._updater_timed_out = False
    self._waiting_snapshot = self._updater_snapshot()
    self._download_btn.action_item.set_enabled(False)
    self._download_btn.action_item.set_value(
      tr("downloading update...") if action == "download" else tr("checking for updates..."))
    cloudlog.info(f"software: Start {'downloading' if action == 'download' else 'checking for updates'}")
    signal = "SIGHUP" if action == "download" else "SIGUSR1"
    subprocess.run(f"pkill -{signal} -f openpilot.system.updated.updated", shell=True)

  def _on_download_update(self):
    if not ui_state.is_offroad():
      return
    # Download only when an update is known to be available and the last
    # check did not fail; otherwise check again.
    failed_count = ui_state.params.get("UpdateFailedCount") or 0
    if ui_state.params.get_bool("UpdaterFetchAvailable") and failed_count == 0 and not self._updater_timed_out:
      self._start_updater("download")
    else:
      self._start_updater("check")

  def _on_uninstall(self):
    def handle_uninstall_confirmation(result: DialogResult):
      if result == DialogResult.CONFIRM:
        cloudlog.info("software: Confirmed uninstall")
        ui_state.params.put_bool("DoUninstall", True, block=True)

    dialog = ConfirmDialog(tr("Are you sure you want to uninstall?"), tr("Uninstall"), callback=handle_uninstall_confirmation)
    gui_app.push_widget(dialog)

  def _on_install_update(self):
    # Trigger reboot to install update
    self._install_btn.action_item.set_enabled(False)
    ui_state.params.put_bool("DoReboot", True, block=True)

  def _on_select_branch(self):
    # Get available branches and order
    current_git_branch = ui_state.params.get("GitBranch") or ""
    branches_str = ui_state.params.get("UpdaterAvailableBranches") or ""
    branches = [b for b in branches_str.split(",") if b]

    for b in [current_git_branch, "devel-staging", "devel", "nightly", "nightly-dev", "master"]:
      if b in branches:
        branches.remove(b)
        branches.insert(0, b)

    current_target = ui_state.params.get("UpdaterTargetBranch") or ""

    def handle_selection(result: DialogResult):
      # Confirmed selection
      if result == DialogResult.CONFIRM and self._branch_dialog is not None and self._branch_dialog.selection:
        selection = self._branch_dialog.selection
        ui_state.params.put("UpdaterTargetBranch", selection, block=True)
        cloudlog.info("software: Confirmed updater target branch")
        self._branch_btn.action_item.set_value(selection)
        # Picking a branch checks for updates on that branch right away,
        # so switching branches needs no uninstall/reinstall.
        self._start_updater("check")
      self._branch_dialog = None

    self._branch_dialog = MultiOptionDialog(tr("Pick a software branch"), branches, current_target, callback=handle_selection)
    gui_app.push_widget(self._branch_dialog)
