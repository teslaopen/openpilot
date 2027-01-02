from openpilot.common.params import Params
from openpilot.selfdrive.navigation.phone_code import PARAM_ON, switch
from openpilot.selfdrive.ui.layouts.settings.abs_sniff import AbsEventPage, AbsSniffPage, DiscWipePage
from openpilot.selfdrive.ui.layouts.settings.can_signals import CanSignalsPage
from openpilot.selfdrive.ui.layouts.settings.nap_content import CORNER_STEERING_DESCRIPTION, CORNER_STEERING_WARNING, CORNER_STEERING_WARNING_WHY
from openpilot.selfdrive.ui.layouts.settings.nap_content import STOP_AND_GO_DESCRIPTION, STOP_AND_GO_WARNING, STOP_AND_GO_WARNING_WHY
from openpilot.selfdrive.ui.layouts.settings.speed_tests import SpeedTestsPage
from openpilot.selfdrive.ui.widgets.connect_phone import ConnectPhonePage
from openpilot.selfdrive.ui.widgets.ssh_key import ssh_key_item
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.list_view import toggle_item, button_item
from openpilot.system.ui.widgets.scroller_tici import Scroller
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.multilang import tr, tr_noop
from openpilot.system.ui.widgets import DialogResult

# Description constants
DESCRIPTIONS = {
  'enable_adb': tr_noop(
    "ADB (Android Debug Bridge) allows connecting to your device over USB or over the network. " +
    "See https://docs.comma.ai/how-to/connect-to-comma for more info."
  ),
  'ssh_key': tr_noop(
    "Warning: This grants SSH access to all public keys in your GitHub settings. Never enter a GitHub username " +
    "other than your own. A comma employee will NEVER ask you to add their GitHub username."
  ),
  'alpha_longitudinal': tr_noop(
    "<b>WARNING: openpilot speed control is alpha-quality on this car and turns off Tesla Automatic Emergency Braking (AEB).</b><br><br>" +
    "Off (default): cruise / stalk following controls speed. Following slows for red lights and stop signs with regen only, so you brake to stop. " +
    "On: openpilot controls gas and brake itself (pedal box / iBooster), so it can slow for curves and stop at red lights and stop signs. " +
    "Changing this setting will restart openpilot if the car is powered on."
  ),
  'navigation': tr_noop(
    "Turn-by-turn directions to a place you send from your phone. Without comma prime, " +
    "OpenStreetMap's public servers find the route and see where the car is and where it's going."
  ),
  'phone_page': tr_noop(
    "Off by default. A phone on the same Wi-Fi or hotspot can set or end the destination and see the next turn, nothing else. " +
    "Each phone is connected once, with a code shown here. Off forgets every phone."
  ),
}


def _update_history_html() -> str:
  """Short update history from RELEASES.md: latest few versions, bullets only."""
  import html
  import os
  from openpilot.common.basedir import BASEDIR
  for path in (os.path.join(BASEDIR, "RELEASES.md"), os.path.join(BASEDIR, "..", "RELEASES.md")):
    try:
      text = open(path, encoding="utf-8", errors="replace").read()
      break
    except OSError:
      text = ""
  if not text:
    return "<p>No update history available.</p>"
  out, versions, bullets = [], 0, 0
  for line in text.splitlines():
    line = line.strip()
    if line.startswith("Version "):
      versions += 1
      if versions > 4:
        break
      bullets = 0
      out.append(f"<h2>{html.escape(line)}</h2>")
    elif line.startswith("* ") and versions and bullets < 8:
      bullets += 1
      out.append(f"<p>- {html.escape(line[2:])}</p>")
  return "".join(out) or "<p>No update history available.</p>"


