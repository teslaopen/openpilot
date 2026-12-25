import raylib_nb as rl
from dataclasses import dataclass, field
from enum import IntEnum
from collections.abc import Callable
from functools import partial
from openpilot.selfdrive.ui.layouts.settings.developer import DeveloperLayout
from openpilot.selfdrive.ui.layouts.settings.device import DeviceLayout
from openpilot.selfdrive.ui.layouts.settings.firehose import FirehoseLayout
from openpilot.selfdrive.ui.layouts.settings.menu import SettingsMenu
from openpilot.selfdrive.ui.layouts.settings.nap import NAPLayout
from openpilot.selfdrive.ui.layouts.settings.software import SoftwareLayout
from openpilot.selfdrive.ui.layouts.settings.toggles import TogglesLayout
from openpilot.selfdrive.ui.lib.settings_map import CAR, DEVELOPERS, DEVICE, STEERING
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.multilang import tr, tr_noop
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wifi_manager import WifiManager
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.network import NetworkUI

# Constants
SIDEBAR_WIDTH = 500
CLOSE_BTN_SIZE = 200
CLOSE_ICON_SIZE = 70
NAV_BTN_HEIGHT = 110
PANEL_MARGIN = 50

# Colors
SIDEBAR_COLOR = rl.BLACK
PANEL_COLOR = rl.Color(41, 41, 41, 255)
CLOSE_BTN_COLOR = rl.Color(41, 41, 41, 255)
CLOSE_BTN_PRESSED = rl.Color(59, 59, 59, 255)
TEXT_NORMAL = rl.Color(128, 128, 128, 255)
TEXT_SELECTED = rl.WHITE


class PanelType(IntEnum):
  DEVICE = 0
  NETWORK = 1
  TOGGLES = 2
  SOFTWARE = 3
  NAP = 4
  FIREHOSE = 5
  DEVELOPER = 6


# Where a button elsewhere leads to in the new menus. The settings button itself opens them where they were
MENU_PLACES: dict[PanelType, tuple[str, str, str | None]] = {
  PanelType.NETWORK: (DEVICE.name, "", "Wi-Fi and network"),
  PanelType.TOGGLES: (DEVICE.name, "Recording", None),  # the microphone in the side bar
  PanelType.SOFTWARE: (CAR.name, "", None),
  PanelType.NAP: (STEERING.name, "", None),
  PanelType.FIREHOSE: (DEVICE.name, "", "Share drives for training"),
  PanelType.DEVELOPER: (DEVELOPERS.name, "", None),
}


def settings_rows(panel: Widget) -> list[Widget]:
  return panel._all_items if isinstance(panel, NAPLayout) else panel._scroller._items


@dataclass
class PanelInfo:
  name: str
  instance: Widget
  button_rect: rl.Rectangle = field(default_factory=lambda: rl.Rectangle(0, 0, 0, 0))


