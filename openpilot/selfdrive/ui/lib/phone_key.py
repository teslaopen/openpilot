"""The key on the driving screen that shows the code to connect a phone, for the 3X and the comma 4. Each draws it its own way.

The code never covers the road view as a whole, and an alert the driver has to see always comes first: hidden_by_alert().
It goes away by itself, and a code only counts while it is on the screen."""
import time

import raylib_nb as rl

from openpilot.cereal import log
from openpilot.common.qrcode import make_texture
from openpilot.selfdrive.navigation.phone_code import PARAM_ON, ConnectPhone, switch
from openpilot.selfdrive.ui.lib.warning_gate import driving_alert
from openpilot.selfdrive.ui.onroad.alert_renderer import get_alert, is_banner
from openpilot.selfdrive.ui.ui_state import ui_state

CLOSE_AFTER_S = 120.0
CONNECTED_S = 4.0  # how long it says so

ASK, NO_WIFI, CODE, CONNECTED = 'ask', 'no wifi', 'code', 'connected'

AlertSize = log.SelfdriveState.AlertSize


def hidden_by_alert() -> bool:
  """Everything but a small notice, which has its place below the code on the 3X."""
  alert = get_alert(ui_state.sm)
  return driving_alert() or (alert is not None and (alert.size != AlertSize.small or is_banner(alert.alert_type)))


class PhoneCode:
  def __init__(self):
    self._phone = ConnectPhone(ui_state.params, CLOSE_AFTER_S + 10)  # also when the driving screen goes away without a word
    self._opened = 0.0
    self._connected = 0.0
    self._asking = False
    self.is_open = False
    self.texture: rl.Texture | None = None

  def open(self) -> None:
    """Sending places may still be off. That opens a way in to the comma, so it takes a second tap: turn_on()."""
    self.is_open, self._opened, self._connected = True, time.monotonic(), 0.0
    self._asking = not ui_state.params.get_bool(PARAM_ON)
    if not self._asking:
      self._phone.open()

  def turn_on(self) -> None:
    switch(ui_state.params, True)
    self.open()

  def close(self) -> None:
    if self.is_open and not self._asking:
      self._phone.close()
    self.is_open = False
    self._drop_texture()

  def update(self) -> None:
    """Every frame of the driving screen."""
    if not self.is_open:
      return
    now = time.monotonic()
    if now - self._opened > CLOSE_AFTER_S or (self._connected and now - self._connected > CONNECTED_S) or not ui_state.navigation_enabled:
      self.close()
      return
    if self._asking:
      return
    if self._phone.update():
      self._drop_texture()
    if self.stage == CONNECTED:
      self._connected = self._connected or now
    elif self.stage == CODE and self.texture is None:
      self.texture = make_texture(self._phone.link)

  @property
  def stage(self) -> str:
    if self._asking:
      return ASK
    return CONNECTED if self._phone.connected else NO_WIFI if self._phone.address is None else CODE

  @property
  def digits(self) -> str:
    return self._phone.digits

  def _drop_texture(self) -> None:
    if self.texture is not None and self.texture.id != 0:
      rl.unload_texture(self.texture)
    self.texture = None


def draw_code_sign(x: float, y: float, dot: float, color: rl.Color) -> None:
  """A small picture of a code to scan, 11 dots wide."""
  for cx, cy in ((0, 0), (7, 0), (0, 7)):
    rl.draw_rectangle_lines_ex(rl.Rectangle(x + cx * dot, y + cy * dot, 4 * dot, 4 * dot), dot, color)
  for cx, cy in ((5, 0), (5, 2), (0, 5), (2, 5), (5, 5), (7, 5), (10, 5), (6, 7), (8, 7), (10, 7), (7, 9), (5, 9), (9, 9), (6, 10), (10, 10)):
    rl.draw_rectangle_rec(rl.Rectangle(x + cx * dot, y + cy * dot, dot, dot), color)
