import raylib_nb as rl

from openpilot.common.qrcode import make_texture
from openpilot.selfdrive.navigation.phone_code import CODE_S, ConnectPhone
from openpilot.selfdrive.ui.lib.warning_gate import driving_alert
from openpilot.selfdrive.ui.ui_state import device, ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.widgets.label import UnifiedLabel
from openpilot.system.ui.widgets.nav_widget import NavWidget

PAD = 14


class ConnectPhoneDialog(NavWidget):
  """The comma 4: the code that connects a phone to the page for sending places, to scan or to type. Swipe down to leave."""

  def __init__(self):
    super().__init__()
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))
    self._phone = ConnectPhone(ui_state.params)
    self._title = UnifiedLabel("connect a phone", 34, FontWeight.BOLD)
    self._words = UnifiedLabel("", 25, FontWeight.ROMAN, text_color=rl.Color(255, 255, 255, 205))
    self._digits = UnifiedLabel("", 62, FontWeight.BOLD)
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
    super()._update_state()
    if driving_alert() and not self.is_dismissing:
      self.dismiss()  # it covers the whole screen
    if self._phone.update():
      self._drop_texture()
      if self._phone.link is not None:
        self._texture = make_texture(self._phone.link)
    self._digits.set_text("")
    if self._phone.connected:
      self._title.set_text("phone connected")
      self._words.set_text("Swipe down to close this.")
    elif self._phone.address is None:
      self._title.set_text("connect a phone")
      self._words.set_text("First connect this comma to your phone's hotspot, or to the Wi-Fi your phone is on.")
    else:
      self._title.set_text("connect a phone")
      self._words.set_text("Scan this, or type the code in the app:")
      self._digits.set_text(self._phone.digits)

  def _render(self, rect: rl.Rectangle):
    size = 0.0
    if self._texture is not None:
      dots = self._texture.width // 10
      size = float(dots * max(1, int(rect.height - 2) // dots))  # whole pixels
      place = rl.Rectangle(int(rect.x + rect.width - size), int(rect.y + (rect.height - size) / 2), size, size)
      rl.draw_texture_pro(self._texture, rl.Rectangle(0, 0, self._texture.width, self._texture.height), place, rl.Vector2(0, 0), 0, rl.WHITE)
    x, width = rect.x + PAD, rect.width - size - 2 * PAD
    self._title.render(rl.Rectangle(x, rect.y + 24, width, 42))
    self._words.render(rl.Rectangle(x, rect.y + 70, width, 100))
    self._digits.render(rl.Rectangle(x, rect.y + 146, width, 70))
