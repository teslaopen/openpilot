"""Live, one-step-at-a-time guided setup shared by comma 3X and comma 4."""
import time
from collections.abc import Callable

import raylib_nb as rl
from openpilot.cereal import log, messaging
from openpilot.common.nap_setup_state import PEDAL_INSTALLED, PEDAL_NONE, SetupSnapshot, epas_ui_ready, next_setup_step
from openpilot.common.params import Params
from openpilot.selfdrive.ui.layouts.settings.nap_content import SETUP_NAME
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, TextAlignmentVertical, gui_app
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.label import gui_label

GEARS = ("park", "drive", "neutral", "reverse", "unknown")
CALIBRATION = ("uncalibrated", "calibrated", "invalid", "recalibrating")


def known_name(value, names: tuple[str, ...]) -> str | None:
  """A message's enum value as one of these names. Looked up by name: it never equals the constant as a key of a dict."""
  name = str(value)
  return name if name in names else None


class SetupAdapter:
  def __init__(self):
    self.params = Params()
    self._cached_at = 0.0
    self._persistent = {}

  def _refresh_persistent(self):
    if time.monotonic() - self._cached_at < 0.5:
      return
    self._cached_at = time.monotonic()
    calibration = "unknown"
    calib_bytes = self.params.get("CalibrationParams")
    if calib_bytes:
      try:
        calibration = known_name(messaging.log_from_bytes(calib_bytes, log.Event).extrinsicsCalibration.calStatus, CALIBRATION) or "unknown"
      except Exception:
        pass
    self._persistent = {
      "epas_state": self.params.get("NAPSetupEpasState") or "unknown",
      "last_error": self.params.get("NAPSetupLastError") or "",
      "pedal_choice": self.params.get("NAPSetupPedalChoice") or "",
      "pedal_calibrated": self.params.get_bool("NAPPedalCalibDone"),
      "follow_choice": self.params.get("NAPSetupFollowChoice") or "",
      "camera_calibration": calibration,
      "safety_pages_seen": int(self.params.get("NAPSetupSafetyPages") or 0),
      "force_preap_opt_in": self.params.get_bool("NAPForcePreAP"),
    }

  def snapshot(self, park_confirmed: bool = False) -> SetupSnapshot:
    self._refresh_persistent()
    sm = ui_state.sm
    now = time.monotonic()
    pandas = sm["pandaStates"] if now - sm.recv_time["pandaStates"] < 2.0 else []
    panda = pandas[0] if len(pandas) else None
    fresh_car = sm.seen["carState"] and now - sm.recv_time["carState"] < 1.0
    cs = sm["carState"] if fresh_car else None
    cp = sm["carParams"] if sm.seen["carParams"] and now - sm.recv_time["carParams"] < 60.0 else None  # never authorize from a previous car
    return SetupSnapshot(
      panda_connected=panda is not None,
      ignition_line=bool(panda.ignitionLine) if panda else None,
      ignition_can=bool(panda.ignitionCan) if panda else None,
      voltage_mv=int(panda.voltage) if panda else None,
      car_state_fresh=fresh_car,
      fingerprint=cp.carFingerprint if cp and cp.carFingerprint else None,
      gear=known_name(cs.gearShifter, GEARS) if cs else None,
      speed_mps=float(cs.vEgoRaw) if cs else None,
      gas_pressed=bool(cs.gasPressed) if cs else None,
      engaged=ui_state.engaged,
      started=ui_state.started,
      can_valid=bool(cs.canValid) if cs else None,
      park_confirmed=park_confirmed,
      **self._persistent,
    )

  def epas_ready(self) -> bool:
    return epas_ui_ready(self.snapshot())


