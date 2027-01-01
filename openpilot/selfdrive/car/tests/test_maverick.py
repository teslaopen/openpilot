"""The 2025-26 Maverick in openpilot itself: recognized or named by the driver, steering only, and its settings."""
import os
from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from opendbc.car import gen_empty_fingerprint
from opendbc.car.car_helpers import interfaces
from opendbc.car.ford.values import CAR
from opendbc.car.structs import car
from openpilot.cereal import log
from openpilot.common.options import MAVERICK, OptionKeys as K
from openpilot.common.params import Params
from openpilot.common.realtime import DT_CTRL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.car import card
from openpilot.selfdrive.selfdrived.selfdrived import SelfdriveD
from openpilot.selfdrive.selfdrived.steer_check import HANDS_S, LAG_S, WRONG_S
from openpilot.selfdrive.ui.layouts.settings.settings import PanelType, SettingsLayout
from openpilot.selfdrive.ui.lib.settings_map import BY_NAME
from openpilot.selfdrive.ui.mici.layouts.settings.settings import SettingsLayout as SettingsLayoutMici
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app

EventName = log.OnroadEvent.EventName


def truck(size: int = 16, alpha_long: bool = True) -> car.CarParams:
  """size: bytes in the camera's steering message."""
  fingerprint = gen_empty_fingerprint()
  fingerprint[2][0x3d6] = size
  fingerprint[0][0x5a] = 8
  return interfaces[CAR.FORD_MAVERICK_MK1_5].get_params(CAR.FORD_MAVERICK_MK1_5, fingerprint, [], alpha_long, False, False)


class TestTruck(OpenpilotTestCase):
  def test_the_name_is_opendbcs(self):
    assert MAVERICK == CAR.FORD_MAVERICK_MK1_5

  def test_steering_only_whatever_was_switched_on(self):
    CP = truck(alpha_long=True)
    assert not CP.openpilotLongitudinalControl and not CP.alphaLongitudinalAvailable and CP.pcmCruise and not CP.dashcamOnly
    assert truck(size=8).dashcamOnly

  def test_the_drivers_word_for_it(self):
    """Only this setting names the truck. Ford's interface still says whether the messages fit."""
    for on in (False, True):
      Params().put_bool(K.THIS_IS_A_MAVERICK, on, block=True)
      seen = []

      def get_car(*args, seen=seen):
        seen.append(os.environ.get('FINGERPRINT'))
        raise InterruptedError
      with mock.patch.dict(os.environ), mock.patch.object(card, "get_car", get_car), \
           mock.patch.object(card.messaging, "recv_one_retry", return_value=SimpleNamespace(can=[1])):
        os.environ.pop('FINGERPRINT', None)
        with self.assertRaises(InterruptedError):
          card.Car()
      assert seen == [MAVERICK if on else None]


class FakeSubMaster(dict):
  """What is set here instead of what came in."""
  def __init__(self, sm, **own):
    super().__init__(own)
    self._sm = sm

  def __getitem__(self, s):
    return super().__getitem__(s) if s in self else self._sm[s]

  def __getattr__(self, name):
    return getattr(self._sm, name)


class TestNotSteering(OpenpilotTestCase):
  def warns_after(self, v_ego: float, driven: float) -> float | None:
    Params().put_bool(K.STEER_CHECK, True, block=True)
    sd = SelfdriveD(CP=truck())
    sd.initialized = sd.enabled = True
    control, output, state = car.CarControl.new_message(latActive=True), car.CarOutput.new_message(), log.ControlsState.new_message()
    output.actuatorsOutput.curvature = 0.002  # as far beside the truck's own curve as it may ask
    state.curvature = driven
    state.lateralControlState.init("angleState")
    sd.sm = FakeSubMaster(sd.sm, carControl=control, carOutput=output, controlsState=state)
    for frame in range(400):
      CS = car.CarState.new_message(canValid=True, vEgo=v_ego)
      sd.sm._sm.frame = frame
      sd.update_events(CS)
      sd.CS_prev = CS
      if EventName.preapNotSteering in sd.events.names:
        return frame * DT_CTRL
    return None

  def test_the_truck_goes_straight_on(self):
    for v_ego in (10., 15., 30.):
      with self.subTest(v_ego=v_ego):
        after = self.warns_after(v_ego, 0.0)
        assert after is not None and after < HANDS_S + LAG_S + WRONG_S + 0.5, after

  def test_it_follows(self):
    assert self.warns_after(25., 0.0018) is None


class TestSettings(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    if not rl.is_window_ready():
      gui_app.init_window("test")
    self.params = Params()
    self.params.put("CarParamsPersistent", truck().to_bytes(), block=True)
    for key in self.params.all_keys():
      if (default := self.params.get_default_value(key)) is not None:
        self.params.put(key, default, block=True)
    patch = mock.patch.object(ui_state, "params", self.params)
    patch.start()
    self.addCleanup(patch.stop)
    ui_state.update_params()

  def test_what_does_nothing_is_hidden(self):
    names = {s.name for s in BY_NAME.values() if s.needs == "Speed control with gas and brake"}
    names |= {"Speed control with gas and brake", "Speed limit offset", "Where the limit isn't known", "Say why it goes slower than MAX"}
    there = {"Lane position", "Speed limit assist", "This is a 2025-26 Maverick", "Warn when the car isn't steering"}

    page = SettingsLayout()
    page.show_event()
    for panel in PanelType:
      page._panels[panel].instance.show_event()
    hidden = {name for name, row in page._menu._rows.items() if not row.item.is_visible}
    assert names <= hidden and not there & hidden, (names - hidden, there & hidden)

    small = SettingsLayoutMici()
    small.show_event()
    for old in small._old_pages:
      old.show_event()
    hidden = {name for name, button in small._menu._buttons.items() if not button.is_visible}
    assert names <= hidden and not there & hidden, (names - hidden, there & hidden)
