import raylib_nb as rl

from openpilot.common.qrcode import make_texture
from openpilot.selfdrive.navigation.phone_code import CODE_S, ConnectPhone
from openpilot.selfdrive.ui.lib.warning_gate import driving_alert
from openpilot.selfdrive.ui.ui_state import device, ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import IconButton

BACKGROUND = rl.Color(224, 224, 224, 255)
MARGIN = 70


class ConnectPhonePage(Widget):
  """The 3X: the code that connects a phone to the page for sending places, to scan or to type."""

  def __init__(self):
    super().__init__()
    self._phone = ConnectPhone(ui_state.params)
    self._bold, self._normal = gui_app.font(FontWeight.BOLD), gui_app.font(FontWeight.NORMAL)
    self._close = self._child(IconButton(gui_app.texture("icons/close.png", 80, 80)))
    self._close.set_click_callback(gui_app.pop_widget)
    self._texture = None

  def show_event(self):
    super().show_event()
    self._phone.open()
    device.set_override_interactive_timeout(int(CODE_S))

  def hide_event(self):
    super().hide_event()
    self._phone.close()
    device.set_override_interactive_timeout(None)
    self._drop_texture()

  def _drop_texture(self):
    if self._texture is not None and self._texture.id != 0:
      rl.unload_texture(self._texture)
    self._texture = None

  def _update_state(self):
    if driving_alert() and gui_app.get_active_widget() is self:
      gui_app.pop_widget()  # it covers the whole screen
      return
    if self._phone.update():
      self._drop_texture()
      if self._phone.link is not None:
        self._texture = make_texture(self._phone.link)

  def _words(self) -> list[tuple[rl.Font, str, int, int]]:
    if self._phone.connected:
      return [(self._bold, "Phone connected", 75, 50), (self._normal, "You can close this. To connect another phone, scan the code with that one.", 46, 34)]
    if self._phone.address is None:
      return [(self._bold, "Connect a phone", 75, 50),
              (self._normal, "First connect this comma to your phone's hotspot, or to the Wi-Fi your phone is on. The code comes up here by itself.", 46, 34)]
    return [(self._bold, "Connect a phone", 75, 40),
            (self._normal, "Scan this with your phone's camera, or type this code in the app:", 46, 30),
            (self._bold, self._phone.digits, 130, 30),
            (self._normal, f"Without the camera: {self._phone.address['name']}", 38, 0)]

  def _render(self, rect: rl.Rectangle):
    rl.clear_background(BACKGROUND)
    self._close.render(rl.Rectangle(rect.x + MARGIN - 20, rect.y + MARGIN - 20, 120, 120))
    size = rect.height - 2 * MARGIN
    x, y, width = rect.x + MARGIN, rect.y + MARGIN + 140, int(rect.width - size - 3 * MARGIN)
    for font, text, height, gap in self._words():
      lines = wrap_text(font, text, height, width)
      rl.draw_text_ex(font, "\n".join(lines), rl.Vector2(x, y), height, 0, rl.BLACK)
      y += len(lines) * height + gap
    if self._texture is not None:
      rl.draw_texture_pro(self._texture, rl.Rectangle(0, 0, self._texture.width, self._texture.height),
                          rl.Rectangle(rect.x + rect.width - MARGIN - size, rect.y + MARGIN, size, size), rl.Vector2(0, 0), 0, rl.WHITE)
