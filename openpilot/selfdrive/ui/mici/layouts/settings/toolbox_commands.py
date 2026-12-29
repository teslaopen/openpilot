"""Service commands (Toolbox through comma), comma 4 (536x240).

Same commands, gates and logic as the comma 3X page; short text for the
small screen. Flagship first: clear BMS_u029. Swipe down to close.
"""
import raylib_nb as rl

from opendbc.car.tesla.preap.nap_params import NAPParamKeys
from openpilot.common.params import Params
from openpilot.selfdrive.ui.layouts.settings.abs_sniff import live_speed_mph
from openpilot.selfdrive.ui.lib.toolbox_commands import (
  COMMANDS, CommandSession, DiagnosticChannel, DiagnosticLog, TransmitBlocked, why_not_yet)
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.nav_widget import NavWidget

WHITE = rl.Color(255, 255, 255, 230)
MUTED = rl.Color(0xAA, 0xAA, 0xAA, 255)
GREEN = rl.Color(80, 200, 110, 255)
AMBER = rl.Color(255, 180, 60, 255)
RED = rl.Color(240, 80, 80, 255)
MARGIN = 20


class ToolboxCommandsLayoutMici(NavWidget):
  def __init__(self):
    super().__init__()
    self.set_rect(rl.Rectangle(0, 0, gui_app.width, gui_app.height))
    self._params = Params()
    self._index = 0
    self._log = None
    self._channel = None
    self._status = ""
    self._bold = gui_app.font(FontWeight.BOLD)
    self._roman = gui_app.font(FontWeight.ROMAN)
    self._session = self._new_session()
    self._prev_btn = self._child(Button("<", lambda: self._move(-1), font_size=30, border_radius=18))
    self._next_btn = self._child(Button(">", lambda: self._move(1), font_size=30, border_radius=18))
    self._action_btn = self._child(Button(lambda: self._action_label(), self._on_action,
                                          font_size=26, font_weight=FontWeight.BOLD,
                                          button_style=ButtonStyle.PRIMARY, border_radius=18))

  def _setting_on(self) -> bool:
    return self._params.get_bool(NAPParamKeys.DIAGNOSTIC_COMMANDS)

  def _new_session(self) -> CommandSession:
    return CommandSession(COMMANDS[self._index], speed_mph_fn=live_speed_mph,
                          setting_on_fn=self._setting_on,
                          sender=self._send, log_fn=self._log_write)

  def _send(self, address, frame):
    if self._channel is None:
      self._channel = DiagnosticChannel(self._ensure_log())
    self._channel.send(address, frame)

  def _ensure_log(self):
    if self._log is None:
      self._log = DiagnosticLog()
    return self._log

  def _log_write(self, record):
    self._ensure_log().write(record)

  def _move(self, step):
    self._index = (self._index + step) % len(COMMANDS)
    self._session = self._new_session()
    self._status = ""

  def _action_label(self) -> str:
    cmd = COMMANDS[self._index]
    if not cmd.sendable:
      return "cannot send yet"
    if not self._setting_on():
      return "setting is off"
    if self._session._confirmations_done < cmd.confirmations:
      return f"confirm parked {self._session._confirmations_done}/{cmd.confirmations}"
    return "send parked"

  def _on_action(self):
    cmd = COMMANDS[self._index]
    if not cmd.sendable:
      self._status = why_not_yet(cmd)
      return
    if self._session._confirmations_done < cmd.confirmations:
      self._status = "confirmed — tap send" if self._session.confirm() else "refused: setting on + Park first"
      return
    try:
      frames = self._session.transmit()
      self._status = f"sent {len(frames)} to 0x{cmd.address:03X}, watching for answer"
      self._session = self._new_session()
    except TransmitBlocked as exc:
      self._status = f"not sent: {exc}"

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None, max_lines=None):
    font = font or self._roman
    lines = wrap_text(font, text, size, int(width)) if width else [text]
    if max_lines:
      lines = lines[:max_lines]
    for line in lines:
      extent = measure_text_cached(font, line, size)
      rl.draw_text_ex(font, line, rl.Vector2(x, y), size, 0, color)
      y += extent.y + 2
    return y

  def _render(self, _):
    if self._channel is not None:
      try:
        self._channel.poll()
      except Exception:
        pass
    cmd = COMMANDS[self._index]
    width = self._rect.width - 2 * MARGIN
    y = self._text(f"service commands {self._index + 1}/{len(COMMANDS)}", MARGIN, 6, 22, MUTED, self._bold)
    y = self._text(cmd.name, MARGIN, y, 27, WHITE, self._bold, width=width, max_lines=2)
    addr = f"0x{cmd.address:03X}" if cmd.address is not None else "no address"
    y = self._text(f"{addr} · {cmd.risk}", MARGIN, y, 21, AMBER if cmd.group == "possible" else RED)
    body = self._status or (cmd.warning or why_not_yet(cmd))
    y = self._text(body, MARGIN, y, 21, RED if cmd.warning and not self._status else MUTED,
                   width=width, max_lines=3)
    if self._channel is not None:
      self._text(self._channel.last_response_text(), MARGIN, y, 20, GREEN, width=width, max_lines=1)
    self._prev_btn.render(rl.Rectangle(MARGIN, 176, 70, 52))
    self._action_btn.render(rl.Rectangle(MARGIN + 82, 176, width - 164, 52))
    self._next_btn.render(rl.Rectangle(MARGIN + width - 70, 176, 70, 52))
