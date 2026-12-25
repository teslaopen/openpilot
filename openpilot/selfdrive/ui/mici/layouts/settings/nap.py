"""NAP settings panel for the comma 4 / mici UI tree.

Mirrors selfdrive/ui/layouts/settings/nap.py for the BigButton/NavScroller
vocabulary used on the comma 4. Phase 1 stub: three controls (pedal
interceptor toggle, radar enabled toggle, flash EPAS button).
Subsequent phases add the rest.
"""
import time

from openpilot.common.params import Params
from openpilot.common.basedir import BASEDIR
from openpilot.selfdrive.ui.lib.model_status import model_status_text
import raylib_nb as rl
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.widgets.label import UnifiedLabel
from openpilot.system.ui.widgets.slider import LargerSlider
from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigMultiParamToggle, BigMultiToggle, BigParamControl
from openpilot.selfdrive.controls.lib.driving_prefs import (
  ACCEL_PROFILE_LABELS, DECEL_PROFILE_LABELS, PARAM_ACCEL_PROFILE,
  PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM,
  FOLLOW_DISTANCE_MAX, FOLLOW_DISTANCE_MIN,
  clamp_follow_distance, clamp_lane_offset_cm, preap_follow_seconds, lane_offset_label,
)
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog, BigDialogBase
from openpilot.common.extra_cameras import check_extra_cameras
from openpilot.selfdrive.ui.mici.layouts.settings.nap_script import launch_script
from openpilot.selfdrive.ui.layouts.settings.nap_content import (
  BACKUP_EPAS_INSTRUCTIONS,
  FLASH_EPAS_INSTRUCTIONS,
  LANE_CHANGE_WARNING,
  LANE_CHANGE_WARNING_WHY,
  CURVE_STRENGTH_LABELS,
  REGEN_ALARM_DESCRIPTION,
  REGEN_ALARM_LABELS_MICI,
  REGEN_ALARM_NO_SOUND_WARNING,
  STEERING_BRAKE_BEHAVIOR_LABELS,
  STEERING_STAYS_ON_WARNING,
  STEERING_STAYS_ON_WARNING_WHY,
  TURN_WARNING,
  TURN_WARNING_WHY,
  lane_change_delay_label,
  speed_limit_offset_label,
  steering_pause_speed_label,
  RESTORE_EPAS_INSTRUCTIONS,
  CALIBRATE_PEDAL_INSTRUCTIONS,
  SETUP_NAME,
)
from openpilot.selfdrive.ui.layouts.settings.nap_setup import GuidedSetup, SetupAdapter
from openpilot.selfdrive.ui.mici.layouts.settings.initial_cruise_speed import SpeedPicker
from openpilot.selfdrive.speedlimit import PARAM_STATUS
from openpilot.selfdrive.ui.lib.speed_limit import can_request_map, map_status_text, request_map
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.lib.settings_backup import (
  BACKUP_PARAM, apply_backup, backup_keys, backup_summary, backup_to_text, make_backup, parse_backup,
)
from opendbc.car.tesla.preap.nap_params import (LANE_CHANGE_DELAY_MAX, REGEN_ALARM_NO_SOUND, NAPParamKeys, clamp_brake_behavior, clamp_follow_max_speed,
                                                clamp_lane_change_delay, clamp_regen_alarm, clamp_steering_pause_speed, follow_max_speed_choices,
                                                follow_max_speed_label, follow_max_speed_units)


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


class RedWarning(BigDialogBase):
  """Red page with a warning. Sliding accepts it, swiping down does not."""
  RED = rl.Color(190, 0, 16, 255)

  def __init__(self, accept, warning: str = LANE_CHANGE_WARNING, why: str = LANE_CHANGE_WARNING_WHY):
    super().__init__()
    self._warning = self._child(UnifiedLabel(warning, font_size=38, font_weight=FontWeight.BOLD, text_color=rl.WHITE,
                                              line_height=0.9, elide=False))
    self._why = self._child(UnifiedLabel(why, font_size=24, font_weight=FontWeight.MEDIUM, text_color=rl.WHITE))
    self._slider = self._child(LargerSlider("slide to accept", lambda: self.dismiss(accept), green=False))
    self._slider.set_enabled(lambda: self.enabled and not self.is_dismissing)

  def _update_state(self):
    super()._update_state()
    if self.is_dismissing and not self._slider.confirmed:
      self._slider.reset()

  def _render(self, _):
    x, y, w, h = self._rect.x, self._rect.y, self._rect.width, self._rect.height
    rl.draw_rectangle_rec(self._rect, self.RED)
    self._warning.render(rl.Rectangle(x + 20, y + 12, w - 40, 82))
    self._why.render(rl.Rectangle(x + 20, y + 93, w - 40, 28))
    slider = self._slider.rect
    self._slider.render(rl.Rectangle(x + (w - slider.width) / 2, y + h - slider.height - 2, slider.width, slider.height))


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


