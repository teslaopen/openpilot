from collections.abc import Callable

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigButton
from openpilot.selfdrive.ui.mici.layouts.settings.driving import DrivingLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.network.network_layout import NetworkLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.device.device_layout import DeviceLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.developer import DeveloperLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.software import SoftwareLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.firehose import FirehoseLayout
from openpilot.selfdrive.ui.mici.layouts.settings.menu import BLUE, RED, PageButton, SettingsMenuMici
from openpilot.selfdrive.ui.mici.layouts.settings.nap import NAPLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.nap_groups import fill
from openpilot.selfdrive.ui.lib.settings_map import CAR, DEVICE
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight


NetworkType = log.DeviceState.NetworkType


def network_line() -> str:
  if not ui_state.sm.valid["deviceState"]:
    return "choose a network"
  kind = ui_state.sm["deviceState"].networkType
  return {NetworkType.none: "not connected", NetworkType.wifi: "on Wi-Fi", NetworkType.ethernet: "on a cable"}.get(kind, "on cellular")


class SettingsBigButton(BigButton):
  def _get_label_font_size(self):
    return 64


class SettingsLayout(NavScroller):
  def __init__(self):
    super().__init__()
    self._params = Params()

    driving_panel = DrivingLayoutMici()
    driving_btn = SettingsBigButton("driving", "", gui_app.texture("icons_mici/wheel.png", 64, 64))
    driving_btn.set_click_callback(lambda: gui_app.push_widget(driving_panel))

    network_panel = NetworkLayoutMici()
    network_btn = SettingsBigButton("network", "", gui_app.texture("icons_mici/settings/network/wifi_strength_full.png", 76, 56))
    network_btn.set_click_callback(lambda: gui_app.push_widget(network_panel))

    self._device_panel = DeviceLayoutMici()
    self._device_button = SettingsBigButton("device", "", gui_app.texture("icons_mici/settings/device_icon.png", 72, 58))
    self._device_button.set_click_callback(lambda: gui_app.push_widget(self._device_panel))

    software_panel = SoftwareLayoutMici()
    software_btn = SettingsBigButton("software", "", gui_app.texture("icons_mici/settings/software.png", 64, 75))
    software_btn.set_click_callback(lambda: gui_app.push_widget(software_panel))

    developer_panel = DeveloperLayoutMici()
    developer_btn = SettingsBigButton("developer", "", gui_app.texture("icons_mici/settings/developer_icon.png", 64, 60))
    developer_btn.set_click_callback(lambda: gui_app.push_widget(developer_panel))

    firehose_panel = FirehoseLayout()
    firehose_btn = SettingsBigButton("firehose", "", gui_app.texture("icons_mici/settings/firehose.png", 52, 62))
    firehose_btn.set_click_callback(lambda: gui_app.push_widget(firehose_panel))

    nap_panel = NAPLayoutMici()
    nap_btn = SettingsBigButton("steering", "", gui_app.texture("icons_mici/settings/comma_icon.png", 33, 60))
    nap_btn.set_click_callback(lambda: gui_app.push_widget(nap_panel))

    self._old_buttons = [
      nap_btn,
      driving_btn,
      network_btn,
      self._device_button,
      software_btn,
      firehose_btn,
      developer_btn,
    ]
    self._old_pages = [nap_panel, driving_panel, self._device_panel, software_panel, developer_panel]
    self._alert_count: Callable[[], int] = lambda: 0
    self._alerts_urgent: Callable[[], bool] = lambda: False
    self._open_alerts: Callable[[], None] = lambda: None
    # the rows are kept, because the old pages get them back
    self._rows = {page: list(page._scroller.items) for page in self._old_pages if page is not nap_panel}
    pages: list = [(nap_panel, nap_panel.all_buttons), *((page, lambda r=rows: r) for page, rows in self._rows.items())]
    self._menu = SettingsMenuMici(self._params, pages, {
      "Faults and notices": PageButton("faults and notices", self._alert_line, lambda: self._open_alerts()),
      "Wi-Fi and network": PageButton("Wi-Fi and network", network_line, lambda: gui_app.push_widget(network_panel)),
      "Share drives for training": PageButton("share drives for training", lambda: "firehose mode", lambda: gui_app.push_widget(firehose_panel)),
    })
    self._menu.groups[CAR.name].set_badge(lambda: (self._alert_count(), RED if self._alerts_urgent() else BLUE))
    self._in_menu: bool | None = None
    self._was_on_top = False
    self._lay_out()

    self._font_medium = gui_app.font(FontWeight.MEDIUM)

  def set_alerts(self, open_alerts: Callable[[], None], count: Callable[[], int], urgent: Callable[[], bool]):
    self._open_alerts, self._alert_count, self._alerts_urgent = open_alerts, count, urgent

  def _alert_line(self) -> str:
    count = self._alert_count()
    return "none" if not count else "1 to read" if count == 1 else f"{count} to read"

  def _lay_out(self):
    """The groups of the new menus, or the old pages with their buttons back in place (NAPNewMenus)."""
    if ui_state.new_menus == self._in_menu:
      return
    if self._in_menu:
      self._menu.names_back()
      for page, rows in self._rows.items():
        fill(page._scroller, rows)
      self._old_pages[0]._lay_out()
    self._in_menu = ui_state.new_menus
    if self._in_menu:
      self._menu.rename()
      fill(self._scroller, [*self._menu.groups.values(), self._menu.changed])
    else:
      fill(self._scroller, self._old_buttons)
    self._scroller.scroll_panel.set_offset(0)

  def show_event(self):
    ui_state.update_params()
    self._lay_out()
    super().show_event()

  def _update_state(self):
    super()._update_state()
    on_top = gui_app.get_active_widget() is self
    if on_top:  # not while one of its pages still shows the buttons
      self._lay_out()
      if not self._was_on_top and self._in_menu:
        self._menu.count()
    self._was_on_top = on_top

  def show_pairing(self):
    if ui_state.new_menus:
      gui_app.push_widget(self)
      self._y_pos_filter.x = 0.0  # behind the page at once, without its own entrance
      page = self._menu.open(DEVICE.name)
      self.set_visible(lambda: self.enabled or page.is_dismissing)
      page.show_button(self._menu.button("Pair with comma connect"), then=lambda: self.set_visible(True))
      return
    gui_app.push_widget(self)
    # add settings in the back stack without showing its entrance animation.
    self._y_pos_filter.x = 0.0
    self.set_visible(lambda: self.enabled or self._device_panel.is_dismissing)
    self.set_shown_callback(self._scroll_to_device)
    gui_app.push_widget(self._device_panel)
    self._device_panel.set_shown_callback(self._on_pairing_shown)

  def _scroll_to_device(self):
    self._scroller._layout()
    offset = (self._device_button.rect.x + self._device_button.rect.width / 2) - (self._rect.x + self._rect.width / 2)
    self._scroller.scroll_to(offset, smooth=False)

  def _on_pairing_shown(self):
    self.set_visible(True)
    self._device_panel.scroll_to_pairing()