class SettingsLayout(Widget):
  def __init__(self):
    super().__init__()
    self._current_panel = PanelType.DEVICE

    # Panel configuration
    wifi_manager = WifiManager()
    wifi_manager.set_active(False)

    self._panels = {
      PanelType.DEVICE: PanelInfo(tr_noop("Device"), DeviceLayout()),
      PanelType.NETWORK: PanelInfo(tr_noop("Network"), NetworkUI(wifi_manager)),
      PanelType.TOGGLES: PanelInfo(tr_noop("Preferences"), TogglesLayout()),
      PanelType.SOFTWARE: PanelInfo(tr_noop("Software"), SoftwareLayout()),
      PanelType.NAP: PanelInfo(tr_noop("Steering"), NAPLayout()),
      PanelType.FIREHOSE: PanelInfo(tr_noop("Data"), FirehoseLayout()),
      PanelType.DEVELOPER: PanelInfo(tr_noop("Developer"), DeveloperLayout()),
    }

    self._font_medium = gui_app.font(FontWeight.MEDIUM)
    self._close_icon = gui_app.texture("icons/close2.png", CLOSE_ICON_SIZE, CLOSE_ICON_SIZE)

    # Callbacks
    self._close_callback: Callable | None = None

    # The same rows in eight groups (NAPNewMenus, on by default), instead of the panels above
    rows = (PanelType.NAP, PanelType.TOGGLES, PanelType.DEVICE, PanelType.SOFTWARE, PanelType.DEVELOPER)
    self._row_panels = [self._panels[panel].instance for panel in rows]
    self._menu = SettingsMenu(ui_state.params, [(p, partial(settings_rows, p)) for p in self._row_panels], self._panels[PanelType.NETWORK].instance,
                              lambda: wifi_manager.connected_ssid or tr("Not connected"), self._panels[PanelType.FIREHOSE].instance,
                              lambda: self._close_callback() if self._close_callback else None)
    self._in_menu = False
    self._visible = False

  def set_callbacks(self, on_close: Callable):
    self._close_callback = on_close

  def _use_menu(self, menu: bool):
    """Between the new menus and the panels. Only one of them has the rows."""
    if menu == self._in_menu:
      return
    if self._visible:
      self._hide_shown()
    self._in_menu = menu
    if menu:
      self._menu.adopt()
    else:
      self._menu.release()
    if self._visible:
      self._show_shown()

  def _show_shown(self):
    if self._in_menu:
      for panel in self._row_panels:
        panel.show_event()
      self._menu.show_event()
    else:
      self._panels[self._current_panel].instance.show_event()

  def _hide_shown(self):
    if self._in_menu:
      self._menu.hide_event()
      for panel in self._row_panels:
        panel.hide_event()
    else:
      self._panels[self._current_panel].instance.hide_event()

  def _render(self, rect: rl.Rectangle):
    self._use_menu(ui_state.new_menus)
    if self._in_menu:
      self._menu.render(rect)
      return

    # Calculate layout
    sidebar_rect = rl.Rectangle(rect.x, rect.y, SIDEBAR_WIDTH, rect.height)
    panel_rect = rl.Rectangle(rect.x + SIDEBAR_WIDTH, rect.y, rect.width - SIDEBAR_WIDTH, rect.height)

    # Draw components
    self._draw_sidebar(sidebar_rect)
    self._draw_current_panel(panel_rect)

  def _draw_sidebar(self, rect: rl.Rectangle):
    rl.draw_rectangle_rec(rect, SIDEBAR_COLOR)

    # Close button
    close_btn_rect = rl.Rectangle(
      rect.x + (rect.width - CLOSE_BTN_SIZE) / 2, rect.y + 60, CLOSE_BTN_SIZE, CLOSE_BTN_SIZE
    )

    pressed = (rl.is_mouse_button_down(rl.MouseButton.MOUSE_BUTTON_LEFT) and
               rl.check_collision_point_rec(rl.get_mouse_position(), close_btn_rect))
    close_color = CLOSE_BTN_PRESSED if pressed else CLOSE_BTN_COLOR
    rl.draw_rectangle_rounded(close_btn_rect, 1.0, 20, close_color)

    icon_color = rl.Color(255, 255, 255, 255) if not pressed else rl.Color(220, 220, 220, 255)
    icon_dest = rl.Rectangle(
      close_btn_rect.x + (close_btn_rect.width - self._close_icon.width) / 2,
      close_btn_rect.y + (close_btn_rect.height - self._close_icon.height) / 2,
      self._close_icon.width,
      self._close_icon.height,
    )
    rl.draw_texture_pro(
      self._close_icon,
      rl.Rectangle(0, 0, self._close_icon.width, self._close_icon.height),
      icon_dest,
      rl.Vector2(0, 0),
      0,
      icon_color,
    )

    # Store close button rect for click detection
    self._close_btn_rect = close_btn_rect

    # Navigation buttons
    y = rect.y + 300
    for panel_type, panel_info in self._panels.items():
      button_rect = rl.Rectangle(rect.x + 50, y, rect.width - 150, NAV_BTN_HEIGHT)

      # Button styling
      is_selected = panel_type == self._current_panel
      text_color = TEXT_SELECTED if is_selected else TEXT_NORMAL
      # Draw button text (right-aligned)
      panel_name = tr(panel_info.name)
      text_size = measure_text_cached(self._font_medium, panel_name, 65)
      text_pos = rl.Vector2(
        button_rect.x + button_rect.width - text_size.x, button_rect.y + (button_rect.height - text_size.y) / 2
      )
      rl.draw_text_ex(self._font_medium, panel_name, text_pos, 65, 0, text_color)

      # Store button rect for click detection
      panel_info.button_rect = button_rect

      y += NAV_BTN_HEIGHT

  def _draw_current_panel(self, rect: rl.Rectangle):
    rl.draw_rectangle_rounded(
      rl.Rectangle(rect.x + 10, rect.y + 10, rect.width - 20, rect.height - 20), 0.04, 30, PANEL_COLOR
    )
    content_rect = rl.Rectangle(rect.x + PANEL_MARGIN, rect.y + 25, rect.width - (PANEL_MARGIN * 2), rect.height - 50)
    # rl.draw_rectangle_rounded(content_rect, 0.03, 30, PANEL_COLOR)
    panel = self._panels[self._current_panel]
    if panel.instance:
      panel.instance.render(content_rect)

  def _handle_mouse_release(self, mouse_pos: MousePos) -> None:
    if self._in_menu:  # listens for itself
      return

    # Check close button
    if rl.check_collision_point_rec(rl.Vector2(mouse_pos.x, mouse_pos.y), self._close_btn_rect):
      if self._close_callback:
        self._close_callback()
      return

    # Check navigation buttons
    for panel_type, panel_info in self._panels.items():
      if rl.check_collision_point_rec(rl.Vector2(mouse_pos.x, mouse_pos.y), panel_info.button_rect):
        self.set_current_panel(panel_type)
        return

  def set_current_panel(self, panel_type: PanelType):
    if self._in_menu:
      if panel_type in MENU_PLACES:
        self._menu.open(*MENU_PLACES[panel_type])
      return
    if panel_type != self._current_panel:
      self._panels[self._current_panel].instance.hide_event()
      self._current_panel = panel_type
      self._panels[self._current_panel].instance.show_event()

  def show_event(self):
    super().show_event()
    self._use_menu(ui_state.new_menus)
    self._visible = True
    self._show_shown()

  def hide_event(self):
    super().hide_event()
    self._hide_shown()
    self._visible = False
