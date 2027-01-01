from openpilot.cereal import log
from openpilot.common.params import Params, UnknownKeyName
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.list_view import ListItem, multiple_button_item, toggle_item
from openpilot.system.ui.widgets.scroller_tici import Scroller
from openpilot.system.ui.lib.multilang import tr, tr_noop
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.layouts.settings.initial_cruise_speed import InitialCruiseSpeedControl
from openpilot.selfdrive.ui.layouts.settings.driving_feel import follow_distance_control, lane_offset_control
from openpilot.selfdrive.controls.lib.driving_prefs import clamp_profile

PERSONALITY_TO_INT = log.LongitudinalPersonality.schema.enumerants

# Description constants
DESCRIPTIONS = {
  "OpenpilotEnabledToggle": tr_noop(
    "Use the openpilot system for adaptive cruise control and lane keep driver assistance. " +
    "Your attention is required at all times to use this feature."
  ),
  "DisengageOnAccelerator": tr_noop("When enabled, pressing the accelerator pedal will disengage openpilot."),
  "LongitudinalPersonality": tr_noop(
    "Standard is recommended. Aggressive follows closer, with firmer gas and braking. " +
    "Relaxed follows at the same distance as Standard, with gentler acceleration. " +
    "On supported cars, you can cycle through these personalities with your steering wheel distance button."
  ),
  "IsLdwEnabled": tr_noop(
    "Receive alerts to steer back into the lane when your vehicle drifts over a detected lane line " +
    "without a turn signal activated while driving over 31 mph (50 km/h)."
  ),
  "AlwaysOnDM": tr_noop("Enable driver monitoring even when openpilot is not engaged."),
  'RecordFront': tr_noop("Upload data from the cabin camera and help improve the driver monitoring algorithm."),
  "IsMetric": tr_noop("Display speed in km/h instead of mph."),
  "RecordAudio": tr_noop("Record and store microphone audio while driving. The audio will be included in the dashcam video in comma connect."),
  # Driving feel. Ford's cruise controls the speed on this truck, so what
  # belongs to openpilot's own gas and brake is hidden.
  "DrivingLaneOffsetCm": tr_noop(
    "Prefer driving left or right of lane centre while openpilot steers. "
    "Center is exactly the current behaviour. The preference is gentle and "
    "gives way to traffic, obstacles, lane changes and your steering."
  ),
  "NAPFollowDistance": tr_noop(
    "Following gap in seconds. Applies only when openpilot controls speed "
    "(experimental); the truck's own cruise keeps its own following settings."
  ),
  "DrivingAccelProfile": tr_noop(
    "How eagerly openpilot accelerates. Applies only when openpilot "
    "controls speed (experimental); the truck's own cruise is unchanged. "
    "Brisk never exceeds the current maximum acceleration."
  ),
  "DrivingDecelProfile": tr_noop(
    "How firmly openpilot brakes for comfort. Only Smooth limits comfort "
    "braking; Standard and Firm do not. Applies only when openpilot "
    "controls speed (experimental); the truck's own cruise is unchanged. "
    "Emergency braking, model-requested stops and curve slowing always "
    "keep full authority."
  ),
}


