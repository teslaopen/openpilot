import numpy as np
import raylib_nb as rl
from openpilot.cereal import log
from openpilot.cereal.visionipc import VisionStreamType
from openpilot.selfdrive.ui import UI_BORDER_SIZE
from openpilot.selfdrive.ui.ui_state import ui_state, UIStatus
from openpilot.selfdrive.ui.lib.calm import BORDER, calm
from openpilot.selfdrive.ui.lib.calm_screen import CalmScreen
from openpilot.selfdrive.ui.onroad.alert_renderer import AlertRenderer
from openpilot.selfdrive.ui.onroad.can_signals import CanSignalsView
from openpilot.selfdrive.ui.onroad.driver_state import DriverStateRenderer
from openpilot.selfdrive.ui.onroad.dev_hud import DeveloperHud
from openpilot.selfdrive.ui.onroad.hud_renderer import HudRenderer
from openpilot.selfdrive.ui.onroad.live_tune import LiveTuneButton, LiveTunePanel
from openpilot.selfdrive.ui.onroad.lane_position import LanePositionControl
from openpilot.selfdrive.ui.onroad.mark_key import MarkKey
from openpilot.selfdrive.ui.onroad.model_renderer import ModelRenderer
from openpilot.selfdrive.ui.onroad.navigation import NavigationPanel, PhoneCard, PhoneKey
from openpilot.selfdrive.ui.onroad.quick_controls import BOTTOM, QuickControlsPanel
from openpilot.selfdrive.ui.onroad.cameraview import CameraView
from openpilot.selfdrive.ui.onroad.side_view import (QUICK_BOTTOM, SideViewHud, below_speed, dev_hud_rect, on_a_rail, road_rect, side_view_on,
                                                      tune_rect)
from openpilot.selfdrive.ui.onroad.speed_limit import SpeedLimitButton
from openpilot.selfdrive.ui.onroad.speed_limit_panel import SpeedLimitPanel
from openpilot.selfdrive.ui.onroad.status_line import StatusLineView
from openpilot.system.ui.lib.application import gui_app
from openpilot.common.transformations.camera import DEVICE_CAMERAS, DeviceCameraConfig, view_frame_from_device_frame
from openpilot.common.transformations.orientation import rot_from_euler

OpState = log.SelfdriveState.OpenpilotState
CALIBRATED = log.ExtrinsicsCalibration.Status.calibrated
NARROW_ROAD_CAM = VisionStreamType.VISION_STREAM_NARROW_ROAD
WIDE_CAM = VisionStreamType.VISION_STREAM_WIDE_ROAD
DEFAULT_DEVICE_CAMERA = DEVICE_CAMERAS["tici", "ar0231"]

BORDER_COLORS = {
  UIStatus.DISENGAGED: rl.Color(0x12, 0x28, 0x39, 0xFF),  # Blue for disengaged state
  UIStatus.OVERRIDE: rl.Color(0x89, 0x92, 0x8D, 0xFF),  # Gray for override state
  UIStatus.ENGAGED: rl.Color(0x16, 0x7F, 0x40, 0xFF),  # Green for engaged state
}

CALM_BORDER_SIZE = 14
WIDE_CAM_MAX_SPEED = 5.0  # m/s (11 mph)
ROAD_CAM_MIN_SPEED = 10.0  # m/s (22 mph)
INF_POINT = np.array([1000.0, 0.0, 0.0])