class DeveloperLayout(Widget):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._is_release = self._params.get_bool("IsReleaseBranch")

    # Build items and keep references for callbacks/state updates
    self._adb_toggle = toggle_item(
      lambda: tr("Enable ADB"),
      description=lambda: tr(DESCRIPTIONS["enable_adb"]),
      initial_state=self._params.get_bool("AdbEnabled"),
      callback=self._on_enable_adb,
      enabled=ui_state.is_offroad,
    )

    # SSH enable toggle + SSH key management
    self._ssh_toggle = toggle_item(
      lambda: tr("Enable SSH"),
      description="",
      initial_state=self._params.get_bool("SshEnabled"),
      callback=self._on_enable_ssh,
    )
    self._ssh_keys = ssh_key_item(lambda: tr("SSH Keys"), description=lambda: tr(DESCRIPTIONS["ssh_key"]))

    self._joystick_toggle = toggle_item(
      lambda: tr("Joystick Debug Mode"),
      description="",
      initial_state=self._params.get_bool("JoystickDebugMode"),
      callback=self._on_joystick_debug_mode,
      enabled=ui_state.is_offroad,
    )

    self._long_maneuver_toggle = toggle_item(
      lambda: tr("Longitudinal Maneuver Mode"),
      description=lambda: tr("Test-track mode for tuning acceleration/braking response. Replaces normal speed control with scripted maneuvers. Leave off for normal driving."),
      initial_state=self._params.get_bool("LongitudinalManeuverMode"),
      callback=self._on_long_maneuver_mode,
    )

    self._lat_maneuver_toggle = toggle_item(
      lambda: tr("Lateral Maneuver Mode"),
      description="",
      initial_state=self._params.get_bool("LateralManeuverMode"),
      callback=self._on_lat_maneuver_mode,
    )

    self._alpha_long_toggle = toggle_item(
      lambda: tr("openpilot Speed Control (gas + brake)"),
      description=lambda: tr(DESCRIPTIONS["alpha_longitudinal"]),
      initial_state=self._params.get_bool("AlphaLongitudinalEnabled"),
      callback=self._on_alpha_long_enabled,
      enabled=lambda: not ui_state.engaged,
    )

    self._ui_debug_toggle = toggle_item(
      lambda: tr("UI Debug Mode"),
      description="",
      initial_state=self._params.get_bool("ShowDebugInfo"),
      callback=self._on_enable_ui_debug,
    )
    self._dev_hud_toggle = toggle_item(
      lambda: tr("Developer heads-up display (HUD)"),
      description=lambda: tr("Off by default. Shows steering/speed state, lead car distance and speed, set and actual following gap, and why speed control is blocked, in plain words. Hides under full-screen alerts."),
      initial_state=self._params.get_bool("NAPDeveloperHud"),
      callback=lambda state: self._params.put_bool("NAPDeveloperHud", state, block=True),
    )
    self._can_signals_toggle = toggle_item(
      lambda: tr("Car signals on the driving screen"),
      description=lambda: tr("Off by default. Up to six of the car's own signals in small text, for diagnosis. It only listens and sends nothing to the car. " +
                             "A signal that the comma can't hear says \"not heard\"."),
      initial_state=self._params.get_bool("NAPCanSignals"),
      callback=lambda state: self._params.put_bool("NAPCanSignals", state, block=True),
    )
    self._can_signals_btn = button_item(
      lambda: tr("Choose the car signals"),
      lambda: tr("CHOOSE"),
      description=lambda: tr("Motor torque, battery current, cell capacity (CAC), cell voltages, isolation and more, each with what the car says right now. " +
                             "The battery's signals need two more wires on this car (docs-nap/can-signals.md)."),
      callback=lambda: gui_app.push_widget(CanSignalsPage()),
    )
    self._corner_steering_toggle = toggle_item(
      lambda: tr("Corner steering (experimental)"),
      description=lambda: tr(CORNER_STEERING_DESCRIPTION),
      initial_state=self._params.get_bool("NAPCornerSteering"),
      callback=self._on_corner_steering,
    )
    self._stop_and_go_toggle = toggle_item(
      lambda: tr("Stop and go (experimental)"),
      description=lambda: tr(STOP_AND_GO_DESCRIPTION),
      initial_state=self._params.get_bool("NAPStopAndGo"),
      callback=self._on_stop_and_go,
    )
    self._navigation_toggle = toggle_item(
      lambda: tr("Navigation (alpha)"),
      description=lambda: tr(DESCRIPTIONS["navigation"]),
      initial_state=self._params.get_bool("NavigationEnabled"),
      callback=lambda state: self._params.put_bool("NavigationEnabled", state, block=True),
    )
    self._phone_page_toggle = toggle_item(
      lambda: tr("Send places from a phone"),
      description=lambda: tr(DESCRIPTIONS["phone_page"]),
      initial_state=self._params.get_bool(PARAM_ON),
      callback=self._on_phone_page,
    )
    self._connect_phone_btn = button_item(
      lambda: tr("Connect a phone"),
      lambda: tr("SHOW CODE"),
      description=lambda: tr("Shows a code to scan or type. Each phone needs it once."),
      callback=lambda: gui_app.push_widget(ConnectPhonePage()),
      enabled=lambda: ui_state.navigation_enabled and self._params.get_bool(PARAM_ON),
    )
    self._on_enable_ui_debug(self._params.get_bool("ShowDebugInfo"))

    self._history_btn = button_item(
      lambda: tr("Update history"),
      lambda: tr("VIEW"),
      description=lambda: tr("Short list of recent updates on this branch."),
      callback=self._on_update_history,
    )

    self._speed_tests_btn = button_item(
      lambda: tr("Speed tests and tuning"),
      lambda: tr("OPEN"),
      description=lambda: tr("Exact speed, short test drives that measure how cruise answers, and the values that make speed changes smooth."),
      callback=lambda: gui_app.push_widget(SpeedTestsPage()),
    )

    self._abs_sniff_btn = button_item(
      lambda: tr("ABS brake-signal sniff test (1-5 mph)"),
      lambda: tr("OPEN"),
      description=lambda: tr("Staged listen-only recording: parked, then 1, 2, 3, 4, 5 mph brake tests, then a no-brake control run. "
                             "Each stage unlocks only after you confirm the last one completed safely. Never sends CAN messages."),
      callback=lambda: gui_app.push_widget(AbsSniffPage()),
    )

    self._disc_wipe_btn = button_item(
      lambda: tr("Disc wipe passive log (wet highway)"),
      lambda: tr("OPEN"),
      description=lambda: tr("Separate listen-only run, not locked behind the 1-5 mph stages: rain, wipers continuous, "
                             "steady highway speed. Logs whether the car requests a brake disc wipe and what pressure does. "
                             "Never sends CAN messages; cannot start a wipe."),
      callback=lambda: gui_app.push_widget(DiscWipePage()),
    )

    self._hill_hold_btn = button_item(
      lambda: tr("Hill hold event test"),
      lambda: tr("OPEN"),
      description=lambda: tr("Gated listen-only recording on a private slope: release the pedal uphill in Drive, "
                             "downhill in Reverse, then a long wait through the timeout. Logs hold timing and brake "
                             "pressure. Each stage unlocks only after you confirm the last completed safely. Never sends CAN messages."),
      callback=lambda: gui_app.push_widget(AbsEventPage("hill_hold")),
    )

    self._traction_btn = button_item(
      lambda: tr("Traction control event test (sloppy surface)"),
      lambda: tr("OPEN"),
      description=lambda: tr("Gated listen-only recording on a closed sloppy surface: gentle throttle, then moderate, "
                             "then split-surface if safe, 15 mph ceiling. The stability unit braking a spinning wheel is "
                             "unit-built pressure with no brake pedal. Never sends CAN messages."),
      callback=lambda: gui_app.push_widget(AbsEventPage("traction")),
    )

    self._bleed_sniff_btn = button_item(
      lambda: tr("Diagnostic bleed sniff (passive only)"),
      lambda: tr("OPEN"),
      description=lambda: tr("Listen-only recording while a service tool runs the brake bleed routines per the Tesla "
                             "service manual. This screen only records; it does not run the pump and cannot bleed brakes. "
                             "Never sends CAN messages."),
      callback=lambda: gui_app.push_widget(AbsEventPage("diagnostic_bleed")),
    )

    self._abs_stop_btn = button_item(
      lambda: tr("True ABS stop test (optional)"),
      lambda: tr("OPEN"),
      description=lambda: tr("Highest caution, optional: firm braking to a stop on wet/loose closed area at 10, then 15, "
                             "then 20 mph, each locked until the last was confirmed safe. The only test intended to trigger "
                             "real anti-lock modulation. Listen-only; never sends CAN messages."),
      callback=lambda: gui_app.push_widget(AbsEventPage("abs_stop")),
    )

    self._scroller = Scroller([
      self._abs_sniff_btn,
      self._disc_wipe_btn,
      self._hill_hold_btn,
      self._traction_btn,
      self._bleed_sniff_btn,
      self._abs_stop_btn,
      self._speed_tests_btn,
      self._adb_toggle,
      self._ssh_toggle,
      self._ssh_keys,
      self._joystick_toggle,
      self._long_maneuver_toggle,
      self._lat_maneuver_toggle,
      self._alpha_long_toggle,
      self._navigation_toggle,
      self._phone_page_toggle,
      self._connect_phone_btn,
      self._ui_debug_toggle,
      self._dev_hud_toggle,
      self._can_signals_toggle,
      self._can_signals_btn,
      self._corner_steering_toggle,
      self._stop_and_go_toggle,
      self._history_btn,
    ], line_separator=True, spacing=0)

    # Toggles should be not available to change in onroad state
    ui_state.add_offroad_transition_callback(self._update_toggles)

  def _render(self, rect):
    self._scroller.render(rect)

  def show_event(self):
    super().show_event()
    self._scroller.show_event()
    self._update_toggles()

  def _update_toggles(self):
    ui_state.update_params()

    # Hide non-release toggles on release builds
    # TODO: we can do an onroad cycle, but alpha long toggle requires a deinit function to re-enable radar and not fault
    for item in (self._joystick_toggle, self._long_maneuver_toggle, self._lat_maneuver_toggle, self._alpha_long_toggle, self._navigation_toggle,
                 self._phone_page_toggle, self._connect_phone_btn):
      item.set_visible(not self._is_release)

    # CP gating
    if ui_state.CP is not None:
      alpha_avail = ui_state.CP.alphaLongitudinalAvailable
      if not alpha_avail or self._is_release:
        self._alpha_long_toggle.set_visible(False)
        self._params.remove("AlphaLongitudinalEnabled")
      else:
        self._alpha_long_toggle.set_visible(True)

      long_man_enabled = ui_state.has_longitudinal_control and ui_state.is_offroad()
      self._long_maneuver_toggle.action_item.set_enabled(long_man_enabled)
      self._lat_maneuver_toggle.action_item.set_enabled(ui_state.is_offroad())
    else:
      self._long_maneuver_toggle.action_item.set_enabled(False)
      self._lat_maneuver_toggle.action_item.set_enabled(False)
      self._alpha_long_toggle.set_visible(False)

    # TODO: make a param control list item so we don't need to manage internal state as much here
    # refresh toggles from params to mirror external changes
    for key, item in (
      ("AdbEnabled", self._adb_toggle),
      ("SshEnabled", self._ssh_toggle),
      ("JoystickDebugMode", self._joystick_toggle),
      ("LongitudinalManeuverMode", self._long_maneuver_toggle),
      ("LateralManeuverMode", self._lat_maneuver_toggle),
      ("AlphaLongitudinalEnabled", self._alpha_long_toggle),
      ("NavigationEnabled", self._navigation_toggle),
      (PARAM_ON, self._phone_page_toggle),
      ("ShowDebugInfo", self._ui_debug_toggle),
      ("NAPDeveloperHud", self._dev_hud_toggle),
      ("NAPCanSignals", self._can_signals_toggle),
      ("NAPCornerSteering", self._corner_steering_toggle),
      ("NAPStopAndGo", self._stop_and_go_toggle),
    ):
      item.action_item.set_state(self._params.get_bool(key))

  def _on_corner_steering(self, state: bool):
    """Off is one tap. On only after the warning is accepted."""
    if not state:
      self._params.put_bool("NAPCornerSteering", False, block=True)
      return
    self._corner_steering_toggle.action_item.set_state(False)

    def answered(result: DialogResult):
      if result == DialogResult.CONFIRM:
        self._params.put_bool("NAPCornerSteering", True, block=True)
      self._corner_steering_toggle.action_item.set_state(self._params.get_bool("NAPCornerSteering"))

    gui_app.push_widget(WarningDialog(CORNER_STEERING_WARNING, CORNER_STEERING_WARNING_WHY, "Keep it off", answered))

  def _on_stop_and_go(self, state: bool):
    """Off is one tap. On only after the warning is accepted."""
    if not state:
      self._params.put_bool("NAPStopAndGo", False, block=True)
      return
    self._stop_and_go_toggle.action_item.set_state(False)

    def answered(result: DialogResult):
      if result == DialogResult.CONFIRM:
        self._params.put_bool("NAPStopAndGo", True, block=True)
      self._stop_and_go_toggle.action_item.set_state(self._params.get_bool("NAPStopAndGo"))

    gui_app.push_widget(WarningDialog(STOP_AND_GO_WARNING, STOP_AND_GO_WARNING_WHY, "Keep it off", answered))

  def _on_phone_page(self, state: bool):
    switch(self._params, state)
    if state and self._params.get_bool("NavigationEnabled"):
      gui_app.push_widget(ConnectPhonePage())

  def _on_update_history(self):
    content = "<h1>" + tr("Update history") + "</h1>" + _update_history_html()
    dlg = ConfirmDialog(content, tr("Close"), rich=True)
    gui_app.push_widget(dlg)

  def _on_enable_ui_debug(self, state: bool):
    self._params.put_bool("ShowDebugInfo", state, block=True)
    gui_app.set_show_touches(state)
    gui_app.set_show_fps(state)

  def _on_enable_adb(self, state: bool):
    self._params.put_bool("AdbEnabled", state, block=True)

  def _on_enable_ssh(self, state: bool):
    self._params.put_bool("SshEnabled", state, block=True)

  def _on_joystick_debug_mode(self, state: bool):
    self._params.put_bool("JoystickDebugMode", state, block=True)
    self._params.put_bool("LongitudinalManeuverMode", False, block=True)
    self._long_maneuver_toggle.action_item.set_state(False)
    self._params.put_bool("LateralManeuverMode", False, block=True)
    self._lat_maneuver_toggle.action_item.set_state(False)

  def _on_long_maneuver_mode(self, state: bool):
    self._params.put_bool("LongitudinalManeuverMode", state, block=True)
    self._params.put_bool("JoystickDebugMode", False, block=True)
    self._joystick_toggle.action_item.set_state(False)
    self._params.put_bool("LateralManeuverMode", False, block=True)
    self._lat_maneuver_toggle.action_item.set_state(False)

  def _on_lat_maneuver_mode(self, state: bool):
    self._params.put_bool("LateralManeuverMode", state, block=True)
    self._params.put_bool("JoystickDebugMode", False, block=True)
    self._joystick_toggle.action_item.set_state(False)
    self._params.put_bool("LongitudinalManeuverMode", False, block=True)
    self._long_maneuver_toggle.action_item.set_state(False)

  def _on_alpha_long_enabled(self, state: bool):
    if state:
      def confirm_callback(result: DialogResult):
        if result == DialogResult.CONFIRM:
          self._params.put_bool("AlphaLongitudinalEnabled", True, block=True)
          self._params.put_bool("OnroadCycleRequested", True, block=True)
          self._update_toggles()
        else:
          self._alpha_long_toggle.action_item.set_state(False)

      # show confirmation dialog
      content = (f"<h1>{self._alpha_long_toggle.title}</h1><br>" +
                 f"<p>{self._alpha_long_toggle.description}</p>")

      dlg = ConfirmDialog(content, tr("Enable"), rich=True, callback=confirm_callback)
      gui_app.push_widget(dlg)

    else:
      self._params.put_bool("AlphaLongitudinalEnabled", False, block=True)
      self._params.put_bool("OnroadCycleRequested", True, block=True)
      self._update_toggles()
