import numpy as np
import raylib_nb as rl

from msgq.visionipc import VisionIpcClient
from openpilot.cereal.visionipc import VisionStreamType
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.navigation.lane_words import title, which_lane
from openpilot.selfdrive.navigation.renderer import EGO, ROUTE_INTENSITY, SIZE
from openpilot.selfdrive.ui.lib.calm import TEXT, calm
from openpilot.selfdrive.ui.lib.navigation import draw_lanes, draw_maneuver_arrow, format_distance, format_remaining, lane_call, lane_note, off_route, routing
from openpilot.selfdrive.ui.lib.phone_key import ASK, CODE, CONNECTED, PhoneCode, draw_code_sign
from openpilot.selfdrive.ui.onroad.cameraview import CONNECTION_RETRY_INTERVAL
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, MousePos, TextAlignment, TextAlignmentVertical
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import UnifiedLabel, gui_label

PANEL_WIDTH = 261
KEY_HEIGHT = 44
KEY_SIZE, KEY_X, KEY_TOP = 56, 204, 8  # without a destination: between MAX and the own speed
TAP_ROOM = 20  # a finger that moved further swiped
STALE_SECONDS = 3
LANES_HEIGHT = 52
MARKER_MARGIN = 18  # pixels kept below the ego so its marker stays visible

# Recolor the model's grayscale frame for people: dim the white roads and make the grey route pop. Only the route's
# exact level (and its neighbors) is recolored, so antialiased road edges passing through that grey stay grey.
MAP_COLORS = np.repeat(np.round(np.arange(256) * 0.45).astype(np.uint8)[:, None], 3, axis=1)
MAP_COLORS[ROUTE_INTENSITY - 1:ROUTE_INTENSITY + 2] = (72, 235, 132)


