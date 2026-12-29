"""Developer > Diagnostics & Toolbox page (pre-AP Model S).

Reading and clearing of the car computers' stored codes, plus a read-only
car-config (Toolbox) view. Every action runs as a NAP script through
run_script.py (launch_script), which stops and then cleanly resumes the driving
processes for the duration - the same proven lifecycle the EPAS tools use - so
opening this page never leaves the car with a process wrongly stopped.

A plain tap on a "read" button runs the tool read-only (listen + save). A
"clear" button first shows a slide-to-confirm warning; only then does it set the
tool's one-shot clear param and launch it. The scripts themselves also refuse
unless the car is parked and stopped, and re-check that directly on the bus.

No part of this page writes car configuration or turns navigation on: the comma
cannot do that (it needs Tesla Toolbox's online, authenticated ODIN path).
"""
from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.system.ui.lib.application import gui_app
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, GreyBigButton
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog
from openpilot.selfdrive.ui.mici.layouts.settings.nap_script import launch_script
from openpilot.selfdrive.ui.ui_state import ui_state

WARNING = ("These tools talk to your car's computers. Park first, engine off is fine. " +
           "Reading only listens. Clearing removes a stored code but not its cause; a live " +
           "fault comes back. Nothing here changes car configuration or navigation.")

READ_BMS = ("Listens to the battery computer and saves the stored codes (incl. BMS_u029), " +
            "then reads them back. Sends nothing to clear. If the battery computer can't be " +
            "reached on this car, it says so plainly.")
CLEAR_BMS = ("Parked only. Reads and saves the codes first, then clears BMS_u029 and reads back. " +
             "Removes the warning, not its cause. Never touches contactors, isolation or balancing.")
READ_DTC = ("Listens to the power-steering computer (EPAS) and saves its stored fault codes, " +
            "then reads them back. Sends nothing to clear.")
CLEAR_DTC = ("Parked only. Reads and saves the steering computer's fault codes first, then clears " +
             "them (standard clear), and reads back.")
READ_CFG = ("Read-only. Shows what the gateway reports about the car (drive, suspension, radar, " +
            "EPAS type, country, and so on). Listens only; changes nothing and cannot turn nav on.")


class DiagnosticsToolboxLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()

    read_bms = BigButton("read battery\ncodes", "listen + save", description=READ_BMS)
    read_bms.set_click_callback(lambda: launch_script("Read battery codes", READ_BMS, "scripts.nap.clear_bms_codes"))

    clear_bms = BigButton("clear battery code\nBMS_u029", "parked; warning first", description=CLEAR_BMS)
    clear_bms.set_click_callback(lambda: self._confirm_clear(
      "clear BMS_u029", "Clear BMS_u029", CLEAR_BMS, "scripts.nap.clear_bms_codes", "NAPBmsClearRequested"))

    read_dtc = BigButton("read steering\nfault codes", "listen + save", description=READ_DTC)
    read_dtc.set_click_callback(lambda: launch_script("Read steering fault codes", READ_DTC, "scripts.nap.clear_dtcs"))

    clear_dtc = BigButton("clear steering\nfault codes", "parked; warning first", description=CLEAR_DTC)
    clear_dtc.set_click_callback(lambda: self._confirm_clear(
      "clear steering codes", "Clear steering fault codes", CLEAR_DTC, "scripts.nap.clear_dtcs", "NAPDtcClearRequested"))

    read_cfg = BigButton("read car config\n(Toolbox)", "read-only", description=READ_CFG)
    read_cfg.set_click_callback(lambda: launch_script("Read car config", READ_CFG, "scripts.nap.read_car_config"))

    self._scroller.add_widgets([
      GreyBigButton("diagnostics & toolbox", "read, and clear behind a warning"),
      GreyBigButton("", WARNING),
      read_bms,
      clear_bms,
      read_dtc,
      clear_dtc,
      read_cfg,
    ])

  def _confirm_clear(self, slider_title: str, runner_title: str, instructions: str, module: str, param: str):
    """Slide-to-confirm, then set the tool's one-shot clear param and launch it."""
    def confirm():
      ui_state.params.put_bool(param, True, block=True)
      launch_script(runner_title, instructions, module)
    icon = gui_app.texture("icons_mici/buttons/button_circle_red.png", 180, 180)
    gui_app.push_widget(BigConfirmationDialog(slider_title, icon, confirm, red=True))