class GuidedSetup(Widget):
  """Full-screen renderer; actions are supplied by the device settings panel."""

  def __init__(self, actions: dict[str, Callable[[], None]]):
    super().__init__()
    self._adapter = SetupAdapter()
    self._actions = actions
    self._step = next_setup_step(SetupSnapshot())
    big = gui_app.big_ui()
    self._launched = False
    self._park_confirmed = False  # per setup run only, never persisted
    pad = 20 if big else 6
    self._primary = self._child(Button("", self._run_primary, font_size=52 if big else 24, button_style=ButtonStyle.PRIMARY, text_padding=pad))
    self._secondary = self._child(Button("", self._run_secondary, font_size=44 if big else 20, text_padding=pad))
    self._exit = self._child(Button("Exit setup", self._close, font_size=40 if big else 20, text_padding=pad))
    for button in (self._primary, self._secondary, self._exit):
      button.set_enabled(lambda: self.enabled)  # mici renders us under dialogs

  def show_event(self):
    super().show_event()
    self._park_confirmed = False  # re-confirm Park on every entry
    ui_state.nap_setup_active = True
    ui_state.nap_setup_stale_since = None

  def hide_event(self):
    self._park_confirmed = False
    ui_state.nap_setup_active = False
    super().hide_event()

  def _close(self):
    self._park_confirmed = False
    if gui_app.get_active_widget() is self:
      ui_state.nap_setup_active = False
      gui_app.pop_widget()

  def _dispatch(self, action: str):
    params = self._adapter.params
    if action == "exit":
      self._close()
    elif action == "confirm_park":
      self._park_confirmed = True
    elif action == "confirm_preap":
      # Explicit driver confirmation (audit S1-1): the only writer of the
      # persistent pre-AP opt-in. Manager/settings must never set it by default.
      params.put_bool("NAPForcePreAP", True)
      self._adapter._cached_at = 0.0
    elif action == "safety_next":
      params.put("NAPSetupSafetyPages", str(min(int(params.get("NAPSetupSafetyPages") or 0) + 1, 2)))
      self._adapter._cached_at = 0.0
    elif action == "clear_error":
      params.put("NAPSetupLastError", "")
      self._adapter._cached_at = 0.0
    elif action in ("choose_follow", "choose_hold"):
      follow = action == "choose_follow"
      params.put("NAPSetupFollowChoice", "follow" if follow else "hold")
      params.put_bool("NAPFollowLeadEnabled", follow)
      self._adapter._cached_at = 0.0
    elif action in ("choose_no_pedal", "choose_pedal"):
      choice = PEDAL_NONE if action == "choose_no_pedal" else PEDAL_INSTALLED
      params.put("NAPSetupPedalChoice", choice)
      params.put_bool("NAPPedalEnabled", choice == PEDAL_INSTALLED and params.get_bool("NAPPedalCalibDone"))
      self._adapter._cached_at = 0.0
    elif action in self._actions and not self._launched:
      self._launched = True
      self._actions[action]()
      # mici flash opens a slide-to-confirm dialog instead of launching.
      # Swiping it away must re-arm the button, or Flash stays dead for the
      # rest of this setup session; confirming keeps the one-shot guard.
      top = gui_app.get_active_widget()
      if top is not self and hasattr(top, "set_back_callback"):
        top.set_back_callback(self._launch_cancelled)

  def _launch_cancelled(self):
    self._launched = False

  def _run_primary(self):
    self._dispatch(self._step.primary_action)

  def _run_secondary(self):
    self._dispatch(self._step.secondary_action)

  def _render(self, rect):
    snapshot = self._adapter.snapshot(self._park_confirmed)
    # A Park confirmation does not survive evidence against it.
    if snapshot.gear in ("drive", "reverse", "neutral") or snapshot.gas_pressed \
       or (snapshot.speed_mps is not None and abs(snapshot.speed_mps) > 0.1):
      self._park_confirmed = False
      snapshot = self._adapter.snapshot(False)
    # Main layouts do not run while we are on top (big UI), and mici edge
    # detectors freeze while held: dismiss ourselves when the car moves.
    if self.enabled and (snapshot.engaged or (snapshot.speed_mps is not None and abs(snapshot.speed_mps) > 0.1)
                         or (snapshot.started and not snapshot.car_state_fresh
                             and not ui_state.nap_setup_holds_navigation())):
      self._close()
      return
    self._step = next_setup_step(snapshot)
    step = self._step
    big = gui_app.big_ui()
    margin = 90 if big else 24
    title_size = 76 if big else 30
    body_size = 46 if big else 20
    button_h = 130 if big else 52
    rl.draw_rectangle_rec(rect, rl.Color(18, 18, 18, 255))
    width = rect.width - margin * 2
    gui_label(rl.Rectangle(rect.x + margin, rect.y + (45 if big else 12), width, 45 if big else 24),
              f"{SETUP_NAME}  {step.progress} of {step.total}", font_size=34 if big else 18,
              color=rl.Color(160, 160, 160, 255), font_weight=FontWeight.MEDIUM)
    gui_label(rl.Rectangle(rect.x + margin, rect.y + (110 if big else 38), width, 100 if big else 42),
              step.title, font_size=title_size, color=rl.WHITE, font_weight=FontWeight.BOLD)
    body = "\n".join(wrap_text(gui_app.font(FontWeight.NORMAL), step.body, body_size, int(width)))
    # comma 4 is 536x240 logical pixels: keep the decision and action visible
    # rather than letting a long diagnostic push the button off screen.
    lines = body.splitlines()
    max_lines = 7 if big else 4
    if len(lines) > max_lines:
      lines = lines[:max_lines - 1] + [lines[max_lines - 1].rstrip()[:-3] + "..."]
    gui_label(rl.Rectangle(rect.x + margin, rect.y + (235 if big else 78), width, 430 if big else 88),
              "\n".join(lines), font_size=body_size, color=rl.Color(205, 205, 205, 255),
              alignment_vertical=TextAlignmentVertical.TOP, elide_right=False)

    y = rect.y + rect.height - margin // 2 - button_h
    exit_w = 300 if big else 124
    self._exit.render(rl.Rectangle(rect.x + margin, y, exit_w, button_h))
    x = rect.x + margin + exit_w + (30 if big else 10)
    available = rect.x + rect.width - margin - x
    if step.secondary_action:
      each = (available - (24 if big else 8)) / 2
      self._secondary.set_text(step.secondary_label)
      self._secondary.render(rl.Rectangle(x, y, each, button_h))
      x += each + (24 if big else 8)
      available = each
    if step.primary_action:
      self._primary.set_text(step.primary_label)
      self._primary.render(rl.Rectangle(x, y, available, button_h))
