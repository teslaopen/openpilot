"""NAP settings panel for the comma 4 / mici UI tree.

Mirrors selfdrive/ui/layouts/settings/nap.py for the BigButton/NavScroller
vocabulary used on the comma 4. Phase 1 stub: three controls (pedal
interceptor toggle, radar enabled toggle, flash EPAS button).
Subsequent phases add the rest.
"""
from openpilot.common.params import Params
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigMultiParamToggle, BigMultiToggle, BigParamControl
from openpilot.selfdrive.controls.lib.driving_prefs import (
  ACCEL_PROFILE_LABELS, DECEL_PROFILE_LABELS, PARAM_ACCEL_PROFILE,
  PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM,
  clamp_follow_distance, clamp_lane_offset_cm, follow_seconds, lane_offset_label,
)
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.common.extra_cameras import check_extra_cameras
from openpilot.selfdrive.ui.mici.layouts.settings.nap_script import launch_script
from openpilot.selfdrive.ui.layouts.settings.nap_content import (
  BACKUP_EPAS_INSTRUCTIONS,
  FLASH_EPAS_INSTRUCTIONS,
  RESTORE_EPAS_INSTRUCTIONS,
  CALIBRATE_PEDAL_INSTRUCTIONS,
)
from openpilot.selfdrive.ui.layouts.settings.nap_setup import GuidedSetup, SetupAdapter
from openpilot.selfdrive.ui.mici.layouts.settings.initial_cruise_speed import SpeedPicker
from openpilot.selfdrive.ui.ui_state import ui_state
from opendbc.car.tesla.preap.nap_params import (NAPParamKeys, clamp_follow_max_speed, follow_max_speed_choices,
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


class NAPLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._setup = SetupAdapter()
    # NAPForcePreAP is explicit opt-in only (audit S1-1): guided setup writes
    # it after the driver confirms a pre-AP car. Opening this panel must not.

    # EPAS is gated on live Park/zero-speed state, not offroad: the ECU
    # only answers when the car is on. The script rechecks direct CAN.

    guided_btn = BigButton("guided setup", "start here")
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

    # Side doors only; the trunk and hood never turn openpilot off
    doors_btn = BigParamControl("ignore door sensors\n(broken handle)", NAPParamKeys.IGNORE_DOORS,
                                toggle_callback=_reboot_on_toggle)

    lane_values = list(range(-60, 61, 10))
    lane_btn = BigMultiToggle("lane position", [lane_offset_label(v) for v in lane_values],
                              select_callback=lambda label: self._params.put(
                                PARAM_LANE_OFFSET_CM, lane_values[[lane_offset_label(v) for v in lane_values].index(label)]))
    lane_btn.set_value(lane_offset_label(clamp_lane_offset_cm(
      self._params.get(PARAM_LANE_OFFSET_CM, return_default=True))))

    gap_values = list(range(1, 14))  # 0.7..4.0 s
    gap_btn = BigMultiToggle("following gap", [f"{follow_seconds(v):.1f} s" for v in gap_values],
                             select_callback=lambda label: self._params.put(
                               PARAM_FOLLOW_DISTANCE, gap_values[[f"{follow_seconds(v):.1f} s" for v in gap_values].index(label)]))
    gap_btn.set_value(f"{follow_seconds(clamp_follow_distance(self._params.get(PARAM_FOLLOW_DISTANCE, return_default=True))):.1f} s")

    accel_btn = BigMultiParamToggle("acceleration", PARAM_ACCEL_PROFILE, list(ACCEL_PROFILE_LABELS))
    decel_btn = BigMultiParamToggle("braking feel", PARAM_DECEL_PROFILE, list(DECEL_PROFILE_LABELS))

    self._scroller.add_widgets([
      guided_btn,
      follow_btn,
      self._max_speed_btn,
      doors_btn,
      lane_btn,
      gap_btn,
      accel_btn,
      decel_btn,
      backup_epas_btn,
      flash_epas_btn,
      restore_epas_btn,
      emergency_btn,
      extra_cameras_btn,
    ])
