"""NAP settings panel for the comma 4 / mici UI tree.

Mirrors selfdrive/ui/layouts/settings/nap.py for the BigButton/NavScroller
vocabulary used on the comma 4. Phase 1 stub: three controls (pedal
interceptor toggle, radar enabled toggle, flash EPAS button).
Subsequent phases add the rest.
"""
import time

from openpilot.common.params import Params
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigMultiParamToggle, BigMultiToggle, BigParamControl
from openpilot.selfdrive.controls.lib.driving_prefs import (
  ACCEL_PROFILE_LABELS, DECEL_PROFILE_LABELS, PARAM_ACCEL_PROFILE,
  PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM,
  FOLLOW_DISTANCE_MAX, FOLLOW_DISTANCE_SHORTEST, PARAM_SHORT_GAP_ACCEPTED,
  clamp_lane_offset_cm, preap_follow_seconds, read_follow_step, save_follow_step, shortest_follow_step, lane_offset_label,
)
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog, SettingDescriptionDialog
from openpilot.selfdrive.ui.mici.widgets.qr import CodeDialog
from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
from openpilot.common.extra_cameras import check_extra_cameras
from openpilot.selfdrive.ui.mici.layouts.settings.nap_groups import CHANGED, GroupPage, changed_buttons, fill, sort_buttons
from openpilot.selfdrive.ui.mici.layouts.settings.nap_script import launch_script
from openpilot.selfdrive.ui.layouts.settings.nap_content import (
  BACKUP_EPAS_INSTRUCTIONS,
  FLASH_EPAS_INSTRUCTIONS,
  LANE_CHANGE_WARNING,
  LANE_CHANGE_WARNING_WHY,
  CURVE_STRENGTH_LABELS,
  REGEN_ALARM_DESCRIPTION,
  REGEN_ALARM_LABELS_MICI,
  REGEN_ALARM_WARNINGS,
  REGEN_ALARM_WARNING_WHY,
  SHORT_GAP_WARNING,
  SHORT_GAP_WARNING_WHY,
  gap_distance_label,
  CORNER_STEERING_DESCRIPTION,
  CORNER_STEERING_WARNING,
  CORNER_STEERING_WARNING_WHY,
  STOP_AND_GO_DESCRIPTION,
  STOP_AND_GO_WARNING,
  STOP_AND_GO_WARNING_WHY,
  SIGNAL_PAUSE_WARNING,
  SIGNAL_PAUSE_WARNING_WHY,
  STALK_PUSH_TEXT,
  STALK_PUSH_WARNING_WHY,
  STEERING_BRAKE_BEHAVIOR_LABELS,
  STEERING_STAYS_ON_WARNING,
  STEERING_STAYS_ON_WARNING_WHY,
  TURN_WARNING,
  TURN_WARNING_WHY,
  lane_change_delay_label,
  speed_limit_offset_label,
  stalk_push_warning,
  steering_pause_speed_label,
  RESTORE_EPAS_INSTRUCTIONS,
  CALIBRATE_PEDAL_INSTRUCTIONS,
  SETUP_NAME,
)
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import default_of
from openpilot.selfdrive.ui.layouts.settings.nap_setup import GuidedSetup, SetupAdapter
from openpilot.selfdrive.ui.mici.layouts.settings.initial_cruise_speed import SpeedPicker
from openpilot.selfdrive.speedlimit import PARAM_STATUS
from openpilot.selfdrive.ui.lib.speed_limit import can_request_map, map_status_text, request_map
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.lib.alert_volumes import ROUTINE_VOLUMES
from openpilot.selfdrive.ui.lib.calm import LABELS as SCREEN_COLOR_LABELS
from openpilot.selfdrive.ui.lib.model_status import model_status
from openpilot.selfdrive.ui.lib.screen_dim import NIGHT_DIM_LABELS
from openpilot.selfdrive.ui.lib.settings_backup import (
  apply_backup, backup_keys, backup_summary, copy_path, make_backup, saved_copy, share_text, store_copy,
)
from openpilot.selfdrive.ui.lib.theme_path import THEME_LABELS
from opendbc.car.tesla.preap.nap_params import (
  LANE_CHANGE_DELAY_MAX, REGEN_ALARM_LOUD, STALK_PUSH_FREE, SIGNAL_PAUSE_SPEEDS, NAPParamKeys, clamp_follow_max_speed, clamp_signal_pause_speed,
  clamp_lane_change_delay, read_regen_alarm, read_stalk_push, save_regen_alarm, save_stalk_push, clamp_steering_pause_speed,
  follow_max_speed_choices, follow_max_speed_label, follow_max_speed_units,
)


def _reboot_dialog() -> None:
  def confirm():
    Params().put_bool("DoReboot", True)
  icon = gui_app.texture("icons_mici/settings/device/reboot.png", 64, 70)
  gui_app.push_widget(BigConfirmationDialog("slide to\nreboot now", icon, confirm))


