import math
import time

import raylib_nb as rl
from openpilot.cereal import log
from openpilot.common.filter_simple import FirstOrderFilter
from openpilot.selfdrive.monitoring.toggle import (
  FIRST_TIME_LINES, FIRST_TIME_TITLE, ICON_BLOCKED_CRITICAL_ALERT, ICON_NEEDS_ACKNOWLEDGEMENT,
  ICON_TURNED_OFF, ICON_TURNED_ON, SMALL_ICON_SHIFT_WHEN_OFF, SMALL_LABEL_HEIGHT,
  SMALL_NAV_COLUMN_WIDTH, SMALL_PANEL_WIDTH, WARNING_MOVING, WARNING_MOVING_WHY, acknowledge_and_turn_off, toggle_from_icon,
)
from openpilot.system.ui.lib.application import FontWeight, MousePos, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget
from openpilot.selfdrive.ui.mici.onroad import glow_highlight_texture
from openpilot.selfdrive.ui.mici.onroad.status import lerp_color
from openpilot.selfdrive.ui.lib.calm import FACE, calm
from openpilot.selfdrive.ui.lib.warning_gate import driving_alert, may_accept
from openpilot.selfdrive.ui.ui_state import ui_state


AlertSize = log.SelfdriveState.AlertSize
AlertStatus = log.SelfdriveState.AlertStatus

DEBUG = False

CONE_COLOR_GREEN = (0, 255, 64)
CONE_COLOR_ORANGE = (255, 115, 0)
PERSON_WHITE = rl.Color(255, 255, 255, 255)
PERSON_ORANGE = rl.Color(*CONE_COLOR_ORANGE, 255)


