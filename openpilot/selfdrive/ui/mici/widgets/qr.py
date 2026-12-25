import raylib_nb as rl

from openpilot.common.swaglog import cloudlog
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import Label
from openpilot.system.ui.widgets.nav_widget import NavWidget
from openpilot.common.qrcode import make_texture


class QR(Widget):
  def __init__(self, url: str, width: int = 170):
    super().__init__()
    self._url = url

    self._texture = self._generate_qr_code()

    self.set_rect(rl.Rectangle(0, 0, width, width))
    self._error = Label("QR Code Error", font_size=30, font_weight=FontWeight.BOLD, text_color=rl.RED)

  def _generate_qr_code(self):
    try:
      return make_texture(self._url, inverted=True)
    except Exception as e:
      cloudlog.warning(f"QR code generation failed: {e}")
      return None

  def _render(self, rect: rl.Rectangle):
    if not self._texture:
      self._error.render(rect)
      return
    scale = rect.height / self._texture.height
    pos = rl.Vector2(round(rect.x), round(rect.y))
    rl.draw_texture_ex(self._texture, pos, 0.0, scale, rl.WHITE)

  def __del__(self):
    if self._texture and self._texture.id != 0:
      rl.unload_texture(self._texture)


class CodeDialog(NavWidget):
  """The comma 4: a text as a code for a phone, as large as the screen allows. Swipe down to leave."""

  def __init__(self, title: str, subtitle: str, data: str):
    super().__init__()
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))
    self._title = Label(title, font_size=48, font_weight=FontWeight.BOLD)
    self._subtitle = Label(subtitle, font_size=30, font_weight=FontWeight.ROMAN)
    try:
      self._texture = make_texture(data)  # dark on white, unlike above: a long text has small dots, and every phone reads this one
    except ValueError:
      cloudlog.exception("too long for a code")
      self._texture = None

  def _render(self, rect: rl.Rectangle):
    if self._texture is None:
      size = 0.0
      self._subtitle.set_text("too long for a code")
    else:
      dots = self._texture.width // 10
      size = float(dots * max(1, int(rect.height) // dots))  # whole pixels
      place = rl.Rectangle(int(rect.x + rect.width - size), int(rect.y + (rect.height - size) / 2), size, size)
      rl.draw_texture_pro(self._texture, rl.Rectangle(0, 0, self._texture.width, self._texture.height), place, rl.Vector2(0, 0), 0, rl.WHITE)
    left = rl.Rectangle(rect.x + 10, rect.y + 60, rect.width - size - 30, 60)
    self._title.render(left)
    self._subtitle.render(rl.Rectangle(left.x, left.y + 60, left.width, 40))

  def __del__(self):
    if getattr(self, "_texture", None) is not None and self._texture.id != 0:
      rl.unload_texture(self._texture)
