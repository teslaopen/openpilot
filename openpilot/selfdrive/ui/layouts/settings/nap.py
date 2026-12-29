import os
import subprocess
import time
import raylib_nb as rl
from openpilot.common.params import Params
from openpilot.common.basedir import BASEDIR
from openpilot.system.ui.widgets import Widget, DialogResult
from openpilot.system.ui.widgets.list_view import (
  toggle_item, button_item, multiple_button_item, ITEM_PADDING,
)
from openpilot.system.ui.widgets.scroller_tici import Scroller
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
from openpilot.system.ui.widgets.option_dialog import MultiOptionDialog
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets.html_render import HtmlRenderer, ElementType
from openpilot.selfdrive.ui.layouts.settings.nap_content import (
  AUTO_BEAMS_DESCRIPTION,
  AUTO_WIPERS_DESCRIPTION,
  BACKUP_EPAS_INSTRUCTIONS,
  CALIBRATE_PEDAL_INSTRUCTIONS,
  FLASH_EPAS_INSTRUCTIONS,
  LANE_CHANGE_DELAY_DESCRIPTION,
  LANE_CHANGE_DESCRIPTION,
  LANE_CHANGE_WARNING,
  LANE_CHANGE_WARNING_WHY,
  COND_EXP_CURVE_DESCRIPTION,
  COND_EXP_LEAD_DESCRIPTION,
  COND_EXP_STOP_DESCRIPTION,
  CONDITIONAL_EXPERIMENTAL_DESCRIPTION,
  CURVE_OFFSET_DESCRIPTION,
  CURVE_SPEED_DESCRIPTION,
  CURVE_STRENGTH_DESCRIPTION,
  CURVE_STRENGTH_LABELS,
  MAP_STOP_SIGNS_DESCRIPTION,
  SPEED_LIMIT_DESCRIPTION,
  SPEED_LIMIT_MAP_DESCRIPTION,
  SPEED_LIMIT_OFFSET_DESCRIPTION,
  SPEED_LIMIT_UNKNOWN_DESCRIPTION,
  SPEED_LIMIT_UNKNOWN_LABELS,
  STEERING_BRAKE_BEHAVIOR_DESCRIPTION,
  STEERING_BRAKE_BEHAVIOR_LABELS,
  SIGNAL_PAUSE_DESCRIPTION,
  SIGNAL_PAUSE_SPEED_DESCRIPTION,
  SIGNAL_PAUSE_WARNING,
  SIGNAL_PAUSE_WARNING_WHY,
  STALK_PUSH_DESCRIPTION,
  STALK_PUSH_TEXT,
  STALK_PUSH_WARNING_WHY,
  STEERING_PAUSE_SPEED_DESCRIPTION,
  STEERING_STAYS_ON_DESCRIPTION,
  STEERING_STAYS_ON_WARNING,
  STEERING_STAYS_ON_WARNING_WHY,
  DIAGNOSTIC_DESCRIPTION,
  DIAGNOSTIC_WARNING,
  DIAGNOSTIC_WARNING_WHY,
  TURN_DESCRIPTION,
  TURN_WARNING,
  TURN_WARNING_WHY,
  FOLLOWING_GAP_DESCRIPTION,
  REGEN_ALARM_DESCRIPTION,
  REGEN_ALARM_LABELS,
  REGEN_ALARM_WARNINGS,
  REGEN_ALARM_WARNING_WHY,
  RESTORE_EPAS_INSTRUCTIONS,
  SETUP_NAME,
  SHORT_GAP_WARNING,
  SHORT_GAP_WARNING_LONG,
  acknowledgments_html,
  lane_change_delay_label,
  speed_limit_offset_label,
  stalk_push_warning,
  steering_pause_speed_label,
)
from opendbc.car.tesla.preap.nap_params import (
  NAPParamKeys, DEFAULTS, LANE_CHANGE_DELAY_MAX, clamp_lane_change_delay, FOLLOW_MAX_SPEED_MAX, FOLLOW_MAX_SPEED_MIN, FOLLOW_MAX_SPEED_STEP,
  SIGNAL_PAUSE_SPEEDS, STEERING_PAUSE_SPEED_MAX, STEERING_PAUSE_SPEED_MIN, clamp_brake_behavior, clamp_follow_max_speed,
  clamp_signal_pause_speed, clamp_steering_pause_speed,
  follow_max_speed_label, REGEN_ALARM_LOUD, STALK_PUSH_FREE, read_regen_alarm, read_stalk_push, save_regen_alarm, save_stalk_push,
)
from openpilot.selfdrive.speedlimit import PARAM_STATUS
from openpilot.selfdrive.ui.lib.speed_limit import can_request_map, map_status_text, request_map
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import SettingsTabs, default_of
from openpilot.selfdrive.ui.layouts.settings.nap_setup import GuidedSetup, SetupAdapter
from openpilot.selfdrive.ui.layouts.settings.extra_cameras import ExtraCamerasCheck
from openpilot.selfdrive.controls.lib.driving_prefs import (
  ACCEL_PROFILE_LABELS, DECEL_PROFILE_LABELS, PARAM_ACCEL_PROFILE,
  PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM,
  clamp_accel_profile, clamp_decel_profile,
  clamp_lane_offset_cm, preap_follow_seconds, read_follow_step, save_follow_step, shortest_follow_step, lane_offset_label,
  DEFAULT_ACCEL_PROFILE, DEFAULT_DECEL_PROFILE, DEFAULT_FOLLOW_DISTANCE,
  DEFAULT_LANE_OFFSET_CM, FOLLOW_DISTANCE_MAX, FOLLOW_DISTANCE_SHORTEST, PARAM_SHORT_GAP_ACCEPTED,
  LANE_OFFSET_MAX_CM, LANE_OFFSET_MIN_CM, LANE_OFFSET_STEP_CM,
)
from openpilot.selfdrive.ui.widgets.code_page import CodePage
from openpilot.selfdrive.ui.widgets.driving_feel import HoldStepperAction, StepperAction, stepper_item
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.selfdrive.ui.lib.alert_volumes import ROUTINE_VOLUMES, clamp_routine_volume
from openpilot.selfdrive.ui.lib.calm import LABELS as SCREEN_COLOR_LABELS, clamp_screen_colors
from openpilot.selfdrive.ui.lib.model_status import model_status
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM_LABELS, clamp_night_dim
from openpilot.selfdrive.ui.lib.settings_backup import (
  backup_keys,
  BACKUP_PARAM, COPY_FILE, apply_backup, backup_summary, copy_path, make_backup, parse_backup, saved_copy, share_text, store_copy,
)
from openpilot.selfdrive.ui.lib.theme_path import THEME_LABELS, clamp_theme_index


