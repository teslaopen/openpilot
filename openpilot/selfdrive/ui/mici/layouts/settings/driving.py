from openpilot.cereal import log

from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.common.params import Params
from openpilot.selfdrive.controls.lib.driving_prefs import (
  PARAM_ACCEL_PROFILE, PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM,
  clamp_follow_distance, clamp_lane_offset_cm, follow_seconds,
)
from openpilot.selfdrive.ui.mici.widgets.button import BigParamControl, BigMultiParamToggle, BigMultiToggle
from openpilot.system.ui.lib.application import gui_app
from openpilot.selfdrive.ui.layouts.settings.common import restart_needed_callback
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.mici.layouts.settings.initial_cruise_speed import InitialCruiseSpeedButton

PERSONALITY_TO_INT = log.LongitudinalPersonality.schema.enumerants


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
    always_on_dm_toggle = BigParamControl("always-on driver monitor", "AlwaysOnDM", description="Monitor the driver even when openpilot is not engaged.")
    enable_openpilot = BigParamControl("enable openpilot", "OpenpilotEnabledToggle", toggle_callback=restart_needed_callback,
                                       description="Enable to use openpilot driver assistance.\n" +
                                                   "Disable to use your car's stock driver assistance.")

    # Driving feel (parity with 3X toggles; same params/defaults).
    # Tap a multi button to cycle. Lane position applies whenever
    # openpilot steers, the speed ones only while openpilot controls the speed.
    params = Params()
    lane_values = list(range(-60, 61, 10))
    lane_labels = ["Center" if v == 0 else f"{abs(v)} cm {'right' if v > 0 else 'left'}" for v in lane_values]
    lane_btn = BigMultiToggle("lane position", lane_labels,
                              select_callback=lambda label: params.put(PARAM_LANE_OFFSET_CM, lane_values[lane_labels.index(label)], block=False),
                              description="Where the car aims in the lane. Center is how it drives today.")
    lane_btn.set_value(lane_labels[lane_values.index(clamp_lane_offset_cm(params.get(PARAM_LANE_OFFSET_CM, return_default=True)))])

    gap_values = list(range(1, 8))
    gap_labels = [f"{follow_seconds(v):.1f} s" for v in gap_values]
    gap_btn = BigMultiToggle("following gap", gap_labels,
                             select_callback=lambda label: params.put(PARAM_FOLLOW_DISTANCE, gap_values[gap_labels.index(label)], block=False),
                             description="Time gap kept to the car in front while following.")
    gap_btn.set_value(gap_labels[gap_values.index(clamp_follow_distance(params.get(PARAM_FOLLOW_DISTANCE, return_default=True)))])

    accel_btn = BigMultiParamToggle("acceleration", PARAM_ACCEL_PROFILE, ["Gentle", "Standard", "Brisk"],
                                    description="How eagerly the car speeds up. Never beyond today's limit.")
    decel_btn = BigMultiParamToggle("braking feel", PARAM_DECEL_PROFILE, ["Smooth", "Standard", "Firm"],
                                    description="How firmly the car slows for traffic. Only Smooth limits comfort braking; Standard and Firm do not. Never less when close, stopping, or slowing for a curve.")

    for button in (gap_btn, accel_btn, decel_btn, self._personality_toggle):
      button.set_visible(lambda: ui_state.has_longitudinal_control)

    self._scroller.add_widgets([
      lane_btn,
      gap_btn,
      accel_btn,
      decel_btn,
      self._personality_toggle,
      self._initial_cruise_speed,
      always_on_dm_toggle,
      ldw_toggle,
      enable_openpilot,
    ])

    # Toggle lists
    self._refresh_toggles = (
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

    # Refresh toggles from params to mirror external changes
    for key, item in self._refresh_toggles:
      item.set_checked(ui_state.params.get_bool(key))