def _reboot_on_toggle(_):
  _reboot_dialog()


def _confirm_then_flash(slider_title: str, runner_title: str, instructions: str, module: str):
  """Slide-to-confirm dialog before launching a destructive EPAS script.

  Adds a deliberate gesture before an irreversible firmware operation.
  Read-only operations (extract, calibration, test) skip this.
  """
  def confirm():
    launch_script(runner_title, instructions, module)
  icon = gui_app.texture("icons_mici/buttons/button_circle_red.png", 180, 180)
  gui_app.push_widget(BigConfirmationDialog(slider_title, icon, confirm, red=True))


class FollowMaxSpeedButton(BigButton):
  """Top speed for following: opens the same speed picker as the initial max speed."""
  def __init__(self):
    super().__init__("top speed", " ", description="Following never sets cruise above this.\n" +
                                                   "If cruise is set higher, it is tapped down to it.")
    self._picker = SpeedPicker(self.refresh, self._get_options, self._set_speed)
    self.set_click_callback(lambda: gui_app.push_widget(self._picker))
    self.refresh()

  @staticmethod
  def _saved() -> int:
    return clamp_follow_max_speed(ui_state.params.get(NAPParamKeys.FOLLOW_MAX_SPEED, return_default=True))

  @staticmethod
  def _display() -> list[int]:
    return [follow_max_speed_units(mph, "KPH" if ui_state.is_metric else "MPH") for mph in follow_max_speed_choices()]

  def _get_options(self) -> tuple[list[int], int]:
    choices, saved = follow_max_speed_choices(), self._saved()
    return self._display(), min(range(len(choices)), key=lambda i: abs(choices[i] - saved))

  def _set_speed(self, speed: int):
    ui_state.params.put(NAPParamKeys.FOLLOW_MAX_SPEED, follow_max_speed_choices()[self._display().index(speed)], block=True)

  def refresh(self):
    self.set_value(follow_max_speed_label(self._saved(), ui_state.is_metric))


class WarnedParamControl(BigParamControl):
  """Off is one tap. On only after its warning is accepted."""
  WARNING: tuple[str, str]

  def _handle_mouse_release(self, mouse_pos):
    if self._checked:
      super()._handle_mouse_release(mouse_pos)
    else:
      gui_app.push_widget(RedWarning(self._accept, *self.WARNING))

  def _accept(self):
    self.params.put_bool(self.param, True, block=True)
    self.set_checked(True)


class CornerSteeringControl(WarnedParamControl):
  """Steering makes up for a car that turns more or less than it should. Shown under Developer."""
  WARNING = (CORNER_STEERING_WARNING, CORNER_STEERING_WARNING_WHY)

  def __init__(self):
    super().__init__("corner steering\n(experimental)", NAPParamKeys.CORNER_STEERING, description=CORNER_STEERING_DESCRIPTION)


class StopAndGoControl(WarnedParamControl):
  """Pedal box only: speed control comes back after a stop. Shown under Developer."""
  WARNING = (STOP_AND_GO_WARNING, STOP_AND_GO_WARNING_WHY)

  def __init__(self):
    super().__init__("stop and go\n(experimental)", NAPParamKeys.STOP_AND_GO, description=STOP_AND_GO_DESCRIPTION)


class LaneChangeControl(WarnedParamControl):
  """Lane changes on the turn signal alone."""
  WARNING = (LANE_CHANGE_WARNING, LANE_CHANGE_WARNING_WHY)

  def __init__(self):
    super().__init__("lane change on\nsignal alone", NAPParamKeys.SIGNAL_LANE_CHANGE,
                     description="Off: signal, then push the wheel gently toward the lane.\n" +
                                 "On: at any speed the car also changes lanes by itself after you signal, even for an exit or a turn.\n" +
                                 "A push on the wheel starts it sooner. At the edge of the road it waits for one.\n" +
                                 "Nothing checks your blind spot.")


class TurnControl(WarnedParamControl):
  """Turns steered by the car, experimental."""
  WARNING = (TURN_WARNING, TURN_WARNING_WHY)

  def __init__(self):
    super().__init__("steer turns\n(experimental)", NAPParamKeys.TURN_STEERING,
                     description="Below 20 mph the turn signal then means a turn, not a lane change.\n" +
                                 "Signal, then push the wheel gently toward the turn while moving. Never from a stop.\n" +
                                 "It can run wide or go straight. It never checks for cars, people or lights.\n" +
                                 "Push the wheel or press the brake and you are steering at once.")


class SignalPauseControl(WarnedParamControl):
  """Steering waits while the driver signals and drives slowly."""
  WARNING = (SIGNAL_PAUSE_WARNING, SIGNAL_PAUSE_WARNING_WHY)

  def __init__(self):
    super().__init__("pause steering\nwhile signalling", NAPParamKeys.SIGNAL_PAUSE,
                     description="Off by default. For turning by hand:\nwhile you signal at low speed\nthe car does not steer.\n" +
                                 "Steering returns when the signal\nis off and the wheel is straight.\nNo effect while steer turns is on.")


