"""Which of the car's signals the driving screen shows, comma 4. Opened from settings > developer."""
from openpilot.common.params import Params
from openpilot.selfdrive.ui.lib.can_signals import FAVORITES, MOST, SIGNALS, bus_note, can_signals, read_choice, toggle_choice, write_choice
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigToggle, GreyBigButton
from openpilot.selfdrive.ui.mici.widgets.dialog import BigDialog
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller


def small_name(name: str) -> str:
  for long, short in (("Cell capacity (CAC), ", "CAC "), ("Battery temperature, ", "battery temp "), ("Cell voltage difference", "cell difference")):
    name = name.replace(long, short)
  return name if name.startswith("CAC") else name.lower()


class CanSignalsLayoutMici(NavScroller):
  def __init__(self, params=None, reader=can_signals):
    super().__init__()
    self._params, self._reader = params or Params(), reader
    self._note = GreyBigButton("car signals", " ")
    self._favorites_btn = BigButton("favorites", "torque, battery")
    self._favorites_btn.set_click_callback(self._favorites)
    self._toggles = {s.key: BigToggle(small_name(s.name), " ", toggle_callback=lambda _, k=s.key: self._tap(k)) for s in SIGNALS}
    self._scroller.add_widgets([self._note, self._favorites_btn, *self._toggles.values()])
    self._refresh()

  def show_event(self):
    super().show_event()
    self._refresh()

  def _refresh(self):
    choice = read_choice(self._params)
    for key, toggle in self._toggles.items():
      toggle.set_checked(key in choice)
    self._favorites_btn.set_enabled(choice != FAVORITES)
    self._count = len(choice)

  def _tap(self, key: str):
    if not toggle_choice(self._params, key):
      gui_app.push_widget(BigDialog("six is the most", "switch one of the others off first"))
    self._refresh()

  def _favorites(self):
    write_choice(self._params, FAVORITES)
    self._refresh()

  def _update_state(self):
    super()._update_state()
    self._reader.update()
    self._note.set_value(f"{self._count} of {MOST}, {bus_note(self._reader, short=True)}")
    for key, toggle in self._toggles.items():
      toggle.set_value(self._reader.text(key)[0])