class LaneChangeControl(WarnedParamControl):
  """Lane changes on the turn signal alone."""
  WARNING = (LANE_CHANGE_WARNING, LANE_CHANGE_WARNING_WHY)

  def __init__(self):
    super().__init__("lane change on\nsignal alone", NAPParamKeys.SIGNAL_LANE_CHANGE,
                     description="Off: signal, then push the wheel gently toward the lane.\n" +
                                 "On: at any speed the car also changes lanes by itself after you signal, even for an exit or a turn.\n" +
                                 "A push on the wheel starts it sooner.\n" +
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
  """Which state's speed limit map is on the comma. A tap gets it now, also over a phone's hotspot."""
  def __init__(self, params: Params):
    super().__init__("speed limit map", " ", description="Speed limits for the state you last\ndrove in, 20 MB to 1.2 GB. Comes by\nitself while parked on Wi-Fi. " +
                                                          "Tap to\nuse a phone's hotspot.\nMap data: OpenStreetMap contributors")
    self._params = params
    self._status: dict | None = None
    self._read_at = 0.0
    self.set_click_callback(lambda: request_map(self._params))
    self.set_enabled(lambda: can_request_map(self._status, ui_state.started))

  def _update_state(self):
    super()._update_state()
    if time.monotonic() - self._read_at > 0.5:
      self._status, self._read_at = self._params.get(PARAM_STATUS), time.monotonic()
      self.set_value(map_status_text(self._status, ui_state.speed_limit_assist, ui_state.started, small=True))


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


class RegenAlarmButton(BigMultiParamToggle):
  """What is heard when regen won't be enough."""
  def __init__(self):
    super().__init__("when regen\nisn't enough", NAPParamKeys.REGEN_ALARM, list(REGEN_ALARM_LABELS_MICI), description=REGEN_ALARM_DESCRIPTION)

  def _load_value(self):
    self.set_value(self._options[clamp_regen_alarm(self._params.get(self._param, return_default=True))])

  def _handle_mouse_release(self, mouse_pos: MousePos):
    super()._handle_mouse_release(mouse_pos)
    if self._options.index(self.value) == REGEN_ALARM_NO_SOUND:
      gui_app.push_widget(BigDialog("no sound", REGEN_ALARM_NO_SOUND_WARNING))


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
                                description="Off by default. Slows before sharp curves\nthe camera model sees ahead.\n" +
                                            "Cruise taps and regen only - cannot\nuse the brakes. Never above your\nset maximum.")
    curve_strength_btn = BigMultiParamToggle("curve strength", NAPParamKeys.CURVE_SPEED_STRENGTH,
                                             list(CURVE_STRENGTH_LABELS))
    speed_limit_btn = BigParamControl("speed limit assist", NAPParamKeys.SPEED_LIMIT_ASSIST,
                                      description="Off by default. Follows the road's\nspeed limit plus offset, from a map on\nthe comma. Never above your set\n" +
                                                  "maximum. Limits can be wrong.\nRegen only - cannot brake.")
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

    gap_values = list(range(FOLLOW_DISTANCE_MIN, FOLLOW_DISTANCE_MAX + 1))
    gap_btn = BigMultiToggle("following gap", [f"{preap_follow_seconds(v):.1f} s" for v in gap_values],
                             select_callback=lambda label: self._params.put(
                               PARAM_FOLLOW_DISTANCE, gap_values[[f"{preap_follow_seconds(v):.1f} s" for v in gap_values].index(label)]))
    gap_btn.set_value(f"{preap_follow_seconds(clamp_follow_distance(self._params.get(PARAM_FOLLOW_DISTANCE, return_default=True))):.1f} s")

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
      self._params.put(BACKUP_PARAM, backup_to_text(backup), block=True)
      gui_app.push_widget(BigDialog("settings copy saved",
                                    backup_summary(backup) + "\nSafety warnings, driver monitoring\nand calibration were not copied.\nExperimental, not device-tested."))

    def _restore_settings():
      backup, errors = parse_backup(self._params.get(BACKUP_PARAM))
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

    lead_chime_btn = BigParamControl("car ahead\nmoved chime", NAPParamKeys.LEAD_DEPARTED_ALERT,
                                     description="Experimental, not device-tested.\nEngaged and stopped behind a car:\nsoft chime when it drives off.\nCannot move, brake or hold\nyour car. Check and go yourself.\nCan be late, early or silent.\nOff by default.")
    light_chime_btn = BigParamControl("check the\nlight chime", NAPParamKeys.GREEN_LIGHT_ALERT,
                                      description="Experimental, not device-tested.\nEngaged and stopped: chime when\nthe planned stop clears.\nNo traffic-light sensor: it never\nmeans green. Look yourself.\nCannot move, brake or hold\nyour car. Off by default.")
    routine_volume_btn = BigMultiParamToggle("routine sound\nvolume", NAPParamKeys.ROUTINE_ALERT_VOLUME,
                                             ["25%", "50%", "75%", "100%"],
                                             description="Experimental, not device-tested.\nRoutine sounds only: engage,\ndisengage, refused, chimes.\nBrake, driver-monitoring and\ntakeover warnings always stay\nfull stock volume. 100% is stock.")
    screen_dim_btn = BigMultiParamToggle("night screen\nbrightness", NAPParamKeys.SCREEN_DIM_CAP,
                                         ["stock", "dimmer", "dimmest"],
                                         description="Experimental, not device-tested.\nCaps screen brightness at night.\nStock is automatic, unchanged.\nAny warning instantly gets full\nstock brightness. No change to\nsteering or speed.")
    theme_btn = BigMultiParamToggle("driving path\ncolor", NAPParamKeys.THEME,
                                    ["stock", "frog", "blue", "holiday"],
                                    description="Experimental, not device-tested.\nRecolors only the driving path.\nLane lines, lead car and warnings\nkeep normal colors. No steering\nor speed change. Note: normal\npath turns green to red slowing;\nfixed color hides that cue.\nRainbow wins. Stock unchanged.")
    rainbow_btn = BigParamControl("rainbow path", NAPParamKeys.RAINBOW_PATH,
                                  description="Experimental, not device-tested.\nDisplay only: fixed rainbow path\ninstead of green. No change to\nsteering or speed. Warnings keep\ntheir normal colors. Note: the\nnormal path turns green to red\nas the car slows; rainbow hides\nthat cue. Off by default.")
    model_status_btn = BigButton("driving model files", "experimental, check")
    model_status_btn.set_click_callback(
      lambda: gui_app.push_widget(BigDialog("driving model files", model_status_text(BASEDIR))))
    save_settings_btn = BigButton("save settings copy", "experimental")
    save_settings_btn.set_click_callback(_save_settings)
    restore_settings_btn = BigButton("put settings back", "parked only")
    restore_settings_btn.set_click_callback(_restore_settings)

    self._scroller.add_widgets([
      guided_btn,
      follow_btn,
      self._max_speed_btn,
      RegenAlarmButton(),
      self._lane_change_btn,
      self._lane_change_delay_btn,
      self._turn_btn,
      self._steering_stays_on_btn,
      brake_behavior_btn,
      pause_btn,
      curve_btn,
      curve_strength_btn,
      speed_limit_btn,
      offset_btn,
      BigMultiParamToggle("if the limit\nisn't known", NAPParamKeys.SPEED_LIMIT_UNKNOWN, ["hold last limit", "go to my max"],
                          description="Hold: never speeds up by itself. To go\nfaster, press the accelerator to the speed\nyou want and let go, or raise your max.\n" +
                                      "Max: climbs back to your set maximum,\nalso on a small street."),
      SpeedLimitMapButton(self._params),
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
      screen_dim_btn,
      theme_btn,
      model_status_btn,
      save_settings_btn,
      restore_settings_btn,
      backup_epas_btn,
      flash_epas_btn,
      restore_epas_btn,
      emergency_btn,
      extra_cameras_btn,
    ])