class SteeringStaysOnControl(WarnedParamControl):
  """Brake drops speed control only; steering stays. On by default."""
  WARNING = (STEERING_STAYS_ON_WARNING, STEERING_STAYS_ON_WARNING_WHY)

  def __init__(self):
    super().__init__("steering\nstays on", NAPParamKeys.STEERING_STAYS_ON,
                     description="On is normal: the brake drops speed control only, steering stays.\n" +
                                 "Off: the brake turns steering and speed control off.\n" +
                                 "Choose keep / pause low / brake off below.\n" +
                                 "Push the stalk away or steer firmly to turn steering off.")


class LaneChangeDelayPicker(SpeedPicker):
  def show_event(self):
    super().show_event()
    self._unit_label.set_text("seconds after the signal")


class SpeedLimitMapButton(BigButton):
  """The speed limit map on the comma. A tap gets it now, also over a phone's hotspot."""
  def __init__(self, params: Params):
    super().__init__("speed limit map", " ", description="Speed limits around you, up to\n10 MB. Comes by itself, also over\na phone's hotspot. " +
                                                          "Outside the US,\na whole state, while parked.\nMap data: OpenStreetMap contributors")
    self._params = params
    self._status: dict | None = None
    self._read_at = 0.0
    self.set_click_callback(lambda: request_map(self._params))
    self.set_enabled(lambda: can_request_map(self._status, ui_state.started))

  def _update_state(self):
    super()._update_state()
    if time.monotonic() - self._read_at > 0.5:
      self._status, self._read_at = self._params.get(PARAM_STATUS), time.monotonic()
      self.set_value(map_status_text(self._status, ui_state.map_wanted, ui_state.started, small=True))


class LaneChangeDelayButton(BigButton):
  """Wait between the turn signal and a lane change by itself, in tenths of a second."""
  def __init__(self):
    super().__init__("wait after signal", " ", description="How long the signal is on before the car changes lanes by itself.\n" +
                                                           "Turn the signal off within that time to cancel. At 0 there is no time to.\n" +
                                                           "Light taps flash about 2 seconds. For a longer wait, use the full lever.")
    self._picker = LaneChangeDelayPicker(self.refresh, self._get_options, self._set_delay)
    self.set_click_callback(lambda: gui_app.push_widget(self._picker))
    self.refresh()

  @staticmethod
  def _saved() -> int:
    return clamp_lane_change_delay(ui_state.params.get(NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY, return_default=True))

  def _get_options(self) -> tuple[list[float], int]:
    return [tenths / 10 for tenths in range(LANE_CHANGE_DELAY_MAX + 1)], self._saved()

  def _set_delay(self, seconds: float):
    ui_state.params.put(NAPParamKeys.SIGNAL_LANE_CHANGE_DELAY, round(seconds * 10), block=True)

  def refresh(self):
    self.set_value(lane_change_delay_label(self._saved()))


class RegenAlarmPage(NavScroller):
  """The four sounds side by side, so that going back to the loudest never passes a warning."""
  def __init__(self, on_select):
    super().__init__()
    check, now = gui_app.texture("icons_mici/settings/device/up_to_date.png", 64, 64), read_regen_alarm(ui_state.params)
    for choice, label in enumerate(REGEN_ALARM_LABELS_MICI):
      button = BigButton(label, "", check if choice == now else None)
      button.set_click_callback(lambda choice=choice: self.dismiss(lambda: on_select(choice)))
      self._scroller.add_widgets([button])


class RegenAlarmButton(BigButton):
  """What is heard when regen won't be enough. A softer sound only after its warning is accepted."""
  def __init__(self):
    super().__init__("when regen\nisn't enough", " ", description=REGEN_ALARM_DESCRIPTION)
    self.set_click_callback(lambda: gui_app.push_widget(RegenAlarmPage(self._select)))
    self.refresh()

  def refresh(self):
    self.set_value(REGEN_ALARM_LABELS_MICI[read_regen_alarm(ui_state.params)])

  def _select(self, choice: int):
    if choice == REGEN_ALARM_LOUD:
      self._save(choice)
    elif choice != read_regen_alarm(ui_state.params):
      gui_app.push_widget(RedWarning(lambda: self._save(choice), REGEN_ALARM_WARNINGS[choice], REGEN_ALARM_WARNING_WHY))

  def _save(self, choice: int):
    save_regen_alarm(ui_state.params, choice)
    self.refresh()