class NavigationPanel(Widget):
  """Turn instructions around the map frames mapsd publishes for the model. While there is no route, a tap shows the code
  that connects a phone in the panel's place, so the road and its alerts stay as they are."""

  def __init__(self):
    super().__init__()
    self.code = PhoneCode()
    self._words_label = UnifiedLabel('', 24, FontWeight.MEDIUM, rl.WHITE)
    self._pressed_at: MousePos | None = None
    self._consumed_touch = False
    self._client = VisionIpcClient('mapsd', VisionStreamType.VISION_STREAM_MAP, True)
    self._last_connect = 0.0
    self._frame_time = 0.0
    self._texture = None
    self._eta_label = UnifiedLabel('', 34, FontWeight.BOLD, rl.WHITE, scroll=True)
    self._road_label = UnifiedLabel('', 28, FontWeight.BOLD, rl.WHITE, alignment_vertical=TextAlignmentVertical.MIDDLE)
    self._accent = rl.Color(155, 230, 185, 255)
    self._muted = rl.Color(162, 175, 185, 255)

  def _update_state(self):
    if not self._client.is_connected():
      if rl.get_time() - self._last_connect < CONNECTION_RETRY_INTERVAL:
        return
      self._last_connect = rl.get_time()
      if not self._client.connect(False) or not self._client.num_buffers:
        return
      self._unload_texture()
      self._texture = rl.load_texture_from_image(rl.Image(None, SIZE, SIZE, 1, rl.PixelFormat.PIXELFORMAT_UNCOMPRESSED_R8G8B8))
    frame = self._client.recv(timeout_ms=0)
    if frame is not None and self._texture is not None:
      gray = np.frombuffer(frame.data, dtype=np.uint8, count=SIZE * SIZE)
      rl.update_texture(self._texture, MAP_COLORS[gray])
      # Without a usable map, mapsd publishes black frames with a zero timestamp.
      self._frame_time = rl.get_time() if self._client.timestamp_sof else 0.0

  @property
  def routing(self):
    return routing()

  @property
  def map_ready(self):
    return self._texture is not None and 0 <= rl.get_time() - self._frame_time < STALE_SECONDS

  def _draw_status(self, rect):
    """What the map is waiting on, in place of the map."""
    statuses = (
      ('GPS fix', latest_gps_source(ui_state.sm) is not None),
      ('Route', self.routing),
      ('Map frames', self.map_ready),
    )
    for i, (name, ok) in enumerate(statuses):
      gui_label(rl.Rectangle(rect.x + 10, rect.y + 12 + i * 28, rect.width - 20, 26), f'{name}: {"yes" if ok else "no"}', 22,
                self._accent if ok else self._muted, FontWeight.MEDIUM, alignment_vertical=TextAlignmentVertical.TOP)

  def _draw_next_road(self, rect, text, below: int = 0):
    """The road to turn onto, in place of the map, with the credit OpenStreetMap asks for."""
    if below:  # one line, the lanes are above it
      gui_label(rl.Rectangle(rect.x + 10, rect.y + below, rect.width - 20, rect.height - below - 28), text, 26, calm.tone(rl.WHITE, TEXT), FontWeight.BOLD)
    else:
      self._road_label.set_text(text)
      self._road_label.render(rl.Rectangle(rect.x + 10, rect.y + 4, rect.width - 20, rect.height - 30))
    gui_label(rl.Rectangle(rect.x + 10, rect.y + rect.height - 26, rect.width - 20, 22), 'Data: OpenStreetMap', 18, self._muted, FontWeight.MEDIUM)

  def _draw_lane_row(self, rect, call, lanes):
    """The lane to be in, along the top of the map or of the road's name."""
    row = rl.Rectangle(rect.x, rect.y, rect.width, LANES_HEIGHT)
    rl.draw_rectangle_rec(row, rl.Color(7, 13, 18, 235))
    if len(lanes):
      draw_lanes(row, lanes, self._accent, self._muted, rl.Color(162, 175, 185, 90))
    else:
      gui_label(rl.Rectangle(row.x + 10, row.y, row.width - 20, row.height), which_lane(call, lanes).split(', ')[0], 32, self._accent, FontWeight.BOLD)

  def hide_event(self):
    super().hide_event()
    self.code.close()

  def consumed_touch(self) -> bool:
    consumed, self._consumed_touch = self._consumed_touch, False
    return consumed

  def _handle_mouse_press(self, pos: MousePos):
    self._pressed_at = pos

  def _handle_mouse_release(self, pos: MousePos):
    start, self._pressed_at = self._pressed_at, None
    if start is None or abs(pos.x - start.x) > TAP_ROOM or abs(pos.y - start.y) > TAP_ROOM or (self.routing and not self.code.is_open):
      return
    self._consumed_touch = True
    if not self.code.is_open:
      self.code.open()
    elif self.code.stage == ASK and rl.check_collision_point_rec(rl.Vector2(pos.x, pos.y), self._key_rect(self._rect)):
      self.code.turn_on()
    else:
      self.code.close()

  @staticmethod
  def _key_rect(rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(rect.x + 8, rect.y + rect.height - KEY_HEIGHT - 4, rect.width - 16, KEY_HEIGHT)

  def _draw_key(self, text: str, sign: bool) -> None:
    key = self._key_rect(self._rect)
    rl.draw_rectangle_rounded(key, 0.35, 10, rl.Color(255, 255, 255, 60 if self.is_pressed else 30))
    if sign:
      draw_code_sign(key.x + 12, key.y + 11, 2, rl.WHITE)
    gui_label(rl.Rectangle(key.x + (44 if sign else 0), key.y, key.width - (52 if sign else 0), key.height), text, 23, calm.tone(rl.WHITE, TEXT),
              FontWeight.SEMI_BOLD, alignment=TextAlignment.LEFT if sign else TextAlignment.CENTER)

  def _render_code(self, rect: rl.Rectangle) -> None:
    """To scan or to type. A tap closes it."""
    stage, texture = self.code.stage, self.code.texture
    if stage == CODE and texture is not None:
      dots = texture.width // 10
      size = dots * (int(rect.height - 44) // dots)
      rl.draw_texture_pro(texture, rl.Rectangle(0, 0, texture.width, texture.height),
                          rl.Rectangle(int(rect.x + (rect.width - size) / 2), int(rect.y + 6), size, size), rl.Vector2(0, 0), 0, calm.tone(rl.WHITE, TEXT))
      gui_label(rl.Rectangle(rect.x, rect.y + size + 6, rect.width, rect.height - size - 8), self.code.digits, 40, calm.tone(rl.WHITE, TEXT),
                FontWeight.BOLD, alignment=TextAlignment.CENTER)
      return
    title, words = {
      ASK: ('Connect a phone', 'Sending places from a phone is off. Phones on the same Wi-Fi or hotspot connect with a code.'),
      CONNECTED: ('Phone connected', 'It can send places now.'),
    }.get(stage, ('Connect a phone', "First connect this comma to your phone's hotspot, or to the Wi-Fi your phone is on."))
    gui_label(rl.Rectangle(rect.x + 12, rect.y + 14, rect.width - 24, 34), title, 28, calm.tone(rl.WHITE, TEXT), FontWeight.BOLD)
    self._words_label.set_text(words)
    self._words_label.render(rl.Rectangle(rect.x + 12, rect.y + 56, rect.width - 24, 130))
    if stage == ASK:
      self._draw_key('Turn on', sign=False)

  def _render(self, rect):
    x, y = rect.x, rect.y
    rl.draw_rectangle_rec(rect, rl.Color(7, 13, 18, 255))
    if self.code.is_open:
      self._render_code(rect)
      return
    instruction, call = ui_state.sm['navInstruction'], lane_call()
    if self.routing:
      draw_maneuver_arrow(x + 31, y + 30, instruction.maneuverModifier, 1.4, self._accent)
      gui_label(rl.Rectangle(x+64, y+11, rect.width-72, 40), format_distance(max(0, instruction.maneuverDistance)), 34,
                calm.tone(rl.WHITE, TEXT), FontWeight.BOLD, alignment_vertical=TextAlignmentVertical.TOP)
    else:
      gui_label(rl.Rectangle(x+12, y+18, rect.width-24, 30), 'Finding new route' if off_route() else 'Waiting for route', 26,
                calm.tone(rl.WHITE, TEXT), FontWeight.BOLD, alignment_vertical=TextAlignmentVertical.TOP)
    map_rect = rl.Rectangle(x+8, y+61, rect.width-16, rect.height-111)
    rl.draw_rectangle_rec(map_rect, rl.BLACK)
    if self._texture is not None and self.map_ready:
      # A 1:1 crop of the model's frame, centered horizontally with the ego near the bottom.
      width, height = min(map_rect.width, SIZE), min(map_rect.height, SIZE)
      source = rl.Rectangle((SIZE - width) // 2, min(SIZE - height, max(0, EGO[1] + MARKER_MARGIN - height)), width, height)
      target = rl.Rectangle(map_rect.x + (map_rect.width - width) / 2, map_rect.y + map_rect.height - height, width, height)
      rl.draw_texture_pro(self._texture, source, target, rl.Vector2(0, 0), 0, rl.WHITE)
    elif self.routing and (instruction.maneuverPrimaryText or call is not None):
      text = title(call) if call is not None and (call.kind == 'passed' or not instruction.maneuverPrimaryText) else instruction.maneuverPrimaryText
      self._draw_next_road(map_rect, text, LANES_HEIGHT if call is not None else 0)
    else:
      self._draw_status(map_rect)
    if call is not None:
      self._draw_lane_row(map_rect, call, instruction.lanes)
    if self.routing:
      note = lane_note(call) if call is not None else ''
      if note:
        gui_label(rl.Rectangle(x+12, y+rect.height-45, rect.width-24, 40), note, 28, calm.tone(rl.WHITE, TEXT), FontWeight.BOLD)
      else:
        self._eta_label.set_text(format_remaining(instruction))
        self._eta_label.render(rl.Rectangle(x+9, y+rect.height-45, rect.width-18, 40))
    else:
      self._draw_key('Connect a phone', sign=True)

  def _unload_texture(self):
    if self._texture:
      rl.unload_texture(self._texture)
      self._texture = None

  def close(self):
    self._unload_texture()


class PhoneKey(Widget):
  """The way to the code while Navigation is on and there is no destination yet: then the panel isn't there."""

  def __init__(self, code: PhoneCode):
    super().__init__()
    self._code = code
    self._pressed_at: MousePos | None = None
    self._consumed_touch = False

  @staticmethod
  def place(content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(content_rect.x + KEY_X, content_rect.y + KEY_TOP, KEY_SIZE, KEY_SIZE)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    r = self._rect
    return rl.Rectangle(r.x - 16, r.y - KEY_TOP, r.width + 32, r.height + KEY_TOP + 16)

  def consumed_touch(self) -> bool:
    consumed, self._consumed_touch = self._consumed_touch, False
    return consumed

  def _handle_mouse_press(self, pos: MousePos):
    self._pressed_at = pos

  def _handle_mouse_release(self, pos: MousePos):
    start, self._pressed_at = self._pressed_at, None
    if start is not None and abs(pos.x - start.x) <= TAP_ROOM and abs(pos.y - start.y) <= TAP_ROOM:
      self._consumed_touch = True
      self._code.open()

  def _render(self, rect: rl.Rectangle):
    rl.draw_rectangle_rounded(rect, 0.3, 10, rl.Color(0, 0, 0, 150))
    if self.is_pressed:
      rl.draw_rectangle_rounded(rect, 0.3, 10, rl.Color(255, 255, 255, 60))
    rl.draw_rectangle_rounded_lines_ex(rect, 0.3, 10, 2, rl.Color(255, 255, 255, 75))
    draw_code_sign(rect.x + 12, rect.y + 12, 3, calm.tone(rl.WHITE, TEXT))