class SectionHeader(Widget):
  """Lightweight section label to visually separate groups of settings."""

  HEADER_HEIGHT = 70

  def __init__(self, title: str):
    super().__init__()
    self._title = title
    self._font = gui_app.font(FontWeight.BOLD)
    self.set_rect(rl.Rectangle(0, 0, 0, self.HEADER_HEIGHT))

  def set_parent_rect(self, parent_rect: rl.Rectangle):
    super().set_parent_rect(parent_rect)
    self._rect.width = parent_rect.width

  def _render(self, rect):
    text_size = measure_text_cached(self._font, self._title, 40)
    text_y = self._rect.y + (self._rect.height - text_size.y) / 2
    rl.draw_text_ex(
      self._font, self._title,
      rl.Vector2(self._rect.x + ITEM_PADDING, text_y),
      40, 0, rl.Color(180, 180, 180, 255),
    )


class CreditsBlock(Widget):
  """Static block of HTML-rendered credits text with auto-sized height."""

  def __init__(self, html: str):
    super().__init__()
    self._html = HtmlRenderer(
      text=html,
      text_size={ElementType.P: 40},
      text_color=rl.Color(140, 140, 140, 255),
    )
    self.set_rect(rl.Rectangle(0, 0, 0, 200))  # placeholder height

  def set_parent_rect(self, parent_rect: rl.Rectangle):
    super().set_parent_rect(parent_rect)
    self._rect.width = parent_rect.width
    content_w = int(self._rect.width - ITEM_PADDING * 2)
    self._rect.height = self._html.get_total_height(content_w) + ITEM_PADDING

  def _render(self, rect):
    content_w = int(self._rect.width - ITEM_PADDING * 2)
    h = self._html.get_total_height(content_w)
    html_rect = rl.Rectangle(
      self._rect.x + ITEM_PADDING, self._rect.y,
      content_w, h,
    )
    self._html.set_rect(html_rect)
    self._html.render(html_rect)


def section_header_item(title: str) -> SectionHeader:
  return SectionHeader(title)


