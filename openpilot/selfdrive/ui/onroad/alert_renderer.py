import time
import raylib_nb as rl
from dataclasses import dataclass
from openpilot.cereal import messaging, log
from opendbc.car.structs import car
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.common.hardware import COMMA_HARDWARE
from openpilot.system.ui.lib.application import gui_app, FontWeight, TextAlignment, TextAlignmentVertical
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import Label

AlertSize = log.SelfdriveState.AlertSize
AlertStatus = log.SelfdriveState.AlertStatus

ALERT_MARGIN = 40
ALERT_PADDING = 60
ALERT_LINE_SPACING = 45
ALERT_BORDER_RADIUS = 30

ALERT_FONT_SECOND = 46  # the second line of a small one
ALERT_FONT_SMALL = 66
ALERT_FONT_MEDIUM = 74
ALERT_FONT_BIG = 88

ALERT_HEIGHTS = {
  AlertSize.small: 271,
  AlertSize.mid: 420,
}

SELFDRIVE_STATE_TIMEOUT = 5  # Seconds
SELFDRIVE_UNRESPONSIVE_TIMEOUT = 10  # Seconds

# Constants
ALERT_COLORS = {
  AlertStatus.normal: rl.Color(0x15, 0x15, 0x15, 0xF1),      # #151515 with alpha 0xF1
  AlertStatus.userPrompt: rl.Color(0xDA, 0x6F, 0x25, 0xF1),  # #DA6F25 with alpha 0xF1
  AlertStatus.critical: rl.Color(0xC9, 0x22, 0x31, 0xF1),    # #C92231 with alpha 0xF1
}

# Regen won't be enough, the driver has to brake: a big red banner that the road shows through. Never the
# whole screen, whatever size the alert has, so the driving view stays in sight.
BANNER_EVENTS = ("preapBrakeSoon", "preapBrakeNow")
BANNER_COLOR = rl.Color(0xC9, 0x22, 0x31, 0x99)
BANNER_TEXT_SHADOW = rl.Color(0, 0, 0, 0x99)
BANNER_HEIGHT = 440
BANNER_FONT_BIG = 130


def is_banner(alert_type: str) -> bool:
  return alert_type.split('/', maxsplit=1)[0] in BANNER_EVENTS


@dataclass
class Alert:
  text1: str = ""
  text2: str = ""
  size: int = 0
  status: int = 0
  visual_alert: int = car.CarControl.HUDControl.VisualAlert.none
  alert_type: str = ""


# Pre-defined alert instances
ALERT_STARTUP_PENDING = Alert(
  text1=tr("openpilot Unavailable"),
  text2=tr("Waiting to start"),
  size=AlertSize.mid,
  status=AlertStatus.normal,
)

ALERT_CRITICAL_TIMEOUT = Alert(
  text1=tr("TAKE CONTROL IMMEDIATELY"),
  text2=tr("System Unresponsive"),
  size=AlertSize.full,
  status=AlertStatus.critical,
)

ALERT_CRITICAL_REBOOT = Alert(
  text1=tr("System Unresponsive"),
  text2=tr("Reboot Device"),
  size=AlertSize.mid,
  status=AlertStatus.normal,
)


def get_alert(sm: messaging.SubMaster) -> Alert | None:
  """Generate the current alert based on selfdrive state."""
  ss = sm['selfdriveState']

  # Check if selfdriveState messages have stopped arriving
  if not sm.updated['selfdriveState']:
    time_since_onroad = time.monotonic() - ui_state.started_time

    # 1. Never received selfdriveState since going onroad
    waiting_for_startup = not ui_state.received_since_started('selfdriveState')
    if waiting_for_startup and time_since_onroad > 10:
      return ALERT_STARTUP_PENDING

    # 2. Lost communication with selfdriveState after receiving it
    if COMMA_HARDWARE and not waiting_for_startup:
      ss_missing = time.monotonic() - sm.recv_time['selfdriveState']
      if ss_missing > SELFDRIVE_STATE_TIMEOUT:
        if ss.enabled and (ss_missing - SELFDRIVE_STATE_TIMEOUT) < SELFDRIVE_UNRESPONSIVE_TIMEOUT:
          return ALERT_CRITICAL_TIMEOUT
        return ALERT_CRITICAL_REBOOT

  # No alert if size is none
  if ss.alertSize == 0:
    return None

  # Don't get old alert
  if not ui_state.received_since_started('selfdriveState'):
    return None

  # Return current alert
  return Alert(text1=ss.alertText1, text2=ss.alertText2, size=ss.alertSize.raw, status=ss.alertStatus.raw,
               visual_alert=ss.alertHudVisual, alert_type=ss.alertType)


