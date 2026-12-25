from openpilot.cereal import log

from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigParamControl, BigMultiParamToggle
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, SettingDescriptionDialog
from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
from openpilot.selfdrive.monitoring.toggle import (
  PARAM_DRIVER_MONITORING_ENABLED, WARNING_LINES, WARNING_MOVING, WARNING_MOVING_WHY, WARNING_TITLE,
  acknowledge_and_turn_off, driver_monitoring_enabled,
  driver_monitoring_off_acknowledged, reset_acknowledgement,
  set_driver_monitoring,
)
from openpilot.system.ui.lib.application import gui_app
from openpilot.selfdrive.ui.layouts.settings.common import restart_needed_callback
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.mici.layouts.settings.initial_cruise_speed import InitialCruiseSpeedButton

PERSONALITY_TO_INT = log.LongitudinalPersonality.schema.enumerants


class DriverMonitoringControl(BigParamControl):
  """Driver monitoring switch. On is normal. First time off takes two
  deliberate steps: read the warning cards, then slide to confirm;
  that acknowledgement is stored. After that, one tap here or on the
  face icon on the driving screen toggles it. Turning it back on is
  always one tap, no warning."""

  def __init__(self):
    super().__init__("driver monitoring\n(testing off switch)", PARAM_DRIVER_MONITORING_ENABLED,
                     description="On is normal. Off is testing only.\n" +
                                 "First time off asks for the\nsafety warning.\n" +
                                 "After that, tap the face icon on the\ndriving screen to toggle in one tap.\n" +
                                 "Turning on is always one tap.")
    self._warning_seen = False
    self.set_checked(driver_monitoring_enabled(self.params))

  def _handle_mouse_release(self, mouse_pos):
    if not self._checked:
      # Turning back on: easy, no warning ever.
      self._warning_seen = False
      self.set_checked(True)
      set_driver_monitoring(self.params, True, source="settings")
      return
    if driver_monitoring_off_acknowledged(self.params):
      # Warning already accepted once: one tap, same as the icon.
      self._warning_seen = False
      self.set_checked(False)
      set_driver_monitoring(self.params, False, source="settings")
      return
    # First time off: do not flip the switch or write the setting yet.
    if not ui_state.is_offroad():
      gui_app.push_widget(RedWarning(self._accept, WARNING_MOVING, WARNING_MOVING_WHY))
      return
    if not self._warning_seen:
      self._warning_seen = True
      gui_app.push_widget(SettingDescriptionDialog(WARNING_TITLE, "\n".join(WARNING_LINES)))
      return

    icon = gui_app.texture("icons_mici/buttons/button_circle_red.png", 180, 180)
    gui_app.push_widget(BigConfirmationDialog("slide to turn\ndriver monitor off", icon, self._accept, red=True))

  def _accept(self):
    self._warning_seen = False
    self.set_checked(False)
    acknowledge_and_turn_off(self.params, source="settings")

  def refresh(self):
    # Do not clear _warning_seen here: returning from the warning cards
    # refreshes the panel, and the next tap must reach slide-to-confirm.
    self.set_checked(driver_monitoring_enabled(self.params))


class DrivingLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()

    self._personality_toggle = BigMultiParamToggle("driving personality", "LongitudinalPersonality", ["aggressive", "standard", "relaxed"],
                                                   description="Standard is recommended.\n" +
                                                               "Aggressive follows closer, with firmer gas and braking.\n" +
                                                               "Relaxed follows at the same distance as Standard, with gentler acceleration.\n" +
                                                               "Use the steering wheel distance button on supported cars.")
    self._initial_cruise_speed = InitialCruiseSpeedButton()
    self._initial_cruise_speed.set_visible(lambda: ui_state.CP is not None and ui_state.has_longitudinal_control and not ui_state.CP.pcmCruise)
    ldw_toggle = BigParamControl("lane departure warnings", "IsLdwEnabled",
                                 description="Warn when you drift across a detected lane line.\n" +
                                             "Only above 31 mph (50 km/h), with no turn signal.")
    dm_toggle = DriverMonitoringControl()
    self._dm_reset_btn = BigButton("ask again before\nturning monitor off", "",
                                   description="Forget the safety-warning acknowledgement.\n" +
                                               "Next time off, here or by tapping the\nface icon, the warning must be\n" +
                                               "accepted here first, while parked.\nTurning on stays one tap.")
    self._dm_reset_btn.set_click_callback(self._on_reset_dm_acknowledgement)
    self._dm_reset_btn.set_value(
      "tap to ask again" if driver_monitoring_off_acknowledged(ui_state.params) else "will ask next time")
    always_on_dm_toggle = BigParamControl("always-on driver monitor", "AlwaysOnDM", description="Monitor the driver even when openpilot is not engaged.")
    enable_openpilot = BigParamControl("enable openpilot", "OpenpilotEnabledToggle", toggle_callback=restart_needed_callback,
                                       description="Enable to use openpilot driver assistance.\n" +
                                                   "Disable to use your car's stock driver assistance.")

    self._scroller.add_widgets([
      self._personality_toggle,
      self._initial_cruise_speed,
      dm_toggle,
      self._dm_reset_btn,
      always_on_dm_toggle,
      ldw_toggle,
      enable_openpilot,
    ])

    # Toggle lists
    self._refresh_toggles = (
      (PARAM_DRIVER_MONITORING_ENABLED, dm_toggle),
      ("IsLdwEnabled", ldw_toggle),
      ("AlwaysOnDM", always_on_dm_toggle),
      ("OpenpilotEnabledToggle", enable_openpilot),
    )

    enable_openpilot.set_enabled(lambda: not ui_state.engaged)
    always_on_dm_toggle.set_enabled(not ui_state.params.get_bool("AlwaysOnDMLock"))

    if ui_state.params.get_bool("ShowDebugInfo"):
      gui_app.set_show_touches(True)
      gui_app.set_show_fps(True)

    ui_state.add_engaged_transition_callback(self._update_toggles)

  def _update_state(self):
    super()._update_state()
    self.tick()

  def tick(self):
    """Every frame in which its buttons show, here or in the new menus."""
    if ui_state.sm.updated["selfdriveState"]:
      personality = PERSONALITY_TO_INT[ui_state.sm["selfdriveState"].personality]
      if personality != ui_state.personality and ui_state.started:
        self._personality_toggle.set_value(self._personality_toggle._options[personality])
      ui_state.personality = personality

  def show_event(self):
    super().show_event()
    self._update_toggles()

  def _update_toggles(self):
    ui_state.update_params()
    self._initial_cruise_speed.refresh()

    if ui_state.CP is not None:
      self._personality_toggle.set_visible(ui_state.has_longitudinal_control)

    # Refresh toggles from params to mirror external changes
    for key, item in self._refresh_toggles:
      item.set_checked(ui_state.params.get_bool(key))
      if isinstance(item, DriverMonitoringControl):
        item.refresh()
    self._dm_reset_btn.set_value(
      "tap to ask again" if driver_monitoring_off_acknowledged(ui_state.params) else "will ask next time")

  def _on_reset_dm_acknowledgement(self):
    reset_acknowledgement(ui_state.params, source="settings")
    self._update_toggles()
