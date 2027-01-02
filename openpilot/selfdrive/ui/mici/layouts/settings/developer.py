from collections.abc import Callable
from openpilot.common.time_helpers import system_time_valid
from openpilot.selfdrive.navigation.phone_code import PARAM_ON, switch
from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigToggle, BigParamControl, BigCircleParamControl, GreyBigButton
from openpilot.selfdrive.ui.mici.widgets.connect_phone import ConnectPhoneDialog
from openpilot.selfdrive.ui.mici.widgets.dialog import BigDialog, BigInputDialog, BigConfirmationCircleButton
from openpilot.system.ui.lib.application import gui_app
from openpilot.selfdrive.ui.layouts.settings.common import restart_needed_callback
from openpilot.selfdrive.ui.mici.layouts.settings.abs_sniff import AbsEventLayoutMici, AbsSniffLayoutMici, DiscWipeLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.can_signals import CanSignalsLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.diagnostics import DiagnosticsToolboxLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.nap import CornerSteeringControl, StopAndGoControl
from openpilot.selfdrive.ui.mici.layouts.settings.speed_tests import SpeedTestsLayoutMici
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.ssh_key import SshKeyFetcher


class AlphaLongConfirmPage(NavScroller):
  def __init__(self, on_confirm: Callable[[], None]):
    super().__init__()

    accept = BigConfirmationCircleButton("enable speed\ncontrol",
                                         gui_app.texture("icons_mici/setup/driver_monitoring/dm_check.png", 64, 64),
                                         lambda: self.dismiss(on_confirm))

    self._scroller.add_widgets([
      GreyBigButton("enabling speed control", "scroll to continue",
                    gui_app.texture("icons_mici/setup/warning.png", 64, 64)),
      GreyBigButton("", "WARNING: speed control is alpha-quality and may disable Automatic Emergency Braking (AEB)"),
      GreyBigButton("", "On this car, openpilot defaults to the stock system's built-in ACC."),
      GreyBigButton("", "On: openpilot controls gas and brake. Off (default): stalk following only slows with regen, you brake to stop at red lights."),
      accept,
    ])


class DeveloperLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._ssh_fetcher = SshKeyFetcher(ui_state.params)

    def github_username_callback(username: str):
      if username:
        self._ssh_keys_btn.set_value("loading...")
        self._ssh_keys_btn.set_enabled(False)

        def on_response(error):
          self._ssh_keys_btn.set_enabled(True)
          if error is None:
            self._ssh_keys_btn.set_value(username)
          else:
            self._ssh_keys_btn.set_value(ui_state.params.get("GithubUsername") or "not set")
            gui_app.push_widget(BigDialog("", error))

        self._ssh_fetcher.fetch(username, on_response)
      else:
        self._ssh_fetcher.clear()
        self._ssh_keys_btn.set_value("not set")

    def ssh_keys_callback():
      github_username = ui_state.params.get("GithubUsername") or ""
      dlg = BigInputDialog("enter GitHub username...", github_username, minimum_length=0, confirm_callback=github_username_callback)
      if not system_time_valid():
        dlg = BigDialog("", "Please connect to Wi-Fi to fetch your key.")
        gui_app.push_widget(dlg)
        return
      gui_app.push_widget(dlg)

    txt_ssh = gui_app.texture("icons_mici/settings/developer/ssh.png", 56, 64)
    github_username = ui_state.params.get("GithubUsername") or ""
    self._ssh_keys_btn = BigButton("ssh keys", "not set" if not github_username else github_username, icon=txt_ssh,
                                   description="Grant SSH access to all public keys in your GitHub settings. Only enter your own username.")
    self._ssh_keys_btn.set_click_callback(ssh_keys_callback)

    # adb, ssh, ssh keys, debug mode, joystick debug mode, longitudinal maneuver mode, ip address
    # ******** Main Scroller ********
    self._adb_toggle = BigCircleParamControl(gui_app.texture("icons_mici/adb_short.png", 82, 82), "AdbEnabled", icon_offset=(0, 12),
                                             description="Use Android Debug Bridge (ADB) over USB or the network.", title="enable ADB")
    self._ssh_toggle = BigCircleParamControl(gui_app.texture("icons_mici/ssh_short.png", 82, 82), "SshEnabled", icon_offset=(0, 12),
                                             description="Access the device remotely using your SSH keys.", title="enable SSH")
    self._joystick_toggle = BigToggle("joystick debug\nmode", initial_state=ui_state.params.get_bool("JoystickDebugMode"),
                                      toggle_callback=self._on_joystick_debug_mode, description="Control the car with a joystick for debugging.")
    self._long_maneuver_toggle = BigToggle("longitudinal maneuver mode", initial_state=ui_state.params.get_bool("LongitudinalManeuverMode"),
                                           toggle_callback=self._on_long_maneuver_mode,
                                           description="Run longitudinal maneuvers for testing gas and brake control.")
    self._lat_maneuver_toggle = BigToggle("lateral maneuver mode", initial_state=ui_state.params.get_bool("LateralManeuverMode"),
                                          toggle_callback=self._on_lat_maneuver_mode,
                                          description="Run lateral maneuvers for testing steering control.")
    self._alpha_long_toggle = BigToggle("speed control (gas + brake)", initial_state=ui_state.params.get_bool("AlphaLongitudinalEnabled"),
                                        toggle_callback=self._on_alpha_long_enabled,
                                        description="openpilot controls gas and brake itself. Off by default; stalk following only slows with regen, " +
                                                    "you brake to stop at red lights. This may disable Automatic Emergency " +
                                                    "Braking (AEB).")
    self._navigation_toggle = BigParamControl("navigation (alpha)", "NavigationEnabled",
                                              description="Turn-by-turn directions to a place you send from your phone. Without comma prime, " +
                                                          "OpenStreetMap's public servers find the route and see where the car is and where it's going.")
    self._phone_page_toggle = BigToggle("send places\nfrom a phone", initial_state=ui_state.params.get_bool(PARAM_ON), toggle_callback=self._on_phone_page,
                                        description="Off by default. A phone on the same Wi-Fi or hotspot can set or end the destination and see the " +
                                                    "next turn, nothing else. Each phone is connected once, with a code. Off forgets every phone.")
    self._connect_phone_btn = BigButton("connect\na phone", "show code", description="Shows a code to scan or type. Each phone needs it once.")
    self._connect_phone_btn.set_click_callback(lambda: gui_app.push_widget(ConnectPhoneDialog()))
    self._connect_phone_btn.set_enabled(lambda: ui_state.navigation_enabled and ui_state.params.get_bool(PARAM_ON))
    self._dev_hud_toggle = BigParamControl("developer heads-up\ndisplay (HUD)", "NAPDeveloperHud",
                                           description="Off by default. Lead car, gap, steering/speed state and blocker in plain words. Hides under full-screen alerts.")
    self._can_signals_toggle = BigParamControl("car signals while\ndriving", "NAPCanSignals",
                                               description="Off by default. Up to six of the car's own signals in small text, for diagnosis. " +
                                                           "It takes the place of the developer display and the status line, only listens and sends nothing to the car. A signal that the comma can't hear says \"not heard\".")
    can_signals_btn = BigButton("choose the\ncar signals", "up to six",
                                description="Motor torque, battery current, cell capacity (CAC), cell voltages, isolation and more. " +
                                            "The battery's signals need two more wires on this car.")
    can_signals_btn.set_click_callback(lambda: gui_app.push_widget(CanSignalsLayoutMici()))
    self._corner_steering_toggle = CornerSteeringControl()
    self._stop_and_go_toggle = StopAndGoControl()
    self._debug_mode_toggle = BigParamControl("ui debug mode", "ShowDebugInfo",
                                              toggle_callback=lambda checked: (gui_app.set_show_touches(checked), gui_app.set_show_fps(checked)),
                                              description="Show touch locations and the UI frame rate.")

    abs_sniff_btn = BigButton("abs sniff test\n1-5 mph", "staged, listen-only",
                              description="Parked, then 1, 2, 3, 4, 5 mph brake tests, then a no-brake control run. "
                                          "Each stage unlocks only after you confirm the last one completed safely. Never sends CAN messages.")
    abs_sniff_btn.set_click_callback(lambda: gui_app.push_widget(AbsSniffLayoutMici()))

    disc_wipe_btn = BigButton("disc wipe log\nwet highway", "passive, listen-only",
                              description="Separate run, not locked behind the 1-5 mph stages: rain, wipers continuous, "
                                          "steady highway speed. Logs disc-wipe request, wipe-active flag and brake pressure. "
                                          "Never sends CAN messages; cannot start a wipe.")
    disc_wipe_btn.set_click_callback(lambda: gui_app.push_widget(DiscWipeLayoutMici()))

    hill_hold_btn = BigButton("hill hold\ntest", "slope, listen-only",
                              description="Private slope: release pedal uphill in Drive, downhill in Reverse, long wait "
                                          "through timeout. Gated stages, each unlocks only after you confirm the last "
                                          "completed safely. Never sends CAN messages.")
    hill_hold_btn.set_click_callback(lambda: gui_app.push_widget(AbsEventLayoutMici("hill_hold")))

    traction_btn = BigButton("traction test\nsloppy surface", "listen-only, max 15 mph",
                             description="Closed sloppy area: gentle throttle, then moderate, then split-surface if safe. "
                                         "Logs the stability unit braking a spinning wheel. Gated stages. "
                                         "Never sends CAN messages.")
    traction_btn.set_click_callback(lambda: gui_app.push_widget(AbsEventLayoutMici("traction")))

    bleed_sniff_btn = BigButton("bleed sniff\npassive only", "records, never runs pump",
                                description="Records while a service tool runs brake bleed routines per the Tesla service "
                                        "manual. This screen only listens; it does not run the pump. Never sends CAN messages.")
    bleed_sniff_btn.set_click_callback(lambda: gui_app.push_widget(AbsEventLayoutMici("diagnostic_bleed")))

    abs_stop_btn = BigButton("true abs stop\noptional", "10/15/20 mph, closed area",
                             description="Highest caution, optional: firm brake to stop on wet/loose closed area, "
                                         "10 then 15 then 20 mph, each locked until last confirmed safe. Listen-only; "
                                         "never sends CAN messages.")
    abs_stop_btn.set_click_callback(lambda: gui_app.push_widget(AbsEventLayoutMici("abs_stop")))

    speed_tests_panel = SpeedTestsLayoutMici()
    speed_tests_btn = BigButton("speed tests\nand tuning", "")
    speed_tests_btn.set_click_callback(lambda: gui_app.push_widget(speed_tests_panel))

    diagnostics_btn = BigButton("diagnostics &\ntoolbox", "read codes; clear behind a warning",
                                description="Read and clear the battery (BMS_u029) and steering fault codes, and read the " +
                                            "car's config. Parked only; reading just listens. Nothing here writes config or nav.")
    diagnostics_btn.set_click_callback(lambda: gui_app.push_widget(DiagnosticsToolboxLayoutMici()))

    self._scroller.add_widgets([
      abs_sniff_btn,
      diagnostics_btn,
      disc_wipe_btn,
      hill_hold_btn,
      traction_btn,
      bleed_sniff_btn,
      abs_stop_btn,
      speed_tests_btn,
      self._adb_toggle,
      self._ssh_toggle,
      self._ssh_keys_btn,
      self._joystick_toggle,
      self._long_maneuver_toggle,
      self._lat_maneuver_toggle,
      self._alpha_long_toggle,
      self._debug_mode_toggle,
      self._dev_hud_toggle,
      self._can_signals_toggle,
      can_signals_btn,
      self._corner_steering_toggle,
      self._stop_and_go_toggle,
      self._navigation_toggle,
      self._phone_page_toggle,
      self._connect_phone_btn,
    ])

    # Toggle lists
    self._refresh_toggles = (
      ("AdbEnabled", self._adb_toggle),
      ("SshEnabled", self._ssh_toggle),
      ("JoystickDebugMode", self._joystick_toggle),
      ("LongitudinalManeuverMode", self._long_maneuver_toggle),
      ("LateralManeuverMode", self._lat_maneuver_toggle),
      ("AlphaLongitudinalEnabled", self._alpha_long_toggle),
      ("ShowDebugInfo", self._debug_mode_toggle),
      ("NAPDeveloperHud", self._dev_hud_toggle),
      ("NAPCanSignals", self._can_signals_toggle),
      ("NAPCornerSteering", self._corner_steering_toggle),
      ("NAPStopAndGo", self._stop_and_go_toggle),
      ("NavigationEnabled", self._navigation_toggle),
      (PARAM_ON, self._phone_page_toggle),
    )
    onroad_blocked_toggles = (self._adb_toggle, self._joystick_toggle)
    release_blocked_toggles = (self._joystick_toggle, self._long_maneuver_toggle, self._lat_maneuver_toggle, self._alpha_long_toggle, self._navigation_toggle,
                               self._phone_page_toggle, self._connect_phone_btn)
    engaged_blocked_toggles = (self._long_maneuver_toggle, self._lat_maneuver_toggle, self._alpha_long_toggle)

    # Hide non-release toggles on release builds
    for item in release_blocked_toggles:
      item.set_visible(not ui_state.is_release)

    # Disable toggles that require offroad
    for item in onroad_blocked_toggles:
      item.set_enabled(lambda: ui_state.is_offroad())

    # Disable toggles that require not engaged
    for item in engaged_blocked_toggles:
      item.set_enabled(lambda: not ui_state.engaged)

    # Set initial state
    if ui_state.params.get_bool("ShowDebugInfo"):
      gui_app.set_show_touches(True)
      gui_app.set_show_fps(True)

    ui_state.add_offroad_transition_callback(self._update_toggles)

  def _on_phone_page(self, state: bool):
    switch(ui_state.params, state)
    if state and ui_state.params.get_bool("NavigationEnabled"):
      gui_app.push_widget(ConnectPhoneDialog())

  def _update_state(self):
    super()._update_state()
    self.tick()

  def tick(self):
    """Every frame in which its buttons show, here or in the new menus."""
    self._ssh_fetcher.update()

  def show_event(self):
    super().show_event()
    self._update_toggles()

  def _update_toggles(self):
    ui_state.update_params()

    # CP gating
    if ui_state.CP is not None:
      alpha_avail = ui_state.CP.alphaLongitudinalAvailable
      if not alpha_avail or ui_state.is_release:
        self._alpha_long_toggle.set_visible(False)
        ui_state.params.remove("AlphaLongitudinalEnabled")
      else:
        self._alpha_long_toggle.set_visible(True)

      long_man_enabled = ui_state.has_longitudinal_control and ui_state.is_offroad()
      self._long_maneuver_toggle.set_enabled(long_man_enabled)
      self._lat_maneuver_toggle.set_enabled(ui_state.is_offroad())
    else:
      self._long_maneuver_toggle.set_enabled(False)
      self._lat_maneuver_toggle.set_enabled(False)
      self._alpha_long_toggle.set_visible(False)

    # Refresh toggles from params to mirror external changes
    for key, item in self._refresh_toggles:
      item.set_checked(ui_state.params.get_bool(key))

  def _on_joystick_debug_mode(self, state: bool):
    ui_state.params.put_bool("JoystickDebugMode", state, block=True)
    ui_state.params.put_bool("LongitudinalManeuverMode", False, block=True)
    self._long_maneuver_toggle.set_checked(False)
    ui_state.params.put_bool("LateralManeuverMode", False, block=True)
    self._lat_maneuver_toggle.set_checked(False)

  def _on_long_maneuver_mode(self, state: bool):
    ui_state.params.put_bool("LongitudinalManeuverMode", state, block=True)
    ui_state.params.put_bool("JoystickDebugMode", False, block=True)
    self._joystick_toggle.set_checked(False)
    ui_state.params.put_bool("LateralManeuverMode", False, block=True)
    self._lat_maneuver_toggle.set_checked(False)
    restart_needed_callback()

  def _on_lat_maneuver_mode(self, state: bool):
    ui_state.params.put_bool("LateralManeuverMode", state, block=True)
    ui_state.params.put_bool("JoystickDebugMode", False, block=True)
    self._joystick_toggle.set_checked(False)
    ui_state.params.put_bool("LongitudinalManeuverMode", False, block=True)
    self._long_maneuver_toggle.set_checked(False)
    restart_needed_callback()

  def _on_alpha_long_enabled(self, state: bool):
    def do_toggle(_state: bool):
      ui_state.params.put_bool("AlphaLongitudinalEnabled", _state, block=True)
      restart_needed_callback()
      self._update_toggles()

    if state:
      # Don't show enabled state until confirm
      self._alpha_long_toggle.set_checked(False)
      gui_app.push_widget(AlphaLongConfirmPage(lambda: do_toggle(True)))
    else:
      do_toggle(False)