class AlertRenderer(Widget):
  def __init__(self):
    super().__init__()
    self.font_regular: rl.Font = gui_app.font(FontWeight.NORMAL)
    self.font_bold: rl.Font = gui_app.font(FontWeight.BOLD)

    # font size is set dynamically
    self._full_text1_label = Label("", font_size=0, font_weight=FontWeight.BOLD, text_alignment=TextAlignment.CENTER,
                                   text_alignment_vertical=TextAlignmentVertical.TOP)
    self._full_text2_label = Label("", font_size=ALERT_FONT_BIG, text_alignment=TextAlignment.CENTER,
                                   text_alignment_vertical=TextAlignmentVertical.TOP)

  def _render(self, rect: rl.Rectangle):
    alert = get_alert(ui_state.sm)
    if not alert:
      return

    if is_banner(alert.alert_type):
      self._draw_banner(rect, alert)
      return

    alert_rect = self._get_alert_rect(rect, alert.size)
    self._draw_background(alert_rect, alert)

    text_rect = rl.Rectangle(
      alert_rect.x + ALERT_PADDING,
      alert_rect.y + ALERT_PADDING,
      alert_rect.width - 2 * ALERT_PADDING,
      alert_rect.height - 2 * ALERT_PADDING
    )
    self._draw_text(text_rect, alert)

  @staticmethod
  def banner_rect(rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(rect.x + ALERT_MARGIN, rect.y + rect.height - BANNER_HEIGHT + ALERT_MARGIN,
                        rect.width - ALERT_MARGIN * 2, BANNER_HEIGHT - ALERT_MARGIN * 2)

  def _draw_banner(self, rect: rl.Rectangle, alert: Alert) -> None:
    banner = self.banner_rect(rect)
    rl.draw_rectangle_rounded(banner, ALERT_BORDER_RADIUS / (banner.height / 2), 10, BANNER_COLOR)

    lines = ((alert.text1, self.font_bold, BANNER_FONT_BIG), (alert.text2, self.font_regular, ALERT_FONT_SMALL))
    y = banner.y + (banner.height - BANNER_FONT_BIG - ALERT_LINE_SPACING - ALERT_FONT_SMALL) / 2
    for text, font, size in lines:
      # the shadow keeps white text readable where a bright road or sky shows through
      self._draw_centered(text, rl.Rectangle(banner.x + 4, y + 4, banner.width, size), font, size, center_y=False, color=BANNER_TEXT_SHADOW)
      self._draw_centered(text, rl.Rectangle(banner.x, y, banner.width, size), font, size, center_y=False)
      y += size + ALERT_LINE_SPACING

  def _get_alert_rect(self, rect: rl.Rectangle, size: int) -> rl.Rectangle:
    if size == AlertSize.full:
      return rect

    h = ALERT_HEIGHTS.get(size, rect.height)
    return rl.Rectangle(rect.x + ALERT_MARGIN, rect.y + rect.height - h + ALERT_MARGIN,
                        rect.width - ALERT_MARGIN * 2, h - ALERT_MARGIN * 2)

  def _draw_background(self, rect: rl.Rectangle, alert: Alert) -> None:
    color = ALERT_COLORS.get(alert.status, ALERT_COLORS[AlertStatus.normal])

    if alert.size != AlertSize.full:
      roundness = ALERT_BORDER_RADIUS / (min(rect.width, rect.height) / 2)
      rl.draw_rectangle_rounded(rect, roundness, 10, color)
    else:
      rl.draw_rectangle_rec(rect, color)

  def _draw_text(self, rect: rl.Rectangle, alert: Alert) -> None:
    if alert.size == AlertSize.small and alert.text2:
      self._draw_centered(alert.text1, rl.Rectangle(rect.x, rect.y - 40, rect.width, rect.height), self.font_bold, ALERT_FONT_MEDIUM)
      self._draw_centered(alert.text2, rl.Rectangle(rect.x, rect.y + 40, rect.width, rect.height), self.font_regular, ALERT_FONT_SECOND)

    elif alert.size == AlertSize.small:
      self._draw_centered(alert.text1, rect, self.font_bold, ALERT_FONT_MEDIUM)

    elif alert.size == AlertSize.mid:
      self._draw_centered(alert.text1, rect, self.font_bold, ALERT_FONT_BIG, center_y=False)
      rect.y += ALERT_FONT_BIG + ALERT_LINE_SPACING
      self._draw_centered(alert.text2, rect, self.font_regular, ALERT_FONT_SMALL, center_y=False)

    else:
      is_long = len(alert.text1) > 15
      font_size1 = 132 if is_long else 177

      top_offset = 200 if is_long or '\n' in alert.text1 else 270
      title_rect = rl.Rectangle(rect.x, rect.y + top_offset, rect.width, 600)
      self._full_text1_label.set_font_size(font_size1)
      self._full_text1_label.set_text(alert.text1)
      self._full_text1_label.render(title_rect)

      bottom_offset = 361 if is_long else 420
      subtitle_rect = rl.Rectangle(rect.x, rect.y + rect.height - bottom_offset, rect.width, 300)
      self._full_text2_label.set_text(alert.text2)
      self._full_text2_label.render(subtitle_rect)

  def _draw_centered(self, text, rect, font, font_size, center_y=True, color=rl.WHITE) -> None:
    text_size = measure_text_cached(font, text, font_size)
    x = rect.x + (rect.width - text_size.x) / 2
    y = rect.y + ((rect.height - text_size.y) / 2 if center_y else 0)
    rl.draw_text_ex(font, text, rl.Vector2(x, y), font_size, 0, color)
