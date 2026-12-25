import raylib_nb as rl

from openpilot.common.qrcode import make_texture
from openpilot.common.swaglog import cloudlog
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import IconButton

BACKGROUND = rl.Color(224, 224, 224, 255)
MARGIN = 70


class CodePage(Widget):
  """The 3X: a text as a code for a phone, with a few words beside it."""

  def __init__(self, title: str, words: list[str], data: str):
    super().__init__()
    self._title, self._words = title, words
    self._bold, self._normal = gui_app.font(FontWeight.SEMI_BOLD), gui_app.font(FontWeight.NORMAL)
    self._close = self._child(IconButton(gui_app.texture("icons/close.png", 80, 80)))
    self._close.set_click_callback(gui_app.pop_widget)
    try:
      self._texture = make_texture(data)
    except ValueError:
      cloudlog.exception("too long for a code")
      self._texture = None

  def _render(self, rect: rl.Rectangle):
    rl.clear_background(BACKGROUND)
    self._close.render(rl.Rectangle(rect.x + MARGIN - 20, rect.y + MARGIN - 20, 120, 120))
    size = rect.height - 2 * MARGIN
    x, y, width = rect.x + MARGIN, rect.y + MARGIN + 140, int(rect.width - size - 3 * MARGIN)
    for font, text, height, gap in ((self._bold, self._title, 75, 50), *((self._normal, words, 46, 34) for words in self._words)):
      lines = wrap_text(font, text, height, width)
      rl.draw_text_ex(font, "\n".join(lines), rl.Vector2(x, y), height, 0, rl.BLACK)
      y += len(lines) * height + gap
    if self._texture is not None:
      rl.draw_texture_pro(self._texture, rl.Rectangle(0, 0, self._texture.width, self._texture.height),
                          rl.Rectangle(rect.x + rect.width - MARGIN - size, rect.y + MARGIN, size, size), rl.Vector2(0, 0), 0, rl.WHITE)

  def __del__(self):
    if getattr(self, "_texture", None) is not None and self._texture.id != 0:
      rl.unload_texture(self._texture)