class DriverStateRenderer(Widget):
  BASE_SIZE = 60
  AWARENESS_UNFULL_PERCENT = 95  # ~0.5s

  def __init__(self, inset: bool = False, background: bool = True, tap_to_toggle: bool = False):
    super().__init__()
    self._background = background
    # Only the driving screen toggles; cabin/setup views show the icon
    # but a tap there must not change driver monitoring.
    self._tap_to_toggle = tap_to_toggle
    self._navigation_mode = False
    self._toast_lines: tuple[str, ...] = ()
    self._toast_until = 0.0
    self._consumed_touch = False
    self.set_rect(rl.Rectangle(0, 0, self.BASE_SIZE, self.BASE_SIZE))
    self._inset = inset

    self._is_active = False
    self._is_rhd = False
    self._face_detected = False
    self._face_pitch = 0.
    self._face_yaw = 0.
    self._should_draw = False
    self._dimmed = 0.0
    self._show_under_alerts = False
    self._force_active = False
    self._awareness_unfull = False
    self._warning = False

    self._fade_filter = FirstOrderFilter(0.0, 0.1, 1 / gui_app.target_fps)
    self._color_fade_filter = FirstOrderFilter(1.0, 0.1, 1 / gui_app.target_fps) # 1.0 = full green, 0.0 = full orange
    self._pitch_filter = FirstOrderFilter(0.0, 0.05, 1 / gui_app.target_fps, initialized=False)
    self._yaw_filter = FirstOrderFilter(0.0, 0.05, 1 / gui_app.target_fps, initialized=False)
    self._rotation_filter = FirstOrderFilter(0.0, 0.1, 1 / gui_app.target_fps, initialized=False)
    self._warning_filter = FirstOrderFilter(0.0, 0.1, 1 / gui_app.target_fps)

    # Load the driver face icons
    self.load_icons()

  def load_icons(self):
    """Load or reload the driver face icon texture"""
    cone_and_person_size = round(52 / self.BASE_SIZE * self._rect.width)

    # If inset is enabled, push cone and person smaller by 2x the current inset space
    if self._inset:
      # Current inset space = (rect.width - cone_and_person_size) / 2
      current_inset = (self._rect.width - cone_and_person_size) / 2
      # Reduce size by 2x the current inset (1x on each side)
      cone_and_person_size = round(cone_and_person_size - current_inset * 2)

    self._dm_person = gui_app.texture("icons_mici/onroad/driver_monitoring/dm_person.png", cone_and_person_size, cone_and_person_size)
    self._dm_cone = gui_app.texture("icons_mici/onroad/driver_monitoring/dm_cone.png", cone_and_person_size, cone_and_person_size)
    self._dm_person_highlight = glow_highlight_texture("icons_mici/onroad/driver_monitoring/dm_person.png", cone_and_person_size,
                                                       center=(64.42 / 128, 79 / 128), radius=(40.82 / 128, 49 / 128))
    self._dm_background = gui_app.texture("icons_mici/onroad/driver_monitoring/dm_background.png", int(self._rect.width), int(self._rect.height))

  def set_should_draw(self, should_draw: bool):
    self._should_draw = should_draw

  def set_dimmed(self, dimmed: float):
    """Draw grayed out without the cone, like when monitoring is inactive. 0 to 1 so it can fade with the rest of the UI"""
    self._dimmed = dimmed

  def set_warning(self, warning: bool):
    self._warning = warning

  def set_show_under_alerts(self, show_under_alerts: bool):
    self._show_under_alerts = show_under_alerts

  def set_navigation_mode(self, show_navigation: bool):
    self._navigation_mode = show_navigation

  @property
  def should_draw(self):
    if self._tap_to_toggle:
      # Driving screen: icon always present, alerts included, so
      # turning monitoring back ON is one tap even during an alert.
      # It lives in the left panel, clear of alert text in the
      # camera area.
      return self._should_draw and (not ui_state.driver_monitoring_enabled or self._dimmed > 0 or
                                    ui_state.received_since_started("driverStateV2"))
    # dimmed doesn't need driver data, so it also shows offroad
    return (self._should_draw and (self._show_under_alerts or ui_state.sm["selfdriveState"].alertSize == AlertSize.none) and
            (self._dimmed > 0 or ui_state.received_since_started("driverStateV2")))

  def set_force_active(self, force_active: bool):
    """Force the dmoji to always appear active (green) regardless of actual state"""
    self._force_active = force_active

  @property
  def effective_active(self) -> bool:
    """Returns True if dmoji should appear active (either actually active or forced)"""
    return bool(self._force_active or self._is_active)

  @property
  def is_rhd(self) -> bool:
    return self._is_rhd

  def _render(self, _):
    if DEBUG:
      rl.draw_rectangle_lines_ex(self._rect, 1, rl.RED)

    # When monitoring is off on the driving screen, the icon shifts
    # down so the "monitor / off" label pill fits ABOVE it, fully
    # inside the 536x240 screen. (On the large screen the label used
    # to sit below the icon and clip off the bottom edge.)
    monitor_off = not ui_state.driver_monitoring_enabled
    dy = SMALL_ICON_SHIFT_WHEN_OFF if (monitor_off and self._tap_to_toggle) else 0
    icon_rect = rl.Rectangle(self._rect.x, self._rect.y + dy, self._rect.width, self._rect.height)

    if self._background:
      rl.draw_texture_ex(self._dm_background,
                         rl.Vector2(icon_rect.x, icon_rect.y), 0.0, 1.0,
                         rl.Color(255, 255, 255, int(255 * self._fade_filter.x)))

    warning = self._warning_filter.update(self._warning)
    person_pos = rl.Vector2(icon_rect.x + (icon_rect.width - self._dm_person.width) / 2,
                            icon_rect.y + (icon_rect.height - self._dm_person.height) / 2)
    person_color = lerp_color(PERSON_WHITE, PERSON_ORANGE, warning)
    person_alpha = 255 * 0.9 * self._fade_filter.x
    rl.draw_texture_ex(self._dm_person, person_pos, 0.0, 1.0,
                       calm.tone(rl.Color(person_color.r, person_color.g, person_color.b, int(person_alpha)), FACE))
    rl.draw_texture_ex(self._dm_person_highlight, person_pos, 0.0, 1.0, rl.Color(255, 255, 255, int(person_alpha * warning)))

    # Driver monitoring off: red slash, no cone, label above icon.
    if monitor_off:
      pad = icon_rect.width * 0.18
      rl.draw_line_ex(rl.Vector2(icon_rect.x + pad, icon_rect.y + icon_rect.height - pad),
                      rl.Vector2(icon_rect.x + icon_rect.width - pad, icon_rect.y + pad),
                      max(3.0, icon_rect.width * 0.07), rl.Color(255, 60, 60, 255))
      if self._tap_to_toggle:
        self._draw_monitor_off_label(icon_rect)

    self._draw_toast()

    green_amount = self._color_fade_filter.update(0.0 if self._awareness_unfull or self._warning else 1.0)
    if ui_state.driver_monitoring_enabled and self.effective_active and self._dimmed < 1:
      source_rect = rl.Rectangle(0, 0, self._dm_cone.width, self._dm_cone.height)
      dest_rect = rl.Rectangle(
        icon_rect.x + icon_rect.width / 2,
        icon_rect.y + icon_rect.height / 2,
        self._dm_cone.width,
        self._dm_cone.height,
      )

      cone_color = lerp_color(rl.Color(*CONE_COLOR_ORANGE, 255), rl.Color(*CONE_COLOR_GREEN, 255), green_amount)
      cone_color.a = int(255 * self._fade_filter.x * (1 - self._dimmed))
      rl.draw_texture_pro(self._dm_cone, source_rect, dest_rect, rl.Vector2(dest_rect.width / 2, dest_rect.height / 2),
                          self._rotation_filter.x - 90, calm.tone(cone_color, FACE))

  def _draw_monitor_off_label(self, icon_rect: rl.Rectangle):
    # Dark red plate, white bold two-line text, above the icon and
    # inside the left panel: readable at a glance over road video.
    font = gui_app.font(FontWeight.BOLD)
    pill_width = 70
    pill_x = max(1, icon_rect.x + icon_rect.width / 2 - pill_width / 2)
    pill = rl.Rectangle(pill_x, 2, pill_width, SMALL_LABEL_HEIGHT)
    rl.draw_rectangle_rounded(pill, 0.45, 10, rl.Color(120, 10, 10, 240))
    rl.draw_rectangle_rounded_lines_ex(pill, 0.45, 10, 2, rl.Color(255, 90, 90, 255))
    font_size = 18
    while measure_text_cached(font, "monitor", font_size).x > pill_width - 6 and font_size > 13:
      font_size -= 1
    for i, line in enumerate(("monitor", "off")):
      text_size = measure_text_cached(font, line, font_size)
      rl.draw_text_ex(font, line,
                      rl.Vector2(pill_x + (pill_width - text_size.x) / 2, 3 + i * 20),
                      font_size, 0, rl.Color(255, 255, 255, 255))

  @property
  def _hit_rect(self) -> rl.Rectangle:
    # Label pill + icon form one target at the top of the left panel
    # (or navigation left column), clear of MAX/lane controls in the
    # camera area and of alert text.
    width = SMALL_NAV_COLUMN_WIDTH if self._navigation_mode else SMALL_PANEL_WIDTH
    height = self.BASE_SIZE + 12 + (SMALL_ICON_SHIFT_WHEN_OFF if not ui_state.driver_monitoring_enabled else 0)
    return rl.Rectangle(0, 0, width, height)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return (self._tap_to_toggle and
            rl.check_collision_point_rec(rl.Vector2(mouse_pos.x, mouse_pos.y), self._hit_rect))

  def consumed_touch(self) -> bool:
    consumed, self._consumed_touch = self._consumed_touch, False
    return consumed

  def _handle_mouse_release(self, mouse_pos: MousePos):
    if not self.owns_touch(mouse_pos):
      return
    self._consumed_touch = True
    self.toggle()

  def toggle(self):
    ss = ui_state.sm["selfdriveState"]
    critical = ss.alertStatus == AlertStatus.critical or ss.alertSize == AlertSize.full
    outcome = toggle_from_icon(ui_state.params, critical_alert=critical)
    if outcome == ICON_TURNED_ON:
      ui_state.driver_monitoring_enabled = True
      self._show_toast(("Driver monitoring ON",))
    elif outcome == ICON_TURNED_OFF:
      ui_state.driver_monitoring_enabled = False
      self._show_toast(("Driver monitoring OFF", "Tap face icon to turn on"))
    elif outcome == ICON_BLOCKED_CRITICAL_ALERT:
      self._show_toast(("Alert first", "Driver monitoring stays on"))
    elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT and driving_alert():
      self._show_toast(("Alert first", "Driver monitoring stays on"))
    elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT and may_accept():
      from openpilot.selfdrive.ui.mici.widgets.red_warning import RedWarning
      gui_app.push_widget(RedWarning(self._warning_accepted, WARNING_MOVING, WARNING_MOVING_WHY))
    elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT:
      # Short first-time notice pointing at Settings while parked;
      # monitoring stays on, never off silently.
      from openpilot.selfdrive.ui.mici.widgets.dialog import SettingDescriptionDialog
      gui_app.push_widget(SettingDescriptionDialog(FIRST_TIME_TITLE, "\n".join(FIRST_TIME_LINES)))

  def _warning_accepted(self):
    acknowledge_and_turn_off(ui_state.params, source="icon")
    ui_state.driver_monitoring_enabled = False
    self._show_toast(("Driver monitoring OFF", "Tap face icon to turn on"))

  def _show_toast(self, lines: tuple[str, ...]):
    self._toast_lines = lines
    self._toast_until = time.monotonic() + 2.5

  def _draw_toast(self):
    if not self._toast_lines or time.monotonic() > self._toast_until:
      return
    if ui_state.sm["selfdriveState"].alertSize != AlertSize.none:
      return  # alerts win; icon + label already show the new state
    font = gui_app.font(FontWeight.BOLD)
    x = (SMALL_NAV_COLUMN_WIDTH if self._navigation_mode else SMALL_PANEL_WIDTH) + 8
    width = min(360, gui_app.width - x - 8)
    height = 30 * len(self._toast_lines) + 12
    # Bottom of the camera area, clear of the MAX box top-left.
    y = gui_app.height - height - 8
    pill = rl.Rectangle(x, y, width, height)
    rl.draw_rectangle_rounded(pill, 0.35, 10, rl.Color(0, 0, 0, 230))
    for i, line in enumerate(self._toast_lines):
      rl.draw_text_ex(font, line, rl.Vector2(x + 16, y + 6 + i * 30), 22, 0,
                      rl.Color(255, 255, 255, 255))

  def get_driver_data(self):
    sm = ui_state.sm

    dm_state = sm["driverMonitoringState"]
    self._is_active = sm.valid["driverMonitoringState"] and dm_state.activePolicy == log.DriverMonitoringState.MonitoringPolicy.vision
    self._is_rhd = dm_state.isRHD
    self._face_detected = dm_state.visionPolicyState.faceDetected
    self._awareness_unfull = self.effective_active and not self._force_active and dm_state.visionPolicyState.awarenessPercent < self.AWARENESS_UNFULL_PERCENT
    self._face_pitch = dm_state.visionPolicyState.pose.pitch + math.radians(6)  # calib or DM pose is not accurate, add a fake upward pitch to bias forward
    self._face_yaw = dm_state.visionPolicyState.pose.yaw * (1 if self._is_rhd else -1)  # undo sign flip in face_orientation_from_model to match UI convention

    driverstate = sm["driverStateV2"]
    driver_data = driverstate.rightDriverData if self._is_rhd else driverstate.leftDriverData
    return driver_data

  def _update_state(self):
    # Get monitoring state
    _ = self.get_driver_data()
    pitch = self._pitch_filter.update(self._face_pitch)
    yaw = self._yaw_filter.update(self._face_yaw)

    if DEBUG:
      pitchd = math.degrees(pitch)
      yawd = math.degrees(yaw)

      rl.draw_line_ex(rl.Vector2(0, 100), rl.Vector2(200, 100), 3, rl.RED)
      rl.draw_line_ex(rl.Vector2(0, 120), rl.Vector2(200, 120), 3, rl.RED)
      rl.draw_line_ex(rl.Vector2(0, 140), rl.Vector2(200, 140), 3, rl.RED)

      pitch_x = 100 + pitchd
      yaw_x = 100 + yawd
      rl.draw_circle(int(pitch_x), 100, 5, rl.GREEN)
      rl.draw_circle(int(yaw_x), 120, 5, rl.GREEN)

    # filter head rotation, handling wrap-around
    rotation = math.degrees(math.atan2(pitch * 2, yaw))  # reduce yaw sensitivity
    angle_diff = rotation - self._rotation_filter.x
    angle_diff = ((angle_diff + 180) % 360) - 180
    self._rotation_filter.update(self._rotation_filter.x + angle_diff)

    if not self.should_draw:
      self._fade_filter.update(0.0)
    elif not self.effective_active:
      self._fade_filter.update(0.35)
    else:
      self._fade_filter.update(1.0 - 0.65 * self._dimmed)