class TogglesLayout(Widget):
  def __init__(self):
    super().__init__()
    self._params = Params()

    # param, title, desc, icon, needs_restart
    self._toggle_defs = {
      "OpenpilotEnabledToggle": (
        lambda: tr("Enable openpilot"),
        DESCRIPTIONS["OpenpilotEnabledToggle"],
        "chffr_wheel.png",
        True,
      ),
      "DisengageOnAccelerator": (
        lambda: tr("Disengage on Accelerator Pedal"),
        DESCRIPTIONS["DisengageOnAccelerator"],
        "disengage_on_accelerator.png",
        False,
      ),
      "IsLdwEnabled": (
        lambda: tr("Enable Lane Departure Warnings"),
        DESCRIPTIONS["IsLdwEnabled"],
        "warning.png",
        False,
      ),
      "AlwaysOnDM": (
        lambda: tr("Always-On Driver Monitoring"),
        DESCRIPTIONS["AlwaysOnDM"],
        "monitoring.png",
        False,
      ),
      "RecordFront": (
        lambda: tr("Record and Upload Cabin Camera"),
        DESCRIPTIONS["RecordFront"],
        "monitoring.png",
        True,
      ),
      "RecordAudio": (
        lambda: tr("Record and Upload Microphone Audio"),
        DESCRIPTIONS["RecordAudio"],
        "microphone.png",
        True,
      ),
      "IsMetric": (
        lambda: tr("Use Metric System"),
        DESCRIPTIONS["IsMetric"],
        "metric.png",
        False,
      ),
    }

    self._long_personality_setting = multiple_button_item(
      lambda: tr("Driving Personality"),
      lambda: tr(DESCRIPTIONS["LongitudinalPersonality"]),
      buttons=[lambda: tr("Aggressive"), lambda: tr("Standard"), lambda: tr("Relaxed")],
      button_width=255,
      callback=self._set_longitudinal_personality,
      selected_index=self._params.get("LongitudinalPersonality", return_default=True),
      icon="speed_limit.png"
    )

    self._toggles: dict[str, ListItem] = {}
    self._initial_cruise_speed = ListItem(
      title=lambda: tr("Initial Max Speed"),
      description=lambda: tr("Max speed when engaging openpilot. If you are already driving faster, your current speed is used. " +
                             "Resume restores the previous max speed. Changes apply the next time you engage."),
      action_item=InitialCruiseSpeedControl(),
      icon="speed_limit.png",
    )
    self._initial_cruise_speed.set_visible(lambda: ui_state.CP is not None and ui_state.has_longitudinal_control and not ui_state.CP.pcmCruise)

    # Driving feel controls. Lane position applies whenever openpilot
    # steers, the others only while openpilot controls the speed.
    self._lane_offset_setting = ListItem(
      title=lambda: tr("Lane Position"),
      description=lambda: tr(DESCRIPTIONS["DrivingLaneOffsetCm"]),
      action_item=lane_offset_control(),
      icon="speed_limit.png",
    )
    self._follow_distance_setting = ListItem(
      title=lambda: tr("Following Gap"),
      description=lambda: tr(DESCRIPTIONS["NAPFollowDistance"]),
      action_item=follow_distance_control(),
      icon="speed_limit.png",
    )
    self._accel_profile_setting = multiple_button_item(
      lambda: tr("Acceleration"),
      lambda: tr(DESCRIPTIONS["DrivingAccelProfile"]),
      buttons=[lambda: tr("Gentle"), lambda: tr("Standard"), lambda: tr("Brisk")],
      button_width=200,
      callback=lambda idx: self._params.put("DrivingAccelProfile", clamp_profile(idx), block=False),
      selected_index=clamp_profile(self._params.get("DrivingAccelProfile", return_default=True)),
      icon="speed_limit.png",
    )
    self._decel_profile_setting = multiple_button_item(
      lambda: tr("Braking Feel"),
      lambda: tr(DESCRIPTIONS["DrivingDecelProfile"]),
      buttons=[lambda: tr("Smooth"), lambda: tr("Standard"), lambda: tr("Firm")],
      button_width=200,
      callback=lambda idx: self._params.put("DrivingDecelProfile", clamp_profile(idx), block=False),
      selected_index=clamp_profile(self._params.get("DrivingDecelProfile", return_default=True)),
      icon="speed_limit.png",
    )
    for item in (self._long_personality_setting, self._follow_distance_setting, self._accel_profile_setting, self._decel_profile_setting):
      item.set_visible(lambda: ui_state.has_longitudinal_control)
    self._locked_toggles = set()
    for param, (title, desc, icon, needs_restart) in self._toggle_defs.items():
      toggle = toggle_item(
        title,
        desc,
        self._params.get_bool(param),
        callback=lambda state, p=param: self._toggle_callback(state, p),
        icon=icon,
      )

      try:
        locked = self._params.get_bool(param + "Lock")
      except UnknownKeyName:
        locked = False
      toggle.action_item.set_enabled(not locked)

      # Make description callable for live translation
      additional_desc = ""
      if needs_restart and not locked:
        additional_desc = tr("Changing this setting will restart openpilot if the car is powered on.")
      toggle.set_description(lambda og_desc=toggle.description, add_desc=additional_desc: tr(og_desc) + (" " + tr(add_desc) if add_desc else ""))

      # track for engaged state updates
      if locked:
        self._locked_toggles.add(param)

      self._toggles[param] = toggle

      # insert longitudinal personality after NDOG toggle
      if param == "DisengageOnAccelerator":
        self._toggles["LongitudinalPersonality"] = self._long_personality_setting
        self._toggles["InitialCruiseSpeedKph"] = self._initial_cruise_speed
        self._toggles["DrivingLaneOffsetCm"] = self._lane_offset_setting
        self._toggles["NAPFollowDistance"] = self._follow_distance_setting
        self._toggles["DrivingAccelProfile"] = self._accel_profile_setting
        self._toggles["DrivingDecelProfile"] = self._decel_profile_setting

    self._scroller = Scroller(list(self._toggles.values()), line_separator=True, spacing=0)

    ui_state.add_engaged_transition_callback(self._update_toggles)

  def _update_state(self):
    if ui_state.sm.updated["selfdriveState"]:
      personality = PERSONALITY_TO_INT[ui_state.sm["selfdriveState"].personality]
      if personality != ui_state.personality and ui_state.started:
        self._long_personality_setting.action_item.set_selected_button(personality)
      ui_state.personality = personality

  def show_event(self):
    super().show_event()
    self._scroller.show_event()
    self._update_toggles()

  def _update_toggles(self):
    ui_state.update_params()
    self._initial_cruise_speed.action_item.refresh()
    # Refresh driving-feel controls from params (clamped) on show.
    self._lane_offset_setting.action_item.refresh()
    self._follow_distance_setting.action_item.refresh()
    self._accel_profile_setting.action_item.set_selected_button(
      clamp_profile(self._params.get("DrivingAccelProfile", return_default=True)))
    self._decel_profile_setting.action_item.set_selected_button(
      clamp_profile(self._params.get("DrivingDecelProfile", return_default=True)))

    if ui_state.CP is not None:
      self._long_personality_setting.action_item.set_enabled(ui_state.has_longitudinal_control)

    # TODO: make a param control list item so we don't need to manage internal state as much here
    # refresh toggles from params to mirror external changes
    for param in self._toggle_defs:
      self._toggles[param].action_item.set_state(self._params.get_bool(param))

    # these toggles need restart, block while engaged
    for toggle_def in self._toggle_defs:
      if self._toggle_defs[toggle_def][3] and toggle_def not in self._locked_toggles:
        self._toggles[toggle_def].action_item.set_enabled(not ui_state.engaged)

  def _render(self, rect):
    self._scroller.render(rect)

  def _toggle_callback(self, state: bool, param: str):
    self._params.put_bool(param, state, block=True)
    if param == "IsMetric":
      self._update_toggles()

    if self._toggle_defs[param][3]:
      self._params.put_bool("OnroadCycleRequested", True, block=True)

  def _set_longitudinal_personality(self, button_index: int):
    self._params.put("LongitudinalPersonality", button_index, block=True)