class AugmentedRoadView(CameraView):
  def __init__(self, stream_type: VisionStreamType = VisionStreamType.VISION_STREAM_NARROW_ROAD):
    super().__init__("camerad", stream_type)
    self._set_placeholder_color(BORDER_COLORS[UIStatus.DISENGAGED])

    self.device_camera: DeviceCameraConfig | None = None
    self.view_from_calib = view_frame_from_device_frame.copy()
    self.view_from_wide_calib = view_frame_from_device_frame.copy()

    self._matrix_cache_key = (0, 0.0, 0.0, stream_type)
    self._cached_matrix: np.ndarray | None = None
    self._content_rect = rl.Rectangle()
    self._road_rect = rl.Rectangle()  # all of it, or what the side view's rails leave
    self._side_view = False

    self._calm_screen = CalmScreen()
    self.model_renderer = ModelRenderer()
    self._hud_renderer = HudRenderer()
    self._side_view_hud = SideViewHud()
    self.alert_renderer = AlertRenderer()
    self.driver_state_renderer = DriverStateRenderer(tap_to_toggle=True)
    self._lane_position = self._child(LanePositionControl())
    self._dev_hud = self._child(DeveloperHud())
    self._can_signals = self._child(CanSignalsView())
    self._status_line = self._child(StatusLineView())
    self._phone_card = self._child(PhoneCard())
    self._navigation = NavigationPanel(self._phone_card.code.open)
    self._phone_key = PhoneKey(self._phone_card.code.open)
    self._live_tune = self._child(LiveTunePanel())
    self._limit_panel = self._child(SpeedLimitPanel(covered=lambda: self._live_tune.is_open))
    self._speed_limit = self._child(SpeedLimitButton(self._tap_limit))
    self._live_tune_button = self._child(LiveTuneButton(self._live_tune))
    self.mark_key = self._child(MarkKey())
    self._quick_controls = self._child(QuickControlsPanel(self._live_tune.tune, self.driver_state_renderer.toggle))

  def _tap_limit(self) -> None:
    """The box while it is on. Its panel and the tuning panel have the same place, so only one is open."""
    if self._limit_panel.is_open:
      self._limit_panel.close()
      return
    if self._live_tune.is_open:
      self._live_tune.toggle()
    self._limit_panel.open()

  def _render(self, rect):
    # Only render when system is started to avoid invalid data access
    if not ui_state.started:
      return

    self._calm_screen.update()
    self._switch_stream_if_needed(ui_state.sm)

    # Update calibration before rendering
    self._update_calibration()

    # Create inner content area with border padding
    self._content_rect = rl.Rectangle(
      rect.x + UI_BORDER_SIZE,
      rect.y + UI_BORDER_SIZE,
      rect.width - 2 * UI_BORDER_SIZE,
      rect.height - 2 * UI_BORDER_SIZE,
    )
    self._side_view = side_view_on()
    self._road_rect = road_rect(self._content_rect) if self._side_view else self._content_rect

    # Enable scissor mode to clip all rendering within content rectangle boundaries
    # This creates a rendering viewport that prevents graphics from drawing outside the border
    border = self._border_size()  # a thinner one leaves more of the picture, everything on it stays in its place
    picture = rl.Rectangle(rect.x + border, rect.y + border, rect.width - 2 * border, rect.height - 2 * border)
    self._hud_renderer.header_rect = self._side_view_hud.header_rect = picture
    rl.begin_scissor_mode(int(picture.x), int(picture.y), int(picture.width), int(picture.height))

    # Render the base camera view, not where a rail covers it
    if self._side_view:
      seen = self._side_view_hud.see_through(self._road_rect, picture)
      rl.begin_scissor_mode(int(seen.x), int(seen.y), int(seen.width), int(seen.height))
    super()._render(self._road_rect)
    if self._side_view:
      rl.begin_scissor_mode(int(picture.x), int(picture.y), int(picture.width), int(picture.height))

    # Draw all UI overlays
    self.model_renderer.render(self._road_rect)
    if self._side_view:
      self._side_view_hud.picture_ends = self._picture_ends()
    (self._side_view_hud if self._side_view else self._hud_renderer).render(self._content_rect)
    if not self._side_view:  # it has these in its right rail
      self._status_line.render(self._content_rect)
    corner = dev_hud_rect(self._content_rect) if self._side_view else self._content_rect
    self._dev_hud.render(corner)
    if ui_state.can_signals:
      self._can_signals.render(self._can_signals.place(corner, self._dev_hud.top if self._dev_hud.is_visible else None))
    navigation_rect = self._navigation.place(self._content_rect, below_lane_position=self._lane_position.is_visible)
    if not self._phone_card.is_visible:
      self._navigation.render(navigation_rect)
    self.alert_renderer.render(self._content_rect)
    self.driver_state_renderer.render(self._content_rect)
    with calm.fading(calm.controls):
      self.mark_key.render(self.mark_key.place(self._road_rect, self.driver_state_renderer.is_rhd))
      if not self._phone_card.is_visible:  # it covers these, and they would still take the taps
        self._phone_key.render(self._phone_key.place(self._content_rect, self._road_rect))
        self._lane_position.render(self._lane_position.place(self._content_rect))
        self._quick_controls.render(self._quick_controls.place(self._content_rect, navigation_rect if self._navigation.is_visible else None,
                                                               QUICK_BOTTOM if self._side_view else BOTTOM))
    self._speed_limit.render(self._speed_limit.place(below_speed(self._content_rect) if self._side_view else self._content_rect))
    self._live_tune.render(self._live_tune.place(self._content_rect))
    self._limit_panel.render(self._limit_panel.place(self._content_rect))
    with calm.fading(1.0 if self._live_tune.is_open else calm.controls):
      self._live_tune_button.render(tune_rect(self._content_rect) if self._side_view else self._live_tune_button.place(self._content_rect))

    # Custom UI extension point - add custom overlays here
    # Use self._content_rect for positioning within camera bounds
    self._phone_card.render(self._phone_card.place(self._content_rect))

    # End clipping region
    rl.end_scissor_mode()

    # Draw colored border based on driving state
    self._draw_border(rect)

  def _handle_mouse_press(self, mouse_pos):
    if any(w.owns_touch(mouse_pos) for w in (self._lane_position, self._quick_controls, self._speed_limit, self._limit_panel, self._live_tune,
                                             self._live_tune_button, self.driver_state_renderer, self.mark_key, self._navigation, self._phone_key,
                                             self._phone_card)):
      return  # lane control / quick controls / speed limit button / tuning / driver face icon own this tap; do not open the sidebar
    if self._side_view and on_a_rail(self._content_rect, mouse_pos):
      return
    if self._click_callback is not None:
      self._click_callback()

  def _handle_mouse_release(self, _):
    # We only call click callback on press
    pass

  def _draw_border(self, rect: rl.Rectangle):
    size = self._border_size()
    rl.draw_rectangle_lines_ex(rect, size, rl.BLACK)
    border_roundness = 0.12
    border_color = calm.tone(BORDER_COLORS.get(ui_state.status, BORDER_COLORS[UIStatus.DISENGAGED]), BORDER)
    border_rect = rl.Rectangle(rect.x + size, rect.y + size, rect.width - 2 * size, rect.height - 2 * size)
    if size < UI_BORDER_SIZE:  # the picture's corners would show outside a thin line
      rl.draw_rectangle_rounded_lines_ex(border_rect, border_roundness, 10, 2 * UI_BORDER_SIZE, rl.BLACK)
    rl.draw_rectangle_rounded_lines_ex(border_rect, border_roundness, 10, size, border_color)

  def _picture_ends(self) -> tuple[float, float]:
    """Where the camera picture ends left and right: it is wider than the road's part of the screen. Without a picture there is
    nothing beyond that part."""
    road, matrix = self._road_rect, self._cached_matrix
    if self.frame is None or matrix is None:
      return road.x, road.x + road.width
    middle, half = road.x + road.width * (1 + matrix[0, 2]) / 2, road.width * matrix[0, 0] / 2
    return middle - half, middle + half

  @staticmethod
  def _border_size() -> int:
    return round(calm.mix(UI_BORDER_SIZE, CALM_BORDER_SIZE))

  def _switch_stream_if_needed(self, sm):
    if sm['carParams'].openpilotLongitudinalControl and WIDE_CAM in self.available_streams:
      v_ego = sm['carState'].vEgo
      if v_ego < WIDE_CAM_MAX_SPEED:
        target = WIDE_CAM
      elif v_ego > ROAD_CAM_MIN_SPEED:
        target = NARROW_ROAD_CAM
      else:
        # Hysteresis zone - keep current stream
        target = self.stream_type
    else:
      target = NARROW_ROAD_CAM

    if self.stream_type != target:
      self.switch_stream(target)

  def _update_calibration(self):
    # Update device camera if not already set
    sm = ui_state.sm
    if not self.device_camera and sm.seen['narrowRoadCameraState'] and sm.seen['deviceState']:
      self.device_camera = DEVICE_CAMERAS[(str(sm['deviceState'].deviceType), str(sm['narrowRoadCameraState'].sensor))]

    # Check if camera calibration data is available and valid
    if not (sm.updated["extrinsicsCalibration"] and sm.valid['extrinsicsCalibration']):
      return

    calib = sm['extrinsicsCalibration']
    if len(calib.rpyCalib) != 3 or calib.calStatus != CALIBRATED:
      return

    # Update view_from_calib matrix
    device_from_calib = rot_from_euler(calib.rpyCalib)
    self.view_from_calib = view_frame_from_device_frame @ device_from_calib

    # Update wide calibration if available
    if hasattr(calib, 'wideFromDeviceEuler') and len(calib.wideFromDeviceEuler) == 3:
      wide_from_device = rot_from_euler(calib.wideFromDeviceEuler)
      self.view_from_wide_calib = view_frame_from_device_frame @ wide_from_device @ device_from_calib

  def _calc_frame_matrix(self, rect: rl.Rectangle) -> np.ndarray:
    # Check if we can use cached matrix
    cache_key = (
      ui_state.sm.recv_frame['extrinsicsCalibration'],
      self._road_rect.width,
      self._road_rect.height,
      self.stream_type
    )
    if cache_key == self._matrix_cache_key and self._cached_matrix is not None:
      return self._cached_matrix

    # Get camera configuration
    device_camera = self.device_camera or DEFAULT_DEVICE_CAMERA
    is_wide_camera = self.stream_type == WIDE_CAM
    intrinsic = device_camera.wide_road.intrinsics if is_wide_camera else device_camera.narrow_road.intrinsics
    calibration = self.view_from_wide_calib if is_wide_camera else self.view_from_calib
    zoom = 2.0 if is_wide_camera else 1.1

    # Calculate transforms for vanishing point
    calib_transform = intrinsic @ calibration
    kep = calib_transform @ INF_POINT

    # Calculate center points and dimensions
    x, y = self._road_rect.x, self._road_rect.y
    w, h = self._road_rect.width, self._road_rect.height
    cx, cy = intrinsic[0, 2], intrinsic[1, 2]

    # Ensure zoom views the whole area
    zoom = max(zoom, w / (2 * cx), h / (2 * cy))

    # Calculate max allowed offsets with margins
    margin = 5
    max_x_offset = max(0.0, cx * zoom - w / 2 - margin)
    max_y_offset = max(0.0, cy * zoom - h / 2 - margin)

    # Calculate and clamp offsets to prevent out-of-bounds issues
    try:
      if abs(kep[2]) > 1e-6:
        x_offset = np.clip((kep[0] / kep[2] - cx) * zoom, -max_x_offset, max_x_offset)
        y_offset = np.clip((kep[1] / kep[2] - cy) * zoom, -max_y_offset, max_y_offset)
      else:
        x_offset, y_offset = 0, 0
    except (ZeroDivisionError, OverflowError):
      x_offset, y_offset = 0, 0

    # Cache the computed transformation matrix to avoid recalculations
    self._matrix_cache_key = cache_key
    self._cached_matrix = np.array([
      [zoom * 2 * cx / w, 0, -x_offset / w * 2],
      [0, zoom * 2 * cy / h, -y_offset / h * 2],
      [0, 0, 1.0]
    ])

    video_transform = np.array([
      [zoom, 0.0, (w / 2 + x - x_offset) - (cx * zoom)],
      [0.0, zoom, (h / 2 + y - y_offset) - (cy * zoom)],
      [0.0, 0.0, 1.0]
    ])
    self.model_renderer.set_transform(video_transform @ calib_transform)

    return self._cached_matrix


if __name__ == "__main__":
  gui_app.init_window("OnRoad Camera View")
  road_camera_view = AugmentedRoadView(NARROW_ROAD_CAM)
  gui_app.push_widget(road_camera_view)
  print("***press space to switch camera view***")
  try:
    for _ in gui_app.render():
      ui_state.update()
      if rl.is_key_released(rl.KeyboardKey.KEY_SPACE):
        if WIDE_CAM in road_camera_view.available_streams:
          stream = NARROW_ROAD_CAM if road_camera_view.stream_type == WIDE_CAM else WIDE_CAM
          road_camera_view.switch_stream(stream)
  finally:
    road_camera_view.close()
