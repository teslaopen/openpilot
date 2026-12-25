import time

import numpy as np
import raylib_nb as rl
from openpilot.cereal import log
from dataclasses import dataclass
from openpilot.selfdrive.monitoring.toggle import (
  FIRST_TIME_TEXT, FIRST_TIME_TITLE, ICON_BLOCKED_CRITICAL_ALERT, ICON_NEEDS_ACKNOWLEDGEMENT,
  ICON_TURNED_OFF, ICON_TURNED_ON, LARGE_LABEL_HEIGHT, LARGE_LABEL_WIDTH,
  TOAST_ON, WARNING_MOVING, WARNING_MOVING_WHY, acknowledge_and_turn_off, toggle_from_icon,
)
from openpilot.selfdrive.ui import UI_BORDER_SIZE
from openpilot.selfdrive.ui.lib.calm import FACE, PLATE, calm
from openpilot.selfdrive.ui.lib.warning_gate import driving_alert, may_accept
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import DialogResult, Widget
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog

AlertSize = log.SelfdriveState.AlertSize
AlertStatus = log.SelfdriveState.AlertStatus

# Default 3D coordinates for face keypoints as a NumPy array
DEFAULT_FACE_KPTS_3D = np.array([
  [-5.98, -51.20, 8.00], [-17.64, -49.14, 8.00], [-23.81, -46.40, 8.00], [-29.98, -40.91, 8.00],
  [-32.04, -37.49, 8.00], [-34.10, -32.00, 8.00], [-36.16, -21.03, 8.00], [-36.16, 6.40, 8.00],
  [-35.47, 10.51, 8.00], [-32.73, 19.43, 8.00], [-29.30, 26.29, 8.00], [-24.50, 33.83, 8.00],
  [-19.01, 41.37, 8.00], [-14.21, 46.17, 8.00], [-12.16, 47.54, 8.00], [-4.61, 49.60, 8.00],
  [4.99, 49.60, 8.00], [12.53, 47.54, 8.00], [14.59, 46.17, 8.00], [19.39, 41.37, 8.00],
  [24.87, 33.83, 8.00], [29.67, 26.29, 8.00], [33.10, 19.43, 8.00], [35.84, 10.51, 8.00],
  [36.53, 6.40, 8.00], [36.53, -21.03, 8.00], [34.47, -32.00, 8.00], [32.42, -37.49, 8.00],
  [30.36, -40.91, 8.00], [24.19, -46.40, 8.00], [18.02, -49.14, 8.00], [6.36, -51.20, 8.00],
  [-5.98, -51.20, 8.00],
], dtype=np.float32)

# UI constants
BTN_SIZE = 192
IMG_SIZE = 144
ARC_LENGTH = 133
ARC_THICKNESS_DEFAULT = 6.7
ARC_THICKNESS_EXTEND = 12.0

SCALES_POS = np.array([0.9, 0.4, 0.4], dtype=np.float32)
SCALES_NEG = np.array([0.7, 0.4, 0.4], dtype=np.float32)

ARC_POINT_COUNT = 37  # Number of points in the arc
ARC_ANGLES = np.linspace(0.0, np.pi, ARC_POINT_COUNT, dtype=np.float32)


@dataclass
class ArcData:
  """Data structure for arc rendering parameters."""
  x: float
  y: float
  width: float
  height: float
  thickness: float


