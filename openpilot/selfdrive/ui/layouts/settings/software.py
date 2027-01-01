import datetime
import html
from collections.abc import Callable
from openpilot.common.swaglog import cloudlog
from openpilot.common.time_helpers import system_time_valid
from openpilot.selfdrive.ui.lib.updater import CHECK, Updater, UpdaterStatus
from openpilot.selfdrive.ui.lib.warning_gate import StandingGate
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.multilang import tr, trn
from openpilot.system.ui.widgets import Widget, DialogResult
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
from openpilot.system.ui.widgets.list_view import button_item, text_item, ListItem
from openpilot.system.ui.widgets.option_dialog import MultiOptionDialog
from openpilot.system.ui.widgets.scroller_tici import Scroller

# What stands beside the button, also why it can't be pressed
STATUS_TEXT = {
  UpdaterStatus.DRIVING: lambda: tr("not while driving"),
  UpdaterStatus.CAR_ON: lambda: tr("the car counts as on"),
  UpdaterStatus.SWITCHED_OFF: lambda: tr("updates are switched off"),
  UpdaterStatus.CHECKING: lambda: tr("checking for updates..."),
  UpdaterStatus.DOWNLOADING: lambda: tr("downloading update..."),
  UpdaterStatus.FINISHING: lambda: tr("finishing update..."),
  UpdaterStatus.NO_ANSWER: lambda: tr("no answer, try again"),
  UpdaterStatus.OFFLINE: lambda: tr("no internet connection"),
  UpdaterStatus.FAILED: lambda: tr("failed to check for update"),
  UpdaterStatus.AVAILABLE: lambda: tr("update available"),
  UpdaterStatus.READY: lambda: tr("ready to install"),
  UpdaterStatus.NOT_CHECKED: lambda: tr("not checked yet"),
}

DOWNLOADS = (UpdaterStatus.AVAILABLE, UpdaterStatus.DOWNLOADING, UpdaterStatus.FINISHING)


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

    self._onroad_label = ListItem(lambda: tr("By itself the comma only updates while the car is off."), action_item=None)
    self._version_item = text_item(lambda: tr("Current Version"), ui_state.params.get("UpdaterCurrentDescription") or "")
    # Always shown. The text beside it says what the updater does, or why the button can't be pressed.
    self._updater = Updater(ui_state)
    self._download_btn = button_item(lambda: tr("Check for updates"), lambda: tr("CHECK"),
                                     description=self._about_updates, callback=lambda: self._updater.press(self._warn_while_on))

    # Install button is initially hidden
    self._install_btn = button_item(lambda: tr("Install Update"), lambda: tr("INSTALL"), callback=self._on_install_update)
    self._install_btn.set_visible(False)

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

  def _about_updates(self) -> str:
    text = tr("See whether a newer version is ready. A minute after the car goes off the comma also looks by itself, and downloads what is new on Wi-Fi. "
              "The button waits until that is done. While the car stands but counts as on, the button asks first.")
    if wrong := self._updater.went_wrong():
      text += "<br><br>" + tr("What went wrong last: {}").format(html.escape(wrong))
    return text

  def _warn_while_on(self, go_on: Callable[[], None]):
    why = tr("The comma thinks that the car is on. That comes from {}. Checking and downloading can slow it down, "
             "so it stops when the car moves.").format(self._updater.why_on())
    self._warn(tr("Only go on if the car is parked"), why, go_on)

  @staticmethod
  def _warn(warning: str, why: str, go_on: Callable[[], None]):
    def answered(result: DialogResult):
      if result == DialogResult.CONFIRM:
        go_on()
    gui_app.push_widget(WarningDialog(warning, why, tr("Cancel"), answered, tr("I'm parked, go on"), gate=StandingGate()))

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

    status = self._updater.update()
    if status == UpdaterStatus.UP_TO_DATE:
      text = tr("up to date, last checked {}").format(time_ago(ui_state.params.get("LastUpdateTime")))
    else:
      text = STATUS_TEXT[status]()
    self._download_btn.action_item.set_value(text)
    self._download_btn.action_item.set_text(tr("DOWNLOAD") if status in DOWNLOADS else tr("CHECK"))
    self._download_btn.action_item.set_enabled(status.can_press)

    # Update target branch button value (full branch name; the list row
    # shrinks the text to fit instead of cutting it off)
    current_branch = ui_state.params.get("UpdaterTargetBranch") or ""
    self._branch_btn.action_item.set_value(current_branch)
    self._branch_btn.action_item.set_enabled(self._updater.allowed)

    # Update install button
    update_available = ui_state.params.get_bool("UpdateAvailable")
    self._install_btn.set_visible(self._updater.allowed and update_available)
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

  def _on_uninstall(self):
    def handle_uninstall_confirmation(result: DialogResult):
      if result == DialogResult.CONFIRM:
        cloudlog.info("software: Confirmed uninstall")
        ui_state.params.put_bool("DoUninstall", True, block=True)

    dialog = ConfirmDialog(tr("Are you sure you want to uninstall?"), tr("Uninstall"), callback=handle_uninstall_confirmation)
    gui_app.push_widget(dialog)

  def _on_install_update(self):
    # Trigger reboot to install update
    if ui_state.is_offroad():
      self._install_btn.action_item.set_enabled(False)
      self._updater.install()
    else:
      why = tr("Until it is back, in a few minutes, it doesn't steer or slow the car down. Only go on if the car is parked.")
      self._warn(tr("Installing restarts the comma"), why, self._updater.install)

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
        self._updater.ask(CHECK)
      self._branch_dialog = None

    self._branch_dialog = MultiOptionDialog(tr("Pick a software branch"), branches, current_target, callback=handle_selection)
    gui_app.push_widget(self._branch_dialog)