class NAPLayout(Widget):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._setup = SetupAdapter()
    self._map_status: dict | None = None
    self._map_status_read = 0.0
    self._build_items()
    self._scroller = Scroller(self._all_items, line_separator=True, spacing=0)
    self._tabs = SettingsTabs(self._all_items, self._params)
    self._in_tabs = False

  def _build_items(self):
    """Build all list items organized into sections."""
    self._all_items = []
    self._toggle_map = {}  # param_key -> ListItem (for refresh)

    self._all_items.append(section_header_item("Start here"))
    self._add_toggle(
      NAPParamKeys.NEW_MENUS, "New menus",
      "On by default. All settings in eight groups, with the ten that people change most on the first page and a search. "
      "Off: the old settings pages. The settings themselves are the same in both, and so are their warnings.",
    )
    self._all_items.append(button_item(
      SETUP_NAME, "Start",
      description=" ".join((
        "One step at a time: save a copy, then flash your electric power steering (EPAS) so openpilot can turn the wheel.",
        "After that: the pedal, following, your first drive and the camera.",
      )),
      callback=self._on_guided_setup,
    ))

    self._all_items.append(section_header_item("Speed"))
    self._add_toggle(
      NAPParamKeys.FOLLOW_LEAD_ENABLED,
      "Follow the car in front",
      "Adaptive cruise without a pedal box: comma taps cruise down and up for you, up to the speed you set. "
      "It also slows for red lights and stop signs it sees, but it can miss them and only has regen: you always finish the stop. "
      "When it has to slow hard it switches cruise off for full regen. Pull the stalk twice to resume. "
      "It stops following below about 18 mph. Pressing the brake alone may leave steering on - push the stalk away or steer firmly to turn it off. Restart after changing. A pedal box, if fitted, takes over instead.",
      needs_reboot=True,
    )

    self._max_speed_stepper = StepperAction(
      value=clamp_follow_max_speed(self._params.get(NAPParamKeys.FOLLOW_MAX_SPEED, return_default=True)),
      min_value=FOLLOW_MAX_SPEED_MIN, max_value=FOLLOW_MAX_SPEED_MAX, step=FOLLOW_MAX_SPEED_STEP,
      label_fn=lambda v: follow_max_speed_label(v, ui_state.is_metric),
      callback=lambda v: self._params.put(NAPParamKeys.FOLLOW_MAX_SPEED, v),
      center_width=300,
    )
    self._all_items.append(stepper_item(
      "Top speed",
      "Following never sets cruise above this speed. If cruise is already set higher, it is tapped down to it. "
      "Your own set speed still applies when it is lower.",
      self._max_speed_stepper,
    ))

    self._stalk_push_item = button_item("Full stalk push", "Change", STALK_PUSH_DESCRIPTION, callback=self._on_stalk_push)
    self._stalk_push_item.action_item.set_value(lambda: STALK_PUSH_TEXT[self._stalk_push()][0])
    self._all_items.append(self._stalk_push_item)
    self._add_toggle(
      NAPParamKeys.WHY_SLOWER, "Say why it goes slower than MAX",
      "Off by default. Under MAX, beside the speed the car's cruise is set to: \"traffic\", \"curve\", \"limit\" or \"stop\", " +
      "whichever holds the car back. Text only, the speed stays the same.",
    )
    self._add_toggle(
      NAPParamKeys.PULL_ANSWER, "Say what a stalk pull did",
      "Off by default. When a double pull gives steering alone, the screen says why: the second pull came too late, the car is "
      "too slow or not in Drive. And after \"openpilot Unavailable\" you just pull again, without pushing the stalk away first.",
    )

    self._regen_alarm_item = multiple_button_item(
      "When regen isn't enough", REGEN_ALARM_DESCRIPTION, list(REGEN_ALARM_LABELS),
      read_regen_alarm(self._params),
      button_width=205,
      callback=self._on_regen_alarm,
    )
    self._all_items.append(self._regen_alarm_item)

    self._lane_change_item = toggle_item(
      "Lane changes on the signal alone", description=LANE_CHANGE_DESCRIPTION,
      initial_state=self._params.get_bool(NAPParamKeys.SIGNAL_LANE_CHANGE), callback=self._on_lane_change_toggle,
    )
    self._toggle_map[NAPParamKeys.SIGNAL_LANE_CHANGE] = self._lane_change_item
    self._all_items.append(self._lane_change_item)

    self._lane_change_delay_stepper = HoldStepperAction(
      value=self._saved_lane_change_delay(), min_value=0, max_value=LANE_CHANGE_DELAY_MAX, step=1,
      label_fn=lane_change_delay_label,
      callback=lambda v: self._params.put(NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY, v),
      center_width=240,
    )
    self._all_items.append(stepper_item("Wait after the signal", LANE_CHANGE_DELAY_DESCRIPTION, self._lane_change_delay_stepper))

    self._turn_item = toggle_item(
      "Steer turns (experimental)", description=TURN_DESCRIPTION,
      initial_state=self._params.get_bool(NAPParamKeys.TURN_STEERING), callback=self._on_turn_toggle,
    )
    self._toggle_map[NAPParamKeys.TURN_STEERING] = self._turn_item
    self._all_items.append(self._turn_item)

    self._signal_pause_item = toggle_item(
      "Pause steering while signalling (experimental)", description=SIGNAL_PAUSE_DESCRIPTION,
      initial_state=self._params.get_bool(NAPParamKeys.SIGNAL_PAUSE), callback=self._on_signal_pause_toggle,
    )
    self._toggle_map[NAPParamKeys.SIGNAL_PAUSE] = self._signal_pause_item
    self._all_items.append(self._signal_pause_item)
    self._signal_pause_speed_stepper = StepperAction(
      value=clamp_signal_pause_speed(self._params.get(NAPParamKeys.SIGNAL_PAUSE_SPEED, return_default=True)),
      min_value=SIGNAL_PAUSE_SPEEDS[0], max_value=SIGNAL_PAUSE_SPEEDS[-1], step=5,
      label_fn=lambda v: steering_pause_speed_label(v, ui_state.is_metric),
      callback=lambda v: self._params.put(NAPParamKeys.SIGNAL_PAUSE_SPEED, v),
      center_width=240,
    )
    self._all_items.append(stepper_item("Signalling pause below", SIGNAL_PAUSE_SPEED_DESCRIPTION, self._signal_pause_speed_stepper))

    self._add_toggle(
      NAPParamKeys.STEER_CHECK, "Warn when the car isn't steering (experimental)",
      "Off by default. The car's steering can stop obeying without telling the comma, and then nothing warns you. With this on, "
      "\"Take control immediately\" comes when the wheel stays away from where it was sent for about a second while you don't hold it. "
      "It can be wrong: say so if it comes while the car steers well.",
    )
    self._steering_stays_on_item = toggle_item(
      "Steering stays on", description=STEERING_STAYS_ON_DESCRIPTION,
      initial_state=self._params.get_bool(NAPParamKeys.STEERING_STAYS_ON),
      callback=self._on_steering_stays_on_toggle,
    )
    self._toggle_map[NAPParamKeys.STEERING_STAYS_ON] = self._steering_stays_on_item
    self._all_items.append(self._steering_stays_on_item)

    self._brake_behavior_item = multiple_button_item(
      "When you brake",
      STEERING_BRAKE_BEHAVIOR_DESCRIPTION,
      list(STEERING_BRAKE_BEHAVIOR_LABELS),
      clamp_brake_behavior(self._params.get(NAPParamKeys.STEERING_BRAKE_BEHAVIOR, return_default=True)),
      button_width=300,
      callback=lambda i: self._params.put(NAPParamKeys.STEERING_BRAKE_BEHAVIOR, i),
    )
    self._all_items.append(self._brake_behavior_item)

    self._pause_speed_stepper = StepperAction(
      value=clamp_steering_pause_speed(self._params.get(NAPParamKeys.STEERING_PAUSE_SPEED, return_default=True)),
      min_value=STEERING_PAUSE_SPEED_MIN, max_value=STEERING_PAUSE_SPEED_MAX, step=5,
      label_fn=lambda v: steering_pause_speed_label(v, ui_state.is_metric),
      callback=lambda v: self._params.put(NAPParamKeys.STEERING_PAUSE_SPEED, v),
      center_width=240,
    )
    self._all_items.append(stepper_item("Pause below", STEERING_PAUSE_SPEED_DESCRIPTION, self._pause_speed_stepper))

    # Curve speed / speed limit / conditional experimental: all off
    # by default, never above the driver's set maximum.
    self._add_toggle(NAPParamKeys.CURVE_SPEED, "Curve speed", CURVE_SPEED_DESCRIPTION)
    self._curve_strength_item = multiple_button_item(
      "Curve speed strength", CURVE_STRENGTH_DESCRIPTION, list(CURVE_STRENGTH_LABELS),
      max(0, min(2, self._params.get(NAPParamKeys.CURVE_SPEED_STRENGTH, return_default=True) or 0)),
      button_width=250,
      callback=lambda i: self._params.put(NAPParamKeys.CURVE_SPEED_STRENGTH, i),
    )
    self._all_items.append(self._curve_strength_item)
    self._curve_offset_stepper = StepperAction(
      value=self._saved_curve_offset(), min_value=0, max_value=30, step=5,
      label_fn=lambda v: f"+{v}%",
      callback=lambda v: self._params.put(NAPParamKeys.CURVE_SPEED_OFFSET, v),
      center_width=240,
    )
    self._all_items.append(stepper_item("Curve speed offset", CURVE_OFFSET_DESCRIPTION, self._curve_offset_stepper))
    self._add_toggle(NAPParamKeys.SPEED_LIMIT_ASSIST, "Speed limit assist", SPEED_LIMIT_DESCRIPTION)
    self._speed_limit_offset_stepper = StepperAction(
      value=max(-10, min(15, self._params.get(NAPParamKeys.SPEED_LIMIT_OFFSET, return_default=True) or 0)),
      min_value=-10, max_value=15, step=1,
      label_fn=lambda v: speed_limit_offset_label(v, ui_state.is_metric),
      callback=lambda v: self._params.put(NAPParamKeys.SPEED_LIMIT_OFFSET, v),
      center_width=240,
    )
    self._all_items.append(stepper_item("Speed limit offset", SPEED_LIMIT_OFFSET_DESCRIPTION,
                                        self._speed_limit_offset_stepper))
    self._speed_limit_unknown_item = multiple_button_item(
      "Where the limit isn't known", SPEED_LIMIT_UNKNOWN_DESCRIPTION, list(SPEED_LIMIT_UNKNOWN_LABELS), self._saved_speed_limit_unknown(),
      button_width=380, callback=lambda i: self._params.put(NAPParamKeys.SPEED_LIMIT_UNKNOWN, i))
    self._all_items.append(self._speed_limit_unknown_item)
    self._speed_limit_map_item = button_item("Speed limit map", "Get now", SPEED_LIMIT_MAP_DESCRIPTION, callback=lambda: request_map(self._params),
                                             enabled=lambda: can_request_map(self._speed_limit_map_status(), ui_state.started))
    self._speed_limit_map_item.action_item.set_value(lambda: map_status_text(self._speed_limit_map_status(), ui_state.map_wanted, ui_state.started))
    self._all_items.append(self._speed_limit_map_item)
    self._add_toggle(NAPParamKeys.MAP_STOP_SIGNS, "Stop signs on the map", MAP_STOP_SIGNS_DESCRIPTION)
    self._add_toggle(NAPParamKeys.CONDITIONAL_EXPERIMENTAL, "Conditional experimental",
                     CONDITIONAL_EXPERIMENTAL_DESCRIPTION)
    self._add_toggle(NAPParamKeys.COND_EXP_CURVE, "Experimental on curves", COND_EXP_CURVE_DESCRIPTION)
    self._add_toggle(NAPParamKeys.COND_EXP_LEAD, "Experimental with car in front", COND_EXP_LEAD_DESCRIPTION)
    self._add_toggle(NAPParamKeys.COND_EXP_STOP, "Experimental at stop signs/lights", COND_EXP_STOP_DESCRIPTION)

    self._add_driving_feel_section()

    self._all_items.append(section_header_item("Wipers and lights"))
    self._add_toggle(NAPParamKeys.AUTO_WIPERS, "Automatic wipers", AUTO_WIPERS_DESCRIPTION)
    self._add_toggle(NAPParamKeys.AUTO_BEAMS, "Dip high beams for other cars", AUTO_BEAMS_DESCRIPTION)

    self._all_items.append(section_header_item("Service commands (experimental)"))
    self._diagnostic_item = toggle_item(
      "Service commands, parked diagnostics (experimental)", description=DIAGNOSTIC_DESCRIPTION,
      initial_state=self._params.get_bool(NAPParamKeys.DIAGNOSTIC_COMMANDS),
      callback=self._on_diagnostic_toggle,
    )
    self._toggle_map[NAPParamKeys.DIAGNOSTIC_COMMANDS] = self._diagnostic_item
    self._all_items.append(self._diagnostic_item)

    self._all_items.append(section_header_item("Fun"))
    self._add_toggle(
      NAPParamKeys.RAINBOW_PATH,
      "Rainbow driving path (experimental)",
      "Experimental, not yet tested on a device. Display only: the driving path on screen becomes a fixed "
      "rainbow instead of green. It changes nothing about steering or speed, is no more opaque than the "
      "stock path, and lane lines, the car in front and every warning keep their normal colors. Note: the "
      "normal path turns from green to red as the car slows, and the rainbow hides that cue. Off by default.",
    )

    self._add_toggle(
      NAPParamKeys.LEAD_DEPARTED_ALERT,
      "Chime when the car ahead drives off (experimental)",
      "Off by default. When you stand behind a car with steering or cruise on, a soft chime and \"Car Ahead Moved\" tell you "
      "that it drove off. Your car does nothing by itself: look, then go. It can be late or stay silent.",
    )
    self._add_toggle(
      NAPParamKeys.GREEN_LIGHT_ALERT,
      "Chime to check the light (experimental)",
      "Off by default. When you stand still with steering or cruise on and the driving model no longer expects to wait, a soft "
      "chime and \"Check The Light\" ask you to look. It does not see the color of the light and it can be wrong. "
      "Your car does nothing by itself.",
    )
    self._routine_volume_item = multiple_button_item(
      "Volume of routine sounds",
      "Only the sound when you engage and the two chimes above. Every other sound, like steering off or a brake warning, "
      "keeps its volume.",
      [f"{v:.0%}" for v in ROUTINE_VOLUMES],
      clamp_routine_volume(self._params.get(NAPParamKeys.ROUTINE_ALERT_VOLUME, return_default=True)),
      button_width=180,
      callback=lambda i: self._params.put(NAPParamKeys.ROUTINE_ALERT_VOLUME, i),
    )
    self._all_items.append(self._routine_volume_item)
    self._add_toggle(
      NAPParamKeys.QUICK_CONTROLS, "Quick controls on the driving screen",
      "Off by default. One-tap keys on the right side while driving: following distance, speeding up, driver monitoring, "
      "speed limit offset, traffic (shortest gap and quick to speed up) and more. They change the same settings as here, "
      "and what needs a safety warning asks for it first.",
    )
    self._add_toggle(
      NAPParamKeys.STATUS_LINE, "Say what is on",
      "Off by default. One line on the driving screen: is it steering, is it following (WAITS: cruise is off for now and comes back "
      "by itself), and the real gap to the car ahead beside the one you chose. The real gap moves a little around it. "
      "Text only.",
    )
    self._add_toggle(
      NAPParamKeys.MARK_KEY, "MARK key for the drive log",
      "Off by default. A key in the lower right corner of the driving screen. When the car does something odd, tap it once: the moment "
      "is marked in the drive log and that part of the log is kept. The flag in the side bar does the same with two taps.",
    )
    self._add_toggle(
      NAPParamKeys.STANDSTILL_TIMER, "How long you have been standing",
      "Off by default. After 3 seconds at a stop, minutes and seconds take the place of the 0. A display only.",
    )
    self._add_toggle(
      NAPParamKeys.NEW_LOOK, "New driving screen, numbers at the sides",
      "Off by default. The road in the middle. Left: your speed, MAX and LIMIT. Right: the quick controls, the car ahead and "
      "whether steering and following are on. Warnings look the same as before.",
    )
    self._screen_colors_item = multiple_button_item(
      "Screen colors",
      "Calm: the path, lines, buttons and numbers on the driving screen are softer, more so at night, so you see more of the camera "
      "picture. The buttons fade after 5 seconds without a touch, a tap still works at once. Bright: the strong colors from before. "
      "Warnings that need you always come at full strength.",
      list(SCREEN_COLOR_LABELS),
      clamp_screen_colors(self._params.get(NAPParamKeys.SCREEN_COLORS, return_default=True)),
      button_width=240,
      callback=lambda i: self._params.put(NAPParamKeys.SCREEN_COLORS, i),
    )
    self._all_items.append(self._screen_colors_item)
    self._night_dim_item = multiple_button_item(
      "Screen at night",
      "Makes the driving screen darker than normal when it is dark outside. While an alert shows, it is as bright as normal. "
      "Daylight does not change.",
      list(NIGHT_DIM_LABELS),
      clamp_night_dim(self._params.get(NAPParamKeys.SCREEN_NIGHT_DIM, return_default=True)),
      button_width=240,
      callback=lambda i: self._params.put(NAPParamKeys.SCREEN_NIGHT_DIM, i),
    )
    self._all_items.append(self._night_dim_item)
    self._theme_item = multiple_button_item(
      "Color of the driving path",
      "Only the path on the driving screen changes. The normal path turns from green to red as the car slows, "
      "a fixed color hides that. Rainbow path wins over this.",
      list(THEME_LABELS),
      clamp_theme_index(self._params.get(NAPParamKeys.THEME, return_default=True)),
      button_width=200,
      callback=lambda i: self._params.put(NAPParamKeys.THEME, i),
    )
    self._all_items.append(self._theme_item)

    self._model_status_item = button_item(
      "Driving model files", "Check",
      description="Shows whether the driving models were really downloaded to this comma. If not, it starts but never shows a path.",
      callback=self._on_model_status,
    )
    self._all_items.append(self._model_status_item)

    self._all_items.append(section_header_item("Your settings"))
    self._settings_backup_item = button_item(
      "Save a copy of my settings (experimental)",
      "Save a copy",
      description="Experimental, not yet tested on a device. Saves one copy of your option settings on this comma, "
      "so a reset or a bad experiment can be undone. Safety warnings you accepted, driver monitoring, pedal and "
      "radar calibration and car-type forcing are never copied: you accept warnings again in person. "
      "Saving changes nothing about how the car drives.",
      callback=self._on_save_settings_backup,
    )
    self._settings_backup_item.action_item.set_value(lambda: backup_summary(parse_backup(self._params.get(BACKUP_PARAM))[0]))
    self._all_items.append(self._settings_backup_item)
    self._settings_restore_item = button_item(
      "Put my saved settings back (experimental)",
      "Put back",
      description="Experimental, not yet tested on a device. Parked only. Puts the saved option settings back, "
      "including experimental options that were on when you saved. It cannot restore safety acknowledgements, "
      "driver monitoring, calibration or car-type forcing. Check every option afterwards before driving.",
      callback=self._on_restore_settings_backup,
      enabled=ui_state.is_offroad,
    )
    self._all_items.append(self._settings_restore_item)
    self._all_items.append(button_item(
      "Show my settings as a code", "Show",
      description="Everything you changed, as a code to photograph or scan with a phone. It holds settings and nothing about you, "
      f"your car or your drives. To use it on another comma, save the text as {COPY_FILE} beside the drives there, then put it back.",
      callback=self._on_show_settings_code,
    ))

    # Manual tools remain available, with the same preliminary parked-car
    # gate as guided setup. flash_epas.py rechecks direct CAN before acting.
    self._all_items.append(section_header_item("Advanced"))

    self._backup_epas_btn = button_item(
      "Save steering copy (EPAS)",
      "Save a copy",
      description="EPAS is your electric power steering. Read its software and save a copy; changes nothing.",
      callback=self._on_backup_epas,
    )
    self._backup_epas_btn.action_item.set_enabled(self._setup.epas_ready)
    self._all_items.append(self._backup_epas_btn)

    self._flash_epas_btn = button_item(
      "Update steering software (EPAS)",
      "Update",
      description="Change the steering software so openpilot can turn the wheel. A copy is saved first.",
      callback=self._on_flash_epas,
    )
    self._flash_epas_btn.action_item.set_enabled(self._setup.epas_ready)
    self._all_items.append(self._flash_epas_btn)

    self._restore_epas_btn = button_item(
      "Put the original software back",
      "Undo",
      description="Undo the steering change and put the original software back. Openpilot will no longer steer.",
      callback=self._on_restore_epas,
    )
    self._restore_epas_btn.action_item.set_enabled(self._setup.epas_ready)
    self._all_items.append(self._restore_epas_btn)

    self._emergency_disable_btn = button_item(
      "Emergency Disable",
      "Disable",
      description="Turn the extra comma pedal box off and forget what it learned. Restart required.",
      callback=self._on_emergency_disable,
    )
    self._all_items.append(self._emergency_disable_btn)

    self._reset_defaults_btn = button_item(
      "Reset to Defaults",
      "Reset",
      description="Reset all steering settings to factory defaults. This cannot be undone.",
      callback=self._on_reset_defaults,
    )
    self._reset_defaults_btn.action_item.set_enabled(ui_state.is_offroad)
    self._all_items.append(self._reset_defaults_btn)

    self._all_items.append(button_item(
      "Extra cameras",
      "Check",
      description="Check whether this comma can use a backup or mirror camera plugged into the spare USB-C port. Car must be off.",
      callback=lambda: gui_app.push_widget(ExtraCamerasCheck()),
      enabled=ui_state.is_offroad,
    ))

    # ── Acknowledgments ──
    self._all_items.append(section_header_item("Acknowledgments"))
    self._all_items.append(CreditsBlock(acknowledgments_html()))

  def _add_driving_feel_section(self):
    """Driving feel preferences. Defaults match previous behaviour;
    changes apply live (planner/controlsd re-read about once a second)."""
    self._all_items.append(section_header_item("Driving feel"))

    self._lane_stepper = StepperAction(
      value=clamp_lane_offset_cm(self._params.get(PARAM_LANE_OFFSET_CM, return_default=True)),
      min_value=LANE_OFFSET_MIN_CM, max_value=LANE_OFFSET_MAX_CM, step=LANE_OFFSET_STEP_CM,
      label_fn=lane_offset_label,
      callback=lambda v: self._params.put(PARAM_LANE_OFFSET_CM, v),
      center_width=360, lane_viz=True,
    )
    self._all_items.append(stepper_item(
      "Lane position",
      "Where the car aims in the lane. Center is exactly how it drives today. "
      "Left or right nudges it gently toward that side, only while both lane lines are clearly seen. "
      "It gives way for traffic, obstacles and lane changes, and never aims outside the lane.",
      self._lane_stepper,
    ))

    self._gap_stepper = StepperAction(
      value=read_follow_step(self._params),
      min_value=FOLLOW_DISTANCE_SHORTEST, max_value=FOLLOW_DISTANCE_MAX, step=1,
      label_fn=lambda v: f"{preap_follow_seconds(v):.1f} s",
      callback=self._on_following_gap,
      center_width=240,
    )
    self._all_items.append(stepper_item(
      "Following gap",
      FOLLOWING_GAP_DESCRIPTION,
      self._gap_stepper,
    ))

    self._accel_item = multiple_button_item(
      "Acceleration",
      "How eagerly the car speeds up when following or returning to your set speed. "
      "Gentle is slower and smoother; Brisk is keener but never beyond today's limit.",
      list(ACCEL_PROFILE_LABELS),
      clamp_accel_profile(self._params.get(PARAM_ACCEL_PROFILE, return_default=True)),
      button_width=210,
      callback=lambda i: self._params.put(PARAM_ACCEL_PROFILE, i),
    )
    self._all_items.append(self._accel_item)

    self._decel_item = multiple_button_item(
      "Braking feel",
      "How firmly the car slows for traffic ahead. Smooth eases off earlier and gentler when there is plenty of room; "
      "it never reduces slowing when the car ahead is close or for a red light. Firm feels more decisive, within what regen can do. "
      "Following cannot use the brakes: you brake to stop.",
      list(DECEL_PROFILE_LABELS),
      clamp_decel_profile(self._params.get(PARAM_DECEL_PROFILE, return_default=True)),
      button_width=210,
      callback=lambda i: self._params.put(PARAM_DECEL_PROFILE, i),
    )
    self._all_items.append(self._decel_item)

  def _saved_speed_limit_unknown(self) -> int:
    return 1 if self._params.get(NAPParamKeys.SPEED_LIMIT_UNKNOWN, return_default=True) == 1 else 0

  def _speed_limit_map_status(self) -> dict | None:
    if time.monotonic() - self._map_status_read > 0.5:
      self._map_status, self._map_status_read = self._params.get(PARAM_STATUS), time.monotonic()
    return self._map_status

  def _refresh_driving_feel(self):
    """Sync Driving feel controls from params, clamped to valid values."""
    self._max_speed_stepper.set_value(clamp_follow_max_speed(self._params.get(NAPParamKeys.FOLLOW_MAX_SPEED, return_default=True)))
    self._lane_change_delay_stepper.set_value(self._saved_lane_change_delay())
    self._lane_stepper.set_value(clamp_lane_offset_cm(self._params.get(PARAM_LANE_OFFSET_CM, return_default=True)))
    self._gap_stepper.set_value(read_follow_step(self._params))
    self._accel_item.action_item.set_selected_button(
      clamp_accel_profile(self._params.get(PARAM_ACCEL_PROFILE, return_default=True)))
    self._decel_item.action_item.set_selected_button(
      clamp_decel_profile(self._params.get(PARAM_DECEL_PROFILE, return_default=True)))
    self._brake_behavior_item.action_item.set_selected_button(
      clamp_brake_behavior(self._params.get(NAPParamKeys.STEERING_BRAKE_BEHAVIOR, return_default=True)))
    self._regen_alarm_item.action_item.set_selected_button(read_regen_alarm(self._params))
    self._signal_pause_speed_stepper.set_value(
      clamp_signal_pause_speed(self._params.get(NAPParamKeys.SIGNAL_PAUSE_SPEED, return_default=True)))
    self._pause_speed_stepper.set_value(
      clamp_steering_pause_speed(self._params.get(NAPParamKeys.STEERING_PAUSE_SPEED, return_default=True)))
    self._curve_strength_item.action_item.set_selected_button(
      max(0, min(2, self._params.get(NAPParamKeys.CURVE_SPEED_STRENGTH, return_default=True) or 0)))
    self._speed_limit_unknown_item.action_item.set_selected_button(self._saved_speed_limit_unknown())
    self._routine_volume_item.action_item.set_selected_button(
      clamp_routine_volume(self._params.get(NAPParamKeys.ROUTINE_ALERT_VOLUME, return_default=True)))
    self._screen_colors_item.action_item.set_selected_button(
      clamp_screen_colors(self._params.get(NAPParamKeys.SCREEN_COLORS, return_default=True)))
    self._night_dim_item.action_item.set_selected_button(
      clamp_night_dim(self._params.get(NAPParamKeys.SCREEN_NIGHT_DIM, return_default=True)))
    self._theme_item.action_item.set_selected_button(clamp_theme_index(self._params.get(NAPParamKeys.THEME, return_default=True)))
    self._curve_offset_stepper.set_value(self._saved_curve_offset())
    self._speed_limit_offset_stepper.set_value(
      max(-10, min(15, self._params.get(NAPParamKeys.SPEED_LIMIT_OFFSET, return_default=True) or 0)))

  def _saved_curve_offset(self) -> int:
    return max(0, min(30, self._params.get(NAPParamKeys.CURVE_SPEED_OFFSET, return_default=True) or 0))

  def _add_toggle(self, param_key: str, title: str, description: str,
                   enabled: bool | None = None, needs_reboot: bool = False):
    """Helper to add a toggle item and register it for state refresh."""
    kwargs = {}
    if enabled is not None:
      kwargs['enabled'] = enabled

    def on_toggle(state, k=param_key):
      self._params.put_bool(k, state)
      if needs_reboot:
        self._show_reboot_modal()

    item = toggle_item(
      title,
      description=description,
      initial_state=self._params.get_bool(param_key),
      callback=on_toggle,
      **kwargs,
    )
    self._toggle_map[param_key] = item
    self._all_items.append(item)

  def _saved_lane_change_delay(self) -> int:
    return clamp_lane_change_delay(self._params.get(NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY, return_default=True))

  def _on_lane_change_toggle(self, state: bool):
    self._toggle_behind_warning(NAPParamKeys.SIGNAL_LANE_CHANGE, state, LANE_CHANGE_WARNING, LANE_CHANGE_WARNING_WHY)

  def _on_turn_toggle(self, state: bool):
    self._toggle_behind_warning(NAPParamKeys.TURN_STEERING, state, TURN_WARNING, TURN_WARNING_WHY)

  def _on_signal_pause_toggle(self, state: bool):
    self._toggle_behind_warning(NAPParamKeys.SIGNAL_PAUSE, state, SIGNAL_PAUSE_WARNING, SIGNAL_PAUSE_WARNING_WHY)

  def _on_following_gap(self, step: int):
    """Under 2 seconds only after the warning is accepted, once."""
    if step >= shortest_follow_step(self._params.get_bool(PARAM_SHORT_GAP_ACCEPTED)):
      save_follow_step(self._params, step)
      return
    self._gap_stepper.set_value(read_follow_step(self._params))

    def confirm_callback(result: int):
      if result == DialogResult.CONFIRM:
        save_follow_step(self._params, step, accepted=True)
      self._gap_stepper.set_value(read_follow_step(self._params))

    gui_app.push_widget(WarningDialog(SHORT_GAP_WARNING, SHORT_GAP_WARNING_LONG, "Leave as it was", confirm_callback))

  def _on_regen_alarm(self, choice: int):
    """Loudest is one tap. A softer choice only after its warning is accepted."""
    select = self._regen_alarm_item.action_item.set_selected_button
    if choice == REGEN_ALARM_LOUD:
      save_regen_alarm(self._params, choice)
      return
    if choice == read_regen_alarm(self._params):
      return
    select(read_regen_alarm(self._params))

    def confirm_callback(result: int):
      if result == DialogResult.CONFIRM:
        save_regen_alarm(self._params, choice)
      select(read_regen_alarm(self._params))

    gui_app.push_widget(WarningDialog(REGEN_ALARM_WARNINGS[choice], REGEN_ALARM_WARNING_WHY, "Leave as it was", confirm_callback))

  def _stalk_push(self) -> int:
    return read_stalk_push(self._params)

  def _on_stalk_push(self):
    """1 mph and the car's own 5 mph are free to pick. An experimental choice only after its warning is accepted."""
    names = {choice: f"{name}: {what}" for choice, (name, what, _) in STALK_PUSH_TEXT.items()}
    now = self._stalk_push()

    def picked(result: DialogResult):
      choice = next((c for c, name in names.items() if name == dialog.selection), now)
      if result != DialogResult.CONFIRM or choice == now:
        return
      if choice in STALK_PUSH_FREE:
        save_stalk_push(self._params, choice)
        return
      gui_app.push_widget(WarningDialog(stalk_push_warning(choice), STALK_PUSH_WARNING_WHY, "Leave as it was",
                                        lambda answer: save_stalk_push(self._params, choice) if answer == DialogResult.CONFIRM else None))

    dialog = MultiOptionDialog("Full stalk push", list(names.values()), names[now], callback=picked)
    gui_app.push_widget(dialog)

  def _on_diagnostic_toggle(self, state: bool):
    self._toggle_behind_warning(NAPParamKeys.DIAGNOSTIC_COMMANDS, state,
                                DIAGNOSTIC_WARNING, DIAGNOSTIC_WARNING_WHY)

  def _on_steering_stays_on_toggle(self, state: bool):
    self._toggle_behind_warning(NAPParamKeys.STEERING_STAYS_ON, state,
                                STEERING_STAYS_ON_WARNING, STEERING_STAYS_ON_WARNING_WHY)

  def _toggle_behind_warning(self, param: str, state: bool, warning: str, why: str):
    """Off is one tap. On only after the warning is accepted."""
    if not state:
      self._params.put_bool(param, False, block=True)
      return
    self._toggle_map[param].action_item.set_state(False)

    def confirm_callback(result: int):
      if result == DialogResult.CONFIRM:
        self._params.put_bool(param, True, block=True)
      self._refresh_toggles()

    gui_app.push_widget(WarningDialog(warning, why, "Keep it off", confirm_callback))

  # ── Script runner ──

  def _show_script_runner(self, title: str, instructions: str, script_module: str):
    """Launch the script runner as a separate process that takes over the screen."""
    script_path = os.path.join(BASEDIR, "scripts", "nap", "run_script.py")
    log_path = "/tmp/nap_script_runner.log"

    with open(log_path, "w") as log_file:
      subprocess.Popen(
        ["python", script_path, title, script_module, instructions],
        cwd=BASEDIR,
        start_new_session=True,
        stdout=log_file,
        stderr=log_file,
      )

  # ── Action button callbacks ──

  def _on_guided_setup(self):
    gui_app.push_widget(GuidedSetup({
      "backup_epas": self._on_backup_epas,
      "flash_epas": self._on_flash_epas,
      "calibrate_pedal": self._on_calibrate_pedal,
    }))

  def _on_calibrate_pedal(self):
    self._show_script_runner(
      title="Teach the comma pedal",
      instructions=CALIBRATE_PEDAL_INSTRUCTIONS,
      script_module="scripts.nap.calibrate_pedal",
    )

  def _on_flash_epas(self):
    self._show_script_runner(
      title="Update the steering software",
      instructions=FLASH_EPAS_INSTRUCTIONS,
      script_module="scripts.nap.flash_epas",
    )

  def _on_backup_epas(self):
    self._show_script_runner(
      title="Save a copy of the steering software",
      instructions=BACKUP_EPAS_INSTRUCTIONS,
      script_module="scripts.nap.extract_epas",
    )

  def _on_restore_epas(self):
    self._show_script_runner(
      title="Put the original software back",
      instructions=RESTORE_EPAS_INSTRUCTIONS,
      script_module="scripts.nap.restore_epas",
    )

  def _show_reboot_modal(self):
    """Show a modal prompting the user to reboot for the change to take effect."""
    def confirm_callback(result: int):
      if result == DialogResult.CONFIRM:
        self._params.put_bool("DoReboot", True)

    content = "<h1>Reboot Required</h1><br><p>This change requires a reboot to take effect.</p>"
    dlg = ConfirmDialog(content, "Reboot", cancel_text="Ignore", rich=True, callback=confirm_callback)
    gui_app.push_widget(dlg)

  def _on_emergency_disable(self):
    def confirm_callback(result: int):
      if result == DialogResult.CONFIRM:
        self._params.put_bool(NAPParamKeys.PEDAL_ENABLED, False)
        self._params.put_bool(NAPParamKeys.PEDAL_CALIB_DONE, False)
        self._refresh_toggles()

    content = (
      "<h1>Emergency Disable</h1><br>"
      + "<p>This will turn the extra comma pedal box off and forget what it learned. "
      + "You will need to restart the device for changes to take effect.</p>"
    )
    dlg = ConfirmDialog(content, "Disable", rich=True, callback=confirm_callback)
    gui_app.push_widget(dlg)

  def _settings_backup_keys(self):
    return backup_keys(NAPParamKeys, [PARAM_FOLLOW_DISTANCE, PARAM_ACCEL_PROFILE,
                                      PARAM_DECEL_PROFILE, PARAM_LANE_OFFSET_CM])

  def _on_model_status(self):
    content = "<h1>Driving model files</h1><br>" + "".join(f"<p>{line}</p>" for line in model_status())
    gui_app.push_widget(ConfirmDialog(content, "Done", cancel_text="", rich=True))

  def _on_save_settings_backup(self):
    backup = make_backup(self._params, self._settings_backup_keys())
    as_file = f" Also as a file, to copy to a computer: {copy_path()}." if store_copy(self._params, backup) else ""
    content = ("<h1>Settings copy saved</h1><br><p>" + backup_summary(backup) + as_file +
               " Safety acknowledgements, driver monitoring and calibration were not copied.</p>")
    gui_app.push_widget(ConfirmDialog(content, "Done", cancel_text="", rich=True))

  def _on_show_settings_code(self):
    text = share_text(self._params, self._settings_backup_keys(), default_of(self._params))
    gui_app.push_widget(CodePage("My settings", [
      "Scan this with a phone, or take a photo of it. The text holds every setting you changed.",
      "Not in it: driver monitoring, calibration, TUNE, and options with a safety warning. Those are chosen again in person.",
    ], text))

  def _on_restore_settings_backup(self):
    backup, errors, from_file = saved_copy(self._params)
    if backup is None:
      content = "<h1>Nothing to put back</h1><br><p>" + "; ".join(errors) + ".</p>"
      gui_app.push_widget(ConfirmDialog(content, "Done", cancel_text="", rich=True))
      return

    def confirm_callback(result: int):
      if result == DialogResult.CONFIRM:
        if not ui_state.is_offroad():
          # The car started while the dialog was open: restore is parked-only.
          gui_app.push_widget(ConfirmDialog("<h1>Park first</h1><br><p>Settings are only put back "
                                            "while parked.</p>", "Done", cancel_text="", rich=True))
          return
        outcome = apply_backup(self._params, backup, self._settings_backup_keys())
        self._refresh_toggles()
        self._refresh_driving_feel()
        content = (f"<h1>Settings put back</h1><br><p>{len(outcome['applied'])} settings restored, "
                   f"{len(outcome['ignored'])} ignored for safety. Check every option before driving; "
                   "some options need a restart to take effect.</p>")
        gui_app.push_widget(ConfirmDialog(content, "Done", cancel_text="", rich=True))

    content = ("<h1>Put saved settings back?</h1><br><p>" + backup_summary(backup) + (" From the file you put here." if from_file else "") +
               " Experimental options that were on will be on again. Safety acknowledgements, driver monitoring, "
               "calibration and car-type forcing are never restored. Only do this parked, then check every option.</p>")
    gui_app.push_widget(ConfirmDialog(content, "Put back", cancel_text="Keep current settings",
                                      rich=True, callback=confirm_callback))

  def _on_reset_defaults(self):
    def confirm_callback(result: int):
      if result == DialogResult.CONFIRM:
        self._reset_all_to_defaults()
        self._refresh_toggles()

    content = (
      "<h1>Reset to Defaults</h1><br>"
      + "<p>This will reset all steering settings to their factory default values. "
      + "This action cannot be undone.</p>"
    )
    dlg = ConfirmDialog(content, "Reset All", rich=True, callback=confirm_callback)
    gui_app.push_widget(dlg)

  def _reset_all_to_defaults(self):
    """Write default value for each NAP param."""
    force_preap_before = self._params.get_bool(NAPParamKeys.FORCE_PRE_AP)
    for key, default in DEFAULTS.items():
      if isinstance(default, bool):
        self._params.put_bool(key, default)
      elif isinstance(default, (int, float)):
        self._params.put(key, default)
    # NAPForcePreAP is explicit opt-in only (audit S1-1): reset must neither
    # grant it to a car that never confirmed pre-AP nor revoke a confirmed
    # car's opt-in. Restore whatever it was before the wholesale loop.
    self._params.put_bool(NAPParamKeys.FORCE_PRE_AP, force_preap_before)
    # Driving feel params live in this repo, not opendbc DEFAULTS.
    self._params.put(PARAM_FOLLOW_DISTANCE, DEFAULT_FOLLOW_DISTANCE)
    self._params.put(PARAM_ACCEL_PROFILE, DEFAULT_ACCEL_PROFILE)
    self._params.put(PARAM_DECEL_PROFILE, DEFAULT_DECEL_PROFILE)
    self._params.put(PARAM_LANE_OFFSET_CM, DEFAULT_LANE_OFFSET_CM)
    self._refresh_driving_feel()

  # ── Render / lifecycle ──

  def _render(self, rect):
    if ui_state.new_look != self._in_tabs:
      self._use_tabs(ui_state.new_look)
    (self._tabs if self._in_tabs else self._scroller).render(rect)

  def _use_tabs(self, tabs: bool):
    self._in_tabs = tabs
    if tabs:
      self._tabs.show()
    else:
      for item in self._all_items:
        item.set_touch_valid_callback(self._scroller.scroll_panel.is_touch_valid)

  def show_event(self):
    self._scroller.show_event()
    if self._in_tabs:
      self._tabs.show()
    self._refresh_toggles()
    self._refresh_driving_feel()

  def _refresh_toggles(self):
    """Sync all toggle states from params (handles external changes)."""
    for key, item in self._toggle_map.items():
      item.action_item.set_state(self._params.get_bool(key))