class FollowingGapPage(NavScroller):
  """The gaps side by side, the longest first, so that no tap goes from the longest to the shortest."""
  def __init__(self, on_select):
    super().__init__()
    check, now = gui_app.texture("icons_mici/settings/device/up_to_date.png", 64, 64), read_follow_step(ui_state.params)
    for step in range(FOLLOW_DISTANCE_MAX, FOLLOW_DISTANCE_SHORTEST - 1, -1):
      seconds = preap_follow_seconds(step)
      button = BigButton(f"{seconds:.1f} s", gap_distance_label(seconds, ui_state.is_metric), check if step == now else None)
      button.set_click_callback(lambda step=step: self.dismiss(lambda: on_select(step)))
      self._scroller.add_widgets([button])


class FollowingGapButton(BigButton):
  """The time to the car in front. Under 2 seconds only after the warning is accepted, once."""
  def __init__(self):
    super().__init__("following gap", " ", description="Under 2 seconds you accept a safety\nwarning first. Regen only, you brake.")
    self.set_click_callback(lambda: gui_app.push_widget(FollowingGapPage(self._select)))
    self.refresh()

  def refresh(self):
    self.set_value(f"{preap_follow_seconds(read_follow_step(ui_state.params)):.1f} s")

  def _select(self, step: int):
    if step >= shortest_follow_step(ui_state.params.get_bool(PARAM_SHORT_GAP_ACCEPTED)):
      self._save(step)
    else:
      gui_app.push_widget(RedWarning(lambda: self._save(step, accepted=True), SHORT_GAP_WARNING, SHORT_GAP_WARNING_WHY))

  def _save(self, step: int, accepted: bool = False):
    save_follow_step(ui_state.params, step, accepted)
    self.refresh()


class StalkPushPage(NavScroller):
  """The choices side by side. The experimental ones come with their warning."""
  def __init__(self, on_select):
    super().__init__()
    check, now = gui_app.texture("icons_mici/settings/device/up_to_date.png", 64, 64), read_stalk_push(ui_state.params)
    for choice, (name, what, _) in STALK_PUSH_TEXT.items():
      button = BigButton(name.lower(), what, check if choice == now else None)
      button.set_click_callback(lambda choice=choice: self.dismiss(lambda: on_select(choice)))
      self._scroller.add_widgets([button])


class StalkPushButton(BigButton):
  """What a full push of the cruise stalk does."""
  def __init__(self):
    super().__init__("full\nstalk push", " ", description="Counts from the next time you turn the car on.\nThe car jumps to the next 5 by itself,\n" +
                                                         "the comma takes that back.\nHold a small click to change more.")
    self.set_click_callback(lambda: gui_app.push_widget(StalkPushPage(self._select)))
    self.refresh()

  def refresh(self):
    self.set_value(STALK_PUSH_TEXT[read_stalk_push(ui_state.params)][0].lower())

  def _select(self, choice: int):
    if choice in STALK_PUSH_FREE:
      self._save(choice)
    elif choice != read_stalk_push(ui_state.params):
      gui_app.push_widget(RedWarning(lambda: self._save(choice), stalk_push_warning(choice), STALK_PUSH_WARNING_WHY))

  def _save(self, choice: int):
    save_stalk_push(ui_state.params, choice)
    self.refresh()


class NAPLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._setup = SetupAdapter()
    # NAPForcePreAP is explicit opt-in only (audit S1-1): guided setup writes
    # it after the driver confirms a pre-AP car. Opening this panel must not.

    # EPAS is gated on live Park/zero-speed state, not offroad: the ECU
    # only answers when the car is on. The script rechecks direct CAN.

    guided_btn = BigButton(SETUP_NAME.lower(), "then first drive")
    guided_btn.set_click_callback(lambda: gui_app.push_widget(GuidedSetup({
      "backup_epas": lambda: launch_script("Save a copy of the steering software", BACKUP_EPAS_INSTRUCTIONS, "scripts.nap.extract_epas"),
      "flash_epas": lambda: _confirm_then_flash("slide to\nupdate steering", "Update the steering software", FLASH_EPAS_INSTRUCTIONS, "scripts.nap.flash_epas"),
      "calibrate_pedal": lambda: launch_script("Teach the comma pedal", CALIBRATE_PEDAL_INSTRUCTIONS, "scripts.nap.calibrate_pedal"),
    })))

    # ── Advanced ─────────────────────────────────────
    backup_epas_btn = BigButton("save steering copy", "changes nothing")
    backup_epas_btn.set_click_callback(
      lambda: launch_script("Save a copy of the steering software", BACKUP_EPAS_INSTRUCTIONS,
                            "scripts.nap.extract_epas",
                            ))
    backup_epas_btn.set_enabled(self._setup.epas_ready)

    flash_epas_btn = BigButton("update steering", "software")
    flash_epas_btn.set_click_callback(
      lambda: _confirm_then_flash(
        "slide to\nupdate steering",
        "Update the steering software", FLASH_EPAS_INSTRUCTIONS, "scripts.nap.flash_epas",
      ))
    flash_epas_btn.set_enabled(self._setup.epas_ready)

    restore_epas_btn = BigButton("undo steering", "put original back")
    restore_epas_btn.set_click_callback(
      lambda: _confirm_then_flash(
        "slide to\nundo steering",
        "Put the original software back", RESTORE_EPAS_INSTRUCTIONS, "scripts.nap.restore_epas",
      ))
    restore_epas_btn.set_enabled(self._setup.epas_ready)

    def _extra_cameras():
      result = check_extra_cameras()
      gui_app.push_widget(BigDialog("extra cameras", f"{result.title}. {result.body}\n{result.detail}"))

    def _emergency_disable():
      def confirm():
        self._params.put_bool(NAPParamKeys.PEDAL_ENABLED, False)
        self._params.put_bool(NAPParamKeys.PEDAL_CALIB_DONE, False)
        _reboot_dialog()
      icon = gui_app.texture("icons_mici/buttons/button_circle_red.png", 180, 180)
      gui_app.push_widget(BigConfirmationDialog("slide to\nturn pedal box off", icon, confirm, red=True))

    emergency_btn = BigButton("emergency disable", "turn pedal box off")
    emergency_btn.set_click_callback(_emergency_disable)

    extra_cameras_btn = BigButton("extra cameras", "check backup / mirror")
    extra_cameras_btn.set_click_callback(_extra_cameras)

    # ── Speed / Driving feel (parity with tici Steering panel) ──
    # Same params/defaults as the 3X; tap a multi button to cycle.
    follow_btn = BigParamControl("follow the car\nin front", NAPParamKeys.FOLLOW_LEAD_ENABLED,
                                 toggle_callback=_reboot_on_toggle)

    self._max_speed_btn = FollowMaxSpeedButton()
    self._lane_change_btn = LaneChangeControl()
    self._lane_change_delay_btn = LaneChangeDelayButton()
    self._turn_btn = TurnControl()
    self._signal_pause_btn = SignalPauseControl()
    signal_pause_labels = [steering_pause_speed_label(v, ui_state.is_metric) for v in SIGNAL_PAUSE_SPEEDS]
    signal_pause_speed_btn = BigMultiToggle("signalling\npause below", signal_pause_labels,
                                            select_callback=lambda label: self._params.put(
                                              NAPParamKeys.SIGNAL_PAUSE_SPEED, SIGNAL_PAUSE_SPEEDS[signal_pause_labels.index(label)]))
    signal_pause_speed_btn.set_value(steering_pause_speed_label(
      clamp_signal_pause_speed(self._params.get(NAPParamKeys.SIGNAL_PAUSE_SPEED, return_default=True)), ui_state.is_metric))
    self._steering_stays_on_btn = SteeringStaysOnControl()
    brake_behavior_btn = BigMultiParamToggle("when you brake", NAPParamKeys.STEERING_BRAKE_BEHAVIOR,
                                             list(STEERING_BRAKE_BEHAVIOR_LABELS))
    pause_values = [5, 10, 15, 20, 25, 30, 35]
    pause_labels = [steering_pause_speed_label(v, ui_state.is_metric) for v in pause_values]
    pause_btn = BigMultiToggle("pause below", pause_labels,
                               select_callback=lambda label: self._params.put(
                                 NAPParamKeys.STEERING_PAUSE_SPEED, pause_values[pause_labels.index(label)]))
    pause_btn.set_value(steering_pause_speed_label(
      clamp_steering_pause_speed(self._params.get(NAPParamKeys.STEERING_PAUSE_SPEED, return_default=True)),
      ui_state.is_metric))

    # Curve speed / speed limit / conditional experimental: off by
    # default, never above the driver's set maximum, regen-only
    # slowing on stalk following (no brake promise).
    curve_btn = BigParamControl("curve speed", NAPParamKeys.CURVE_SPEED,
                                description="Off by default. Slows before sharp curves\nthe camera sees, and with speed limit\nassist on also those on the map.\n" +
                                            "Cruise taps and regen only - cannot\nuse the brakes. Never above your\nset maximum.")
    curve_strength_btn = BigMultiParamToggle("curve strength", NAPParamKeys.CURVE_SPEED_STRENGTH,
                                             list(CURVE_STRENGTH_LABELS))
    curve_offsets = {f"+{v}%": v for v in range(0, 35, 5)}
    curve_offset_btn = BigMultiToggle("curve speed offset", list(curve_offsets),
                                      select_callback=lambda label: self._params.put(NAPParamKeys.CURVE_SPEED_OFFSET, curve_offsets[label]),
                                      description="Faster through curves on the map. Past\n+10% with standard, or any with gentle,\nthe car can run wide on a flat road.\n" +
                                                  "Needs curve speed and\nspeed limit assist.")
    _curve_offset_now = self._params.get(NAPParamKeys.CURVE_SPEED_OFFSET, return_default=True) or 0
    curve_offset_btn.set_value(min(curve_offsets, key=lambda label: abs(curve_offsets[label] - _curve_offset_now)))
    speed_limit_btn = BigParamControl("speed limit assist", NAPParamKeys.SPEED_LIMIT_ASSIST,
                                      description="Off by default. Follows the road's\nspeed limit plus offset, from a map on\nthe comma. Never above your set\n" +
                                                  "maximum. Slows before a lower one.\nWrong limit? Correct it in the quick\ncontrols. Regen only - cannot brake.")
    offset_values = [-10, -5, 0, 5, 10, 15]
    offset_labels = [speed_limit_offset_label(v, ui_state.is_metric) for v in offset_values]
    offset_btn = BigMultiToggle("speed limit offset", offset_labels,
                                select_callback=lambda label: self._params.put(
                                  NAPParamKeys.SPEED_LIMIT_OFFSET, offset_values[offset_labels.index(label)]))
    _offset_now = max(-10, min(15, self._params.get(NAPParamKeys.SPEED_LIMIT_OFFSET, return_default=True) or 0))
    offset_btn.set_value(speed_limit_offset_label(min(offset_values, key=lambda v: abs(v - _offset_now)),
                                                  ui_state.is_metric))
    cond_exp_btn = BigParamControl("conditional\nexperimental", NAPParamKeys.CONDITIONAL_EXPERIMENTAL,
                                   description="Off by default. Calm speed control,\nexperimental model speed only for\n" +
                                               "the triggers below. Never above\nyour set maximum. Stop trigger needs\n" +
                                               "pedal box or iBooster; stock vacuum\nbooster gets no stopping promise.")
    cond_curve_btn = BigParamControl("experimental\non curves", NAPParamKeys.COND_EXP_CURVE,
                                     description="Only counts while conditional\nexperimental is on.")
    cond_lead_btn = BigParamControl("experimental with\ncar in front", NAPParamKeys.COND_EXP_LEAD,
                                    description="Only counts while conditional\nexperimental is on.")
    cond_stop_btn = BigParamControl("experimental at\nstop signs/lights", NAPParamKeys.COND_EXP_STOP,
                                    description="Only counts while conditional\nexperimental is on, and only with\n" +
                                                "pedal box or iBooster. Stock vacuum\nbooster: no effect, you brake.")

    lane_values = list(range(-60, 61, 10))
    lane_btn = BigMultiToggle("lane position", [lane_offset_label(v) for v in lane_values],
                              select_callback=lambda label: self._params.put(
                                PARAM_LANE_OFFSET_CM, lane_values[[lane_offset_label(v) for v in lane_values].index(label)]))
    lane_btn.set_value(lane_offset_label(clamp_lane_offset_cm(
      self._params.get(PARAM_LANE_OFFSET_CM, return_default=True))))

    gap_btn = FollowingGapButton()

    accel_btn = BigMultiParamToggle("acceleration", PARAM_ACCEL_PROFILE, list(ACCEL_PROFILE_LABELS))
    decel_btn = BigMultiParamToggle("braking feel", PARAM_DECEL_PROFILE, list(DECEL_PROFILE_LABELS))

    # Off until switched on. The panda learns about them when the car is turned on.
    wipers_btn = BigParamControl("automatic\nwipers", NAPParamKeys.AUTO_WIPERS,
                                 description="Wipes once when the camera sees enough water on the glass.\n" +
                                             "Can be late in drizzle, very heavy rain and at night.\n" +
                                             "Wipe once yourself and it keeps going.\n" +
                                             "New: not yet proven on a car. Starts the next time you turn the car on.")
    beams_btn = BigParamControl("dip high beams\nfor other cars", NAPParamKeys.AUTO_BEAMS,
                                description="Push the lever away for high beams as usual.\n" +
                                            "The comma asks for low ones while it sees another car.\n" +
                                            "It can miss a car: stay ready to pull the lever.\n" +
                                            "New: not yet proven on a car. Starts the next time you turn the car on.")

    def _backup_keys():
      return backup_keys(NAPParamKeys, [PARAM_FOLLOW_DISTANCE, PARAM_ACCEL_PROFILE,
                                        PARAM_DECEL_PROFILE, PARAM_LANE_OFFSET_CM])

    def _save_settings():
      backup = make_backup(self._params, _backup_keys())
      as_file = f"\nAlso as a file: {copy_path()}" if store_copy(self._params, backup) else ""
      gui_app.push_widget(BigDialog("settings copy saved",
                                    backup_summary(backup) + as_file + "\nSafety warnings, driver monitoring\nand calibration were not copied.\nExperimental, not device-tested."))

    def _restore_settings():
      backup, errors, _ = saved_copy(self._params)
      if backup is None:
        gui_app.push_widget(BigDialog("nothing to put back", "; ".join(errors) + "."))
        return
      if not ui_state.is_offroad():
        gui_app.push_widget(BigDialog("park first", "Settings are only put back\nwhile parked."))
        return
      def confirm():
        if not ui_state.is_offroad():
          # The car started while the dialog was open: parked-only restore.
          gui_app.push_widget(BigDialog("park first", "Settings are only put back\nwhile parked."))
          return
        outcome = apply_backup(self._params, backup, _backup_keys())
        gui_app.push_widget(BigDialog("settings put back",
                                      f"{len(outcome['applied'])} restored, {len(outcome['ignored'])} ignored for safety.\n"
                                      "Check every option before driving.\nSome need a restart."))
      icon = gui_app.texture("icons_mici/buttons/button_circle_red.png", 180, 180)
      gui_app.push_widget(BigConfirmationDialog("slide to put\nsettings back", icon, confirm, red=True))

    def _show_code():
      gui_app.push_widget(CodeDialog("my settings", "scan with a phone", share_text(self._params, _backup_keys(), default_of(self._params))))

    lead_chime_btn = BigParamControl("car ahead\nmoved chime", NAPParamKeys.LEAD_DEPARTED_ALERT,
                                     description="Off by default. Experimental.\nStanding behind a car, engaged:\na soft chime when it drives off.\n" +
                                                 "Your car does nothing by itself.\nLook, then go. It can be late\nor stay silent.")
    light_chime_btn = BigParamControl("check the\nlight chime", NAPParamKeys.GREEN_LIGHT_ALERT,
                                      description="Off by default. Experimental.\nStanding still, engaged: a chime\nwhen the wait may be over.\n" +
                                                  "It does not see the color of the\nlight and can be wrong. Look.\nYour car does nothing by itself.")
    routine_volume_btn = BigMultiParamToggle("volume of\nroutine sounds", NAPParamKeys.ROUTINE_ALERT_VOLUME,
                                             [f"{v:.0%}" for v in ROUTINE_VOLUMES],
                                             description="Only the engage sound and the\ntwo chimes. Every other sound\nkeeps its volume.")
    screen_colors_btn = BigMultiParamToggle("screen\ncolors", NAPParamKeys.SCREEN_COLORS, [label.lower() for label in SCREEN_COLOR_LABELS],
                                            description="Calm: softer path, lines and\nnumbers, more so at night, so you\nsee more of the camera picture.\n" +
                                                        "Bright: the strong colors from before.\nWarnings that need you always come\nat full strength.")
    night_dim_btn = BigMultiParamToggle("screen\nat night", NAPParamKeys.SCREEN_NIGHT_DIM, [label.lower() for label in NIGHT_DIM_LABELS],
                                        description="Darker than normal when it is\ndark outside. Normal while an alert\nshows. Daylight does not change.")
    theme_btn = BigMultiParamToggle("driving path\ncolor", NAPParamKeys.THEME, [label.lower() for label in THEME_LABELS],
                                    description="Only the path on the driving\nscreen changes. The normal path\nturns from green to red as the car\n" +
                                                "slows, a fixed color hides that.\nRainbow path wins over this.")
    rainbow_btn = BigParamControl("rainbow path", NAPParamKeys.RAINBOW_PATH,
                                  description="Experimental, not device-tested.\nDisplay only: fixed rainbow path\ninstead of green. No change to\nsteering or speed. Warnings keep\ntheir normal colors. Note: the\nnormal path turns green to red\nas the car slows; rainbow hides\nthat cue. Off by default.")
    quick_btn = BigParamControl("quick controls\nbeside the road", NAPParamKeys.QUICK_CONTROLS,
                                description="Off by default. On the driving\nscreen, swipe right: big keys for\nfollowing distance, lane position\nand more. " +
                                            "They change the same\nsettings as here. An alert, or 5 seconds\nwithout a touch, brings the road back.")
    model_status_btn = BigButton("driving\nmodel files", "check")
    model_status_btn.set_click_callback(lambda: gui_app.push_widget(SettingDescriptionDialog("driving model files", "\n".join(model_status()))))
    save_settings_btn = BigButton("save settings copy", "experimental")
    save_settings_btn.set_click_callback(_save_settings)
    restore_settings_btn = BigButton("put settings back", "parked only")
    restore_settings_btn.set_click_callback(_restore_settings)
    code_btn = BigButton("show settings as a code", "for a phone")
    code_btn.set_click_callback(_show_code)

    self._first = [
      guided_btn,
      BigParamControl("new menus", NAPParamKeys.NEW_MENUS,
                      description="On by default. All settings in\neight groups, what people change\nmost first. Off: the old pages.\n" +
                                  "The settings and their warnings are\nthe same in both."),
      BigParamControl("settings\nin groups", NAPParamKeys.NEW_LOOK, toggle_callback=self._use_groups,
                      description="Off by default. Speed, steering,\nscreen and sound, car and setup, and\nwhat you changed, instead of one\nlong row."),
    ]
    self._last = [emergency_btn]
    self._buttons = [
      follow_btn,
      self._max_speed_btn,
      BigParamControl("say what\nis on", NAPParamKeys.STATUS_LINE,
                      description="Off by default. One line on the\ndriving screen: is it steering, is it\nfollowing (WAITS: it comes back by\nitself), and the real gap to the car\n" +
                                  "ahead beside the one you chose. The\nreal gap moves a little around it.\nText only."),
      BigParamControl("show your\nspeed", NAPParamKeys.OWN_SPEED,
                      description="Off by default. The car's speed in the\nupper right corner of the driving\nscreen. An alert comes instead of it."),
      BigParamControl("how long you've\nbeen standing", NAPParamKeys.STANDSTILL_TIMER,
                      description="Off by default. After 3 seconds at a\nstop: minutes and seconds in the upper\nright corner. A display only."),
      BigParamControl("say why it's\nslower than max", NAPParamKeys.WHY_SLOWER,
                      description="Off by default. MAX comes up for a\nmoment with the word: traffic, curve,\nlimit or stop, whichever holds the car\nback. Text only, the speed stays the same."),
      BigParamControl("say what a\nstalk pull did", NAPParamKeys.PULL_ANSWER,
                      description="Off by default. When a double pull\ngives steering alone, the screen says\nwhy. After \"openpilot Unavailable\" you\njust pull again, without pushing\nthe stalk away first."),
      StalkPushButton(),
      RegenAlarmButton(),
      self._lane_change_btn,
      self._lane_change_delay_btn,
      self._turn_btn,
      self._signal_pause_btn,
      signal_pause_speed_btn,
      BigParamControl("warn when the car\nisn't steering", NAPParamKeys.STEER_CHECK,
                      description="Off by default. Experimental.\nThe car's steering can stop obeying\nwithout telling the comma. With this\non, " +
                                  "you hear \"take control\" when the\nwheel doesn't go where it was sent."),
      self._steering_stays_on_btn,
      brake_behavior_btn,
      pause_btn,
      curve_btn,
      curve_strength_btn,
      curve_offset_btn,
      speed_limit_btn,
      offset_btn,
      BigMultiParamToggle("if the limit\nisn't known", NAPParamKeys.SPEED_LIMIT_UNKNOWN, ["hold last limit", "go to my max"],
                          description="Hold: never speeds up by itself. To go\nfaster, tap the stalk up, or press the\naccelerator to the speed you want and let go.\n" +
                                      "Max: climbs back to your set maximum,\nalso on a small street."),
      SpeedLimitMapButton(self._params),
      BigParamControl("stop signs\non the map", NAPParamKeys.MAP_STOP_SIGNS,
                      description="Off by default. Slows to about 18 mph for\nstop signs on the map, also where the\ncamera hasn't seen them. You brake.\n" +
                                  "The map can be wrong. It doesn't know\na light's color, so no slowing for those."),
      cond_exp_btn,
      cond_curve_btn,
      cond_lead_btn,
      cond_stop_btn,
      lane_btn,
      gap_btn,
      accel_btn,
      decel_btn,
      wipers_btn,
      beams_btn,
      rainbow_btn,
      lead_chime_btn,
      light_chime_btn,
      routine_volume_btn,
      screen_colors_btn,
      night_dim_btn,
      quick_btn,
      theme_btn,
      model_status_btn,
      save_settings_btn,
      restore_settings_btn,
      code_btn,
      backup_epas_btn,
      flash_epas_btn,
      restore_epas_btn,
      extra_cameras_btn,
    ]
    self._group_buttons = {name: self._group_button(name) for name in (*sort_buttons([]), CHANGED)}
    self._in_groups = self._want_groups = self._params.get_bool(NAPParamKeys.NEW_LOOK)
    self._lay_out()

  def all_buttons(self) -> list:
    return [*self._first, *self._buttons, *self._last]

  def _use_groups(self, on: bool) -> None:
    self._want_groups = on  # laid out before the next frame, not while the row passes on the tap

  def _group_button(self, name: str) -> BigButton:
    button = BigButton(name.lower(), " ")
    button.set_click_callback(lambda: gui_app.push_widget(GroupPage(self._in_group(name))))
    return button

  def _in_group(self, name: str) -> list:
    return changed_buttons(self._buttons, self._params) if name == CHANGED else sort_buttons(self._buttons)[name]

  def _count(self) -> None:
    for name, button in self._group_buttons.items():
      count = len(self._in_group(name))
      button.set_value("1 setting" if count == 1 else f"{count} settings")
    self._group_buttons[CHANGED].set_enabled(bool(self._in_group(CHANGED)))

  def _lay_out(self) -> None:
    fill(self._scroller, [*self._first, *(self._group_buttons.values() if self._in_groups else self._buttons), *self._last])
    self._count()

  def show_event(self):
    if self._want_groups or self._in_groups:  # a button may still belong to a group's page
      self._lay_out()
    super().show_event()

  def _update_state(self):
    super()._update_state()
    if self._want_groups != self._in_groups:
      self._in_groups = self._want_groups
      self._lay_out()
