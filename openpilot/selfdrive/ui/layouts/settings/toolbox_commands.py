"""Service commands (Toolbox through comma), comma 3X (2160x1080).

Opened from Settings > Developer. Flagship first: clear BMS_u029.
Sendable commands (known payload, whitelisted address, read/clear) send
parked only, setting on after its warning, per-command confirmation.
Everything else shows why it cannot run yet. Logic: ui/lib/toolbox_commands.py.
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
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle

BACKGROUND = rl.Color(0, 0, 0, 255)
WHITE = rl.Color(255, 255, 255, 255)
MUTED = rl.Color(170, 170, 170, 255)
GREEN = rl.Color(80, 200, 110, 255)
AMBER = rl.Color(255, 180, 60, 255)
RED = rl.Color(240, 80, 80, 255)
MARGIN = 60


class ToolboxCommandsPage(Widget):
  def __init__(self):
    super().__init__()
    self._params = Params()
    self._index = 0
    self._log = None
    self._channel = None
    self._status = ""
    self._bold = gui_app.font(FontWeight.BOLD)
    self._normal = gui_app.font(FontWeight.NORMAL)
    self._session = self._new_session()
    self._prev_btn = self._child(Button("Previous", lambda: self._move(-1), font_size=48))
    self._next_btn = self._child(Button("Next", lambda: self._move(1), font_size=48))
    self._action_btn = self._child(Button(lambda: self._action_label(), self._on_action,
                                          font_size=48, font_weight=FontWeight.BOLD,
                                          button_style=ButtonStyle.PRIMARY))
    self._close_btn = self._child(Button("Close", gui_app.pop_widget, font_size=48))

  @property
  def covers_screen(self) -> bool:
    return True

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
      return "Cannot send yet"
    if not self._setting_on():
      return "Setting is off"
    if self._session._confirmations_done < cmd.confirmations:
      return f"Confirm parked ({self._session._confirmations_done}/{cmd.confirmations})"
    return "Send parked"

  def _on_action(self):
    cmd = COMMANDS[self._index]
    if not cmd.sendable:
      self._status = why_not_yet(cmd)
      return
    if self._session._confirmations_done < cmd.confirmations:
      self._status = ("Parked and setting on: confirmed. Tap Send." if self._session.confirm()
                      else "Refused: turn the Service commands setting on and park, gear in Park.")
      return
    try:
      frames = self._session.transmit()
      self._status = f"Sent {len(frames)} frame(s) to 0x{cmd.address:03X}. Watching for an answer; log: {self._ensure_log().path}"
      self._session = self._new_session()  # confirmations do not carry over
    except TransmitBlocked as exc:
      self._status = f"Not sent: {exc}"

  def _text(self, text, x, y, size, color=WHITE, font=None, width=None):
    font = font or self._normal
    for line in (wrap_text(font, text, size, int(width)) if width else [text]):
      extent = measure_text_cached(font, line, size)
      rl.draw_text_ex(font, line, rl.Vector2(x, y), size, 0, color)
      y += extent.y + 6
    return y

  def _render(self, _):
    if self._channel is not None:
      try:
        self._channel.poll()
      except Exception:
        pass
    rl.draw_rectangle_rec(self._rect, BACKGROUND)
    cmd = COMMANDS[self._index]
    x = self._rect.x + MARGIN
    width = self._rect.width - 2 * MARGIN
    y = self._rect.y + 40
    y = self._text(f"Service commands (Toolbox through comma)  {self._index + 1}/{len(COMMANDS)}",
                   x, y, 52, MUTED, self._bold)
    y = self._text(cmd.name, x, y + 10, 72, WHITE, self._bold, width)
    addr = f"0x{cmd.address:03X}" if cmd.address is not None else "address unknown"
    y = self._text(f"{cmd.ecu} · {addr} · {cmd.risk} · evidence: {cmd.evidence.replace('_', ' ')}",
                   x, y + 6, 44, AMBER if cmd.group == "possible" else RED, width=width)
    y = self._text(cmd.what, x, y + 14, 46, WHITE, width=width)
    if cmd.warning:
      y = self._text("Warning: " + cmd.warning, x, y + 10, 46, RED, width=width)
    y = self._text(why_not_yet(cmd), x, y + 10, 46, GREEN if cmd.sendable else MUTED, width=width)
    if self._status:
      y = self._text(self._status, x, y + 10, 44, AMBER, width=width)
    if self._channel is not None:
      self._text("Answer: " + self._channel.last_response_text(), x, y + 10, 44, GREEN, width=width)
    button_y = self._rect.y + self._rect.height - 150
    self._prev_btn.render(rl.Rectangle(x, button_y, 340, 105))
    self._action_btn.render(rl.Rectangle(x + 370, button_y, 700, 105))
    self._next_btn.render(rl.Rectangle(x + 1100, button_y, 340, 105))
    self._close_btn.render(rl.Rectangle(x + width - 300, button_y, 300, 105))