class DriverStateRenderer(Widget):
  def __init__(self, tap_to_toggle: bool = False):
    super().__init__()
    # Only the driving screen toggles; cabin-camera and setup views
    # show the same icon/label but a tap there must not change it.
    self._tap_to_toggle = tap_to_toggle
    self._toast_lines: tuple[str, ...] = ()
    self._toast_until = 0.0
    self._consumed_touch = False
    # Initial state with NumPy arrays
    self.face_kpts_draw = DEFAULT_FACE_KPTS_3D.copy()
    self.is_active = False
    self.is_rhd = False
    self.dm_fade_state = 0.0
    self.driver_pose_vals = np.zeros(3, dtype=np.float32)
    self.driver_pose_diff = np.zeros(3, dtype=np.float32)
    self.driver_pose_sins = np.zeros(3, dtype=np.float32)
    self.driver_pose_coss = np.zeros(3, dtype=np.float32)
    self.face_keypoints_transformed = np.zeros((DEFAULT_FACE_KPTS_3D.shape[0], 2), dtype=np.float32)
    self.position_x: float = 0.0
    self.position_y: float = 0.0
    self.h_arc_data = None
    self.v_arc_data = None

    # Pre-allocate drawing arrays
    self.face_lines = [rl.Vector2(0, 0) for _ in range(len(DEFAULT_FACE_KPTS_3D))]
    self.h_arc_lines = [rl.Vector2(0, 0) for _ in range(ARC_POINT_COUNT)]
    self.v_arc_lines = [rl.Vector2(0, 0) for _ in range(ARC_POINT_COUNT)]

    # Load the driver face icon
    self.dm_img = gui_app.texture("icons/driver_face.png", IMG_SIZE, IMG_SIZE)

    # Colors
    self.white_color = rl.Color(255, 255, 255, 255)
    self.arc_color = rl.Color(26, 242, 66, 255)
    self.engaged_color = rl.Color(26, 242, 66, 255)
    self.disengaged_color = rl.Color(139, 139, 139, 255)

    # Driving screen: always show the icon, alerts included, so turning
    # monitoring back ON is one tap even during an alert. It sits in
    # the bottom corner, drawn after alerts, clear of alert text.
    # Other views keep the old hide-under-alert behaviour.
    self.set_visible(lambda: self._tap_to_toggle or
                     (ui_state.sm["selfdriveState"].alertSize == AlertSize.none and
                      ui_state.received_since_started("driverStateV2")))

  def _render(self, rect):
    # Set opacity based on active state
    opacity = 0.65 if self.is_active else 0.2

    # Draw background circle
    rl.draw_circle(int(self.position_x), int(self.position_y), BTN_SIZE // 2, calm.tone(rl.Color(0, 0, 0, 70), PLATE))

    # Draw face icon
    icon_pos = rl.Vector2(self.position_x - self.dm_img.width // 2, self.position_y - self.dm_img.height // 2)
    rl.draw_texture_v(self.dm_img, icon_pos, calm.tone(rl.Color(255, 255, 255, int(255 * opacity)), FACE))

    # Draw face outline
    self.white_color.a = int(255 * opacity)
    rl.draw_spline_linear(self.face_lines, len(self.face_lines), 5.2, calm.tone(self.white_color, FACE))

    # Set arc color based on engaged state
    self.arc_color = self.engaged_color if ui_state.engaged else self.disengaged_color
    self.arc_color.a = int(0.4 * 255 * (1.0 - self.dm_fade_state))  # Fade out when inactive

    # Driver monitoring off: red slash plus a "Monitor off" label pill
    # ABOVE the icon. It used to be drawn below the icon and clipped
    # off the bottom edge of the screen. Dark red plate + white bold
    # text stays readable over road video in daylight.
    if not ui_state.driver_monitoring_enabled:
      r = BTN_SIZE // 2 - 18
      rl.draw_line_ex(rl.Vector2(self.position_x - r, self.position_y + r),
                      rl.Vector2(self.position_x + r, self.position_y - r),
                      14, rl.Color(255, 60, 60, 255))
      font = gui_app.font(FontWeight.BOLD)
      label = "Monitor off"
      pill_x = gui_app.width - LARGE_LABEL_WIDTH - 12 if self.is_rhd else 12
      pill_y = self.position_y - BTN_SIZE // 2 - 16 - LARGE_LABEL_HEIGHT
      pill = rl.Rectangle(pill_x, pill_y, LARGE_LABEL_WIDTH, LARGE_LABEL_HEIGHT)
      rl.draw_rectangle_rounded(pill, 0.5, 10, rl.Color(120, 10, 10, 235))
      rl.draw_rectangle_rounded_lines_ex(pill, 0.5, 10, 3, rl.Color(255, 90, 90, 255))
      font_size = 48
      text_size = measure_text_cached(font, label, font_size)
      while text_size.x > LARGE_LABEL_WIDTH - 32 and font_size > 32:
        font_size -= 2
        text_size = measure_text_cached(font, label, font_size)
      rl.draw_text_ex(font, label,
                      rl.Vector2(pill_x + (LARGE_LABEL_WIDTH - text_size.x) / 2,
                                  pill_y + (LARGE_LABEL_HEIGHT - text_size.y) / 2),
                      font_size, 0, rl.Color(255, 255, 255, 255))

    self._draw_toast()

    # Draw arcs
    if self.h_arc_data:
      rl.draw_spline_linear(self.h_arc_lines, len(self.h_arc_lines), self.h_arc_data.thickness, calm.tone(self.arc_color, FACE))
    if self.v_arc_data:
      rl.draw_spline_linear(self.v_arc_lines, len(self.v_arc_lines), self.v_arc_data.thickness, calm.tone(self.arc_color, FACE))

  @property
  def _hit_rect(self) -> rl.Rectangle:
    # Icon + label pill above it (when off) form the tap target.
    # Content rect is inset by UI_BORDER_SIZE from the screen edge.
    off = not ui_state.driver_monitoring_enabled
    width = LARGE_LABEL_WIDTH + 12 if off else BTN_SIZE + 2 * UI_BORDER_SIZE
    height = BTN_SIZE + 2 * UI_BORDER_SIZE + (16 + LARGE_LABEL_HEIGHT + 16 if off else 0)
    x = gui_app.width - width if self.is_rhd else 0
    return rl.Rectangle(x, gui_app.height - height, width, height)

  def owns_touch(self, mouse_pos: MousePos) -> bool:
    return (self._tap_to_toggle and self.is_visible and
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
    """What a tap on the face icon does: driver monitoring on, off, or its warning first."""
    ss = ui_state.sm["selfdriveState"]
    critical = ss.alertStatus == AlertStatus.critical or ss.alertSize == AlertSize.full
    outcome = toggle_from_icon(ui_state.params, critical_alert=critical)
    if outcome == ICON_TURNED_ON:
      ui_state.driver_monitoring_enabled = True
      self._show_toast((TOAST_ON,))
    elif outcome == ICON_TURNED_OFF:
      ui_state.driver_monitoring_enabled = False
      self._show_toast(("Driver monitoring OFF", "Tap the face icon to turn it on"))
    elif outcome == ICON_BLOCKED_CRITICAL_ALERT:
      self._show_toast(("Alert first", "Driver monitoring stays on"))
    elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT and driving_alert():
      self._show_toast(("Alert first", "Driver monitoring stays on"))
    elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT and may_accept():
      gui_app.push_widget(WarningDialog(WARNING_MOVING, WARNING_MOVING_WHY, "Keep it on", self._warning_answered, "Turn it off"))
    elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT:
      # Never turn off silently before the safety warning is accepted
      # in Settings while parked. Short notice, stays on, no menu to
      # read through while driving beyond this one card.
      content = f"<h1>{FIRST_TIME_TITLE}</h1><br>" + "".join(
        f"<p>{paragraph}</p><br>" for paragraph in FIRST_TIME_TEXT.split("\n\n"))
      gui_app.push_widget(ConfirmDialog(content, "Keep it on", cancel_text="", rich=True))

  def _warning_answered(self, result: DialogResult):
    if result == DialogResult.CONFIRM:
      acknowledge_and_turn_off(ui_state.params, source="icon")
      ui_state.driver_monitoring_enabled = False
      self._show_toast(("Driver monitoring OFF", "Tap the face icon to turn it on"))

  def _show_toast(self, lines: tuple[str, ...]):
    self._toast_lines = lines
    self._toast_until = time.monotonic() + 2.5

  def _draw_toast(self):
    if not self._toast_lines or time.monotonic() > self._toast_until:
      return
    if ui_state.sm["selfdriveState"].alertSize != AlertSize.none:
      return  # alerts win; icon + label already show the new state
    font = gui_app.font(FontWeight.BOLD)
    width = max(measure_text_cached(font, line, 40).x for line in self._toast_lines) + 56
    height = 52 * len(self._toast_lines) + 24
    # Above the label pill / icon, same corner, inside the screen.
    x = gui_app.width - width - 12 if self.is_rhd else 12
    y = self.position_y - BTN_SIZE // 2 - 16 - LARGE_LABEL_HEIGHT - 16 - height
    pill = rl.Rectangle(x, max(12, y), width, height)
    rl.draw_rectangle_rounded(pill, 0.35, 10, rl.Color(0, 0, 0, 225))
    for i, line in enumerate(self._toast_lines):
      rl.draw_text_ex(font, line, rl.Vector2(x + 28, pill.y + 14 + i * 52),
                      40, 0, rl.Color(255, 255, 255, 255))

  def _update_state(self):
    """Update the driver monitoring state based on model data"""
    sm = ui_state.sm
    if not self.is_visible:
      return

    # Get monitoring state
    dm_state = sm["driverMonitoringState"]
    self.is_active = dm_state.activePolicy == log.DriverMonitoringState.MonitoringPolicy.vision
    self.is_rhd = dm_state.isRHD

    # Update fade state (smoother transition between active/inactive)
    fade_target = 0.0 if self.is_active else 0.5
    self.dm_fade_state = np.clip(self.dm_fade_state + 0.2 * (fade_target - self.dm_fade_state), 0.0, 1.0)

    # Get driver orientation data from appropriate camera
    driverstate = sm["driverStateV2"]
    driver_data = driverstate.rightDriverData if self.is_rhd else driverstate.leftDriverData
    driver_orient = driver_data.faceOrientation

    # Update pose values with scaling and smoothing
    # The icon is drawn from the start, before the cabin camera has sent anything: look straight ahead then
    driver_orient = np.array(driver_orient) if len(driver_orient) == 3 else np.zeros(3)
    scales = np.where(driver_orient < 0, SCALES_NEG, SCALES_POS)
    v_this = driver_orient * scales
    self.driver_pose_diff = np.abs(self.driver_pose_vals - v_this)
    self.driver_pose_vals = 0.8 * v_this + 0.2 * self.driver_pose_vals  # Smooth changes

    # Apply fade to rotation and compute sin/cos
    rotation_amount = self.driver_pose_vals * (1.0 - self.dm_fade_state)
    self.driver_pose_sins = np.sin(rotation_amount)
    self.driver_pose_coss = np.cos(rotation_amount)

    # Create rotation matrix for 3D face model
    sin_y, sin_x, sin_z = self.driver_pose_sins
    cos_y, cos_x, cos_z = self.driver_pose_coss
    r_xyz = np.array(
      [
        [cos_x * cos_z, cos_x * sin_z, -sin_x],
        [-sin_y * sin_x * cos_z - cos_y * sin_z, -sin_y * sin_x * sin_z + cos_y * cos_z, -sin_y * cos_x],
        [cos_y * sin_x * cos_z - sin_y * sin_z, cos_y * sin_x * sin_z + sin_y * cos_z, cos_y * cos_x],
      ]
    )

    # Transform face keypoints using vectorized matrix multiplication
    self.face_kpts_draw = DEFAULT_FACE_KPTS_3D @ r_xyz.T
    self.face_kpts_draw[:, 2] = self.face_kpts_draw[:, 2] * (1.0 - self.dm_fade_state) + 8 * self.dm_fade_state

    # Pre-calculate the transformed keypoints
    kp_depth = (self.face_kpts_draw[:, 2] - 8) / 120.0 + 1.0
    self.face_keypoints_transformed = self.face_kpts_draw[:, :2] * kp_depth[:, None]

    # Pre-calculate all drawing elements
    self._pre_calculate_drawing_elements()

  def _pre_calculate_drawing_elements(self):
    """Pre-calculate all drawing elements based on the current rectangle"""
    # Calculate icon position (bottom-left or bottom-right)
    width, height = self._rect.width, self._rect.height
    offset = UI_BORDER_SIZE + BTN_SIZE // 2
    self.position_x = self._rect.x + (width - offset if self.is_rhd else offset)
    self.position_y = self._rect.y + height - offset

    # Pre-calculate the face lines positions
    positioned_keypoints = self.face_keypoints_transformed + np.array([self.position_x, self.position_y])
    for i in range(len(positioned_keypoints)):
      self.face_lines[i].x = positioned_keypoints[i][0]
      self.face_lines[i].y = positioned_keypoints[i][1]

    # Calculate arc dimensions based on head rotation
    delta_x = -self.driver_pose_sins[1] * ARC_LENGTH / 2.0  # Horizontal movement
    delta_y = -self.driver_pose_sins[0] * ARC_LENGTH / 2.0  # Vertical movement

    # Horizontal arc
    h_width = abs(delta_x)
    self.h_arc_data = self._calculate_arc_data(
      delta_x, h_width, self.position_x, self.position_y - ARC_LENGTH / 2,
      self.driver_pose_sins[1], self.driver_pose_diff[1], is_horizontal=True
    )

    # Vertical arc
    v_height = abs(delta_y)
    self.v_arc_data = self._calculate_arc_data(
      delta_y, v_height, self.position_x - ARC_LENGTH / 2, self.position_y,
      self.driver_pose_sins[0], self.driver_pose_diff[0], is_horizontal=False
    )

  def _calculate_arc_data(
    self, delta: float, size: float, x: float, y: float, sin_val: float, diff_val: float, is_horizontal: bool
  ):
    """Calculate arc data and pre-compute arc points."""
    if size <= 0:
      return None

    thickness = ARC_THICKNESS_DEFAULT + ARC_THICKNESS_EXTEND * min(1.0, diff_val * 5.0)
    start_angle = (90 if sin_val > 0 else -90) if is_horizontal else (0 if sin_val > 0 else 180)
    x = min(x + delta, x) if is_horizontal else x
    y = y if is_horizontal else min(y + delta, y)

    arc_data = ArcData(
      x=x,
      y=y,
      width=size if is_horizontal else ARC_LENGTH,
      height=ARC_LENGTH if is_horizontal else size,
      thickness=thickness,
    )

    # Pre-calculate arc points
    angles = ARC_ANGLES + np.deg2rad(start_angle)

    center_x = x + arc_data.width / 2
    center_y = y + arc_data.height / 2
    radius_x = arc_data.width / 2
    radius_y = arc_data.height / 2

    x_coords = center_x + np.cos(angles) * radius_x
    y_coords = center_y - np.sin(angles) * radius_y

    arc_lines = self.h_arc_lines if is_horizontal else self.v_arc_lines
    for i, (x_coord, y_coord) in enumerate(zip(x_coords, y_coords, strict=True)):
      arc_lines[i].x = x_coord
      arc_lines[i].y = y_coord

    return arc_data
