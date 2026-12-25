"""Over all settings of the steering pages: each is read by something that drives, warns or draws, no stored value stops a
screen, and a speed means the same in mph and in km/h."""
import os
import re
import subprocess
from types import SimpleNamespace

import raylib_nb as rl
from opendbc.car.tesla.preap import nap_params
from opendbc.car.tesla.preap.nap_params import NAPParamKeys as K
from openpilot.common.basedir import BASEDIR
from openpilot.common.constants import CV
from openpilot.common.params import ParamKeyType, Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.signal_pause import SignalPause, read_pause_speed
from openpilot.selfdrive.ui.layouts.settings.nap import NAPLayout
from openpilot.selfdrive.ui.layouts.settings.nap_content import steering_pause_speed_label
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import TABS
from openpilot.selfdrive.ui.mici.layouts.settings.nap import NAPLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.nap_groups import key_of
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app

ONLY_STORE = ("nap_params.py", "params_keys.h", "kept_settings.py", "settings_backup.py", "quick_controls.py")


class TestSettings(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def shown(self):
    keys = {key for titles in TABS.values() for key in titles.values() if key}
    return keys | {key_of(b) for b in NAPLayoutMici()._buttons if key_of(b)}

  def test_each_is_read_by_something(self):
    names = {value: name for name, value in vars(K).items() if isinstance(value, str) and not name.startswith("_")}
    names |= {v: k for m in ("driving_prefs",) for k, v in vars(__import__(f"openpilot.selfdrive.controls.lib.{m}", fromlist=["x"])).items()
              if k.startswith("PARAM_")}
    text = ""
    for folder in ("openpilot", "opendbc_repo/opendbc"):
      out = subprocess.run(["find", folder, "-name", "*.py", "-not", "-path", "*/tests/*", "-not", "-path", "*/layouts/settings/*"],
                           cwd=BASEDIR, capture_output=True, text=True, check=True).stdout.split()
      text += "\n".join(open(os.path.join(BASEDIR, f), errors="ignore").read() for f in out if not f.endswith(ONLY_STORE))
    # a few are read through a function of nap_params.py
    helpers = {K.REGEN_ALARM: "read_regen_alarm", K.STALK_PUSH: "stalk_push_in_force"}
    for key in sorted(self.shown()):
      wanted = "|".join([re.escape(f'"{key}"'), rf"\.{names[key]}\b", rf"\b{names[key]}\b", helpers.get(key, key + "!")])
      assert re.search(wanted, text), f"{key} is shown in the settings and nothing reads it"

  def test_no_stored_value_stops_a_screen(self):
    params = Params()
    numbers = [key for key in self.shown() if params.get_type(key) == ParamKeyType.INT]
    assert len(numbers) >= 10
    for value in (-7, 999, 2**31 - 1):
      for key in numbers:
        params.put(key, value, block=True)
      for page in (NAPLayout(), NAPLayoutMici()):
        page.show_event()
      ui_state.update_params()

  def test_mph_and_kmh(self):
    params = Params()
    CS = SimpleNamespace(vEgo=0.0, leftBlinker=True, rightBlinker=False, steeringPressed=False)
    params.put_bool(K.SIGNAL_PAUSE, True, block=True)
    for mph in nap_params.SIGNAL_PAUSE_SPEEDS:
      params.put(K.SIGNAL_PAUSE_SPEED, mph, block=True)
      for metric in (False, True):
        shown = float(steering_pause_speed_label(mph, metric).split()[0]) * (CV.KPH_TO_MS if metric else CV.MPH_TO_MS)
        for offset, want in ((-0.2, True), (0.2, False)):
          pause = SignalPause()
          pause.max_speed = read_pause_speed(params)
          CS.vEgo = shown + offset
          assert pause.update(True, False, CS, 0.0) == want, (mph, metric)
    for mph in nap_params.follow_max_speed_choices():
      for metric in (False, True):
        shown = float(nap_params.follow_max_speed_label(mph, metric).split()[0]) * (CV.KPH_TO_MS if metric else CV.MPH_TO_MS)
        assert 0 <= mph * CV.MPH_TO_MS - shown < 0.3  # never above what the screen says
