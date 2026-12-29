"""Car signals on the driving screen (ui/lib/can_signals.py): right numbers, never an invented one, and nothing is sent."""
import inspect
import unittest
from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from opendbc.can import CANPacker
from opendbc.car.tesla.preap.nap_params import CAN_SIGNALS_DEFAULT, DEFAULTS, NAPParamKeys as K
from openpilot.cereal import log, messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings.can_signals import CanSignalsPage
from openpilot.selfdrive.ui.lib import can_signals as lib
from openpilot.selfdrive.ui.lib.can_signals import BATTERY_BUS, BY_KEY, CAR_BUS, FAVORITES, MOST, NO_VALUE, NOT_HEARD, SIGNALS, CanSignals, bus_note
from openpilot.selfdrive.ui.mici.layouts.settings.can_signals import CanSignalsLayoutMici
from openpilot.selfdrive.ui.mici.onroad.can_signals import MiciCanSignalsView
from openpilot.selfdrive.ui.onroad.can_signals import CanSignalsView
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app

# Frames from a real Model S pack, from the tests of the source for these layouts
# (github.com/dalathegreat/Battery-Emulator, test/battery/TeslaLegacyBatteryTest.cpp), with what they say there
REAL = {
  0x7E2: "0045D88253B882DF",  # average 211.7, lowest 209.3, highest 213.1 Ah
  0x382: "D12246308201001E",  # full 72.1 kWh
  0x302: "2C3D1400EA423102",  # charge 27.1 %
}
# Made up, from the described layout: 380.12 V, -123.4 A; 3.978 and 3.962 V, 25 and 22.5 C; 2000 kOhm
MADE_UP = {0x102: "7C942EFB0000", 0x332: "C5078082BD07807D", 0x212: "0000146400000000"}


def frame(address, data, bus=BATTERY_BUS):
  return SimpleNamespace(address=address, dat=bytes.fromhex(data), src=bus)


class Reader(CanSignals):
  def __init__(self):
    self.now = 100.0
    super().__init__(clock=lambda: self.now, open_socket=lambda: None)

  def hear(self, *frames):
    self.add(frames, self.now)
    return self

  def update(self):
    pass


def all_heard():
  r = Reader().hear(*(frame(a, d) for a, d in (REAL | MADE_UP).items()))
  dat = CANPacker("tesla_preap").make_can_msg("DI_torque1", 0, {"DI_torqueMotor": -91.75, "DI_motorRPM": 6100, "DI_pedalPos": 12.4})[1]
  return r.hear(SimpleNamespace(address=0x108, dat=dat, src=CAR_BUS))


class TestReading(unittest.TestCase):
  def test_what_the_messages_say(self):
    r = all_heard()
    for key, text in {"motor_torque": "-92 Nm", "motor_speed": "6100 rpm", "pedal": "12%", "battery_current": "-123 A", "battery_voltage": "380.1 V",
                      "cac": "211.7 Ah", "cac_min": "209.3 Ah", "cac_max": "213.1 Ah", "cell_min": "3.962 V", "cell_max": "3.978 V",
                      "cell_spread": "16 mV", "isolation": "2000 kOhm", "charge": "27.1%", "full_energy": "72.1 kWh",
                      "temp_max": "25.0 \u00b0C", "temp_min": "22.5 \u00b0C"}.items():
      assert r.text(key) == (text, True), (key, r.text(key))
    assert r.value("motor_torque") == -91.75

  def test_nothing_heard_is_said(self):
    r = Reader()
    assert {r.text(s.key) for s in SIGNALS} == {(NOT_HEARD, False)}
    assert "Not hearing the car" in bus_note(r)

  def test_an_old_value_goes_away(self):
    r = all_heard()
    r.now += 4
    assert r.text("battery_current") == (NOT_HEARD, False)
    assert r.text("motor_torque") == (NOT_HEARD, False)
    assert r.text("cac")[1]  # comes less often
    r.now += 30
    assert r.text("cac") == (NOT_HEARD, False)

  def test_all_ones_is_no_value(self):
    r = Reader().hear(*(frame(s.address, "FF" * 8) for s in SIGNALS if s.bus == BATTERY_BUS and s.page is None), frame(0x7E2, "00" + "FF" * 7))
    assert {r.text(s.key) for s in SIGNALS if s.bus == BATTERY_BUS} == {(NO_VALUE, False)}

  def test_what_makes_no_sense_is_no_value(self):
    for address, data, key in ((0x332, "0000000000000000", "cell_min"), (0x332, "C2070082D0070082", "cell_max"),  # lowest above highest
                               (0x7E2, "0000000000000000", "cac"), (0x102, "0000000000000000", "battery_voltage"), (0x7E2, "00", "cac"),
                               (0x332, "C507", "cell_min"), (0x212, "0000", "isolation"), (0x102, "", "battery_current")):
      assert Reader().hear(frame(address, data)).text(key) == (NO_VALUE, False), (hex(address), data)

  def test_every_length_and_byte_is_survived(self):
    for s in SIGNALS:
      for size in range(9):
        for byte in (0, 0x55, 0x80, 0xFF):
          Reader().hear(SimpleNamespace(address=s.address, dat=bytes([byte]) * size, src=s.bus)).text(s.key)

  def test_other_pages_are_not_capacity(self):
    r = Reader().hear(frame(0x7E2, "0732B1A4F4D33A49"))
    assert r.text("cac") == (NOT_HEARD, False)
    r.hear(frame(0x7E2, REAL[0x7E2])).hear(frame(0x7E2, "0732B1A4F4D33A49"))
    assert r.text("cac") == ("211.7 Ah", True)

  def test_the_same_number_on_another_bus_is_another_message(self):
    for bus in (0, 2, 128, 129, 193):
      r = Reader().hear(*(frame(a, d, bus) for a, d in (REAL | MADE_UP).items()))
      assert {r.text(s.key) for s in SIGNALS if s.bus == BATTERY_BUS} == {(NOT_HEARD, False)}, bus
    dat = "00" * 8
    assert Reader().hear(frame(0x108, dat, 1), frame(0x108, dat, 128)).text("motor_torque") == (NOT_HEARD, False)

  def test_current_in_both_readings(self):
    """15 or 16 bits: the same up to 1638 A."""
    for amps in (-1200.0, -0.1, 0.0, 250.5, 1500.0):
      data = (38000).to_bytes(2, "little") + round(amps * 10).to_bytes(2, "little", signed=True) + bytes(2)
      assert abs(Reader().hear(SimpleNamespace(address=0x102, dat=data, src=1)).value("battery_current") - amps) < 1e-6

  def test_which_bus_is_heard(self):
    r = Reader().hear(frame(0x3, "00", CAR_BUS))
    assert "two more wires" in bus_note(r)
    assert "another pair" in bus_note(r.hear(frame(0x3, "00", BATTERY_BUS), frame(0x108, "00" * 8, BATTERY_BUS)))  # torque is on both
    assert "compare them once" in bus_note(r.hear(frame(0x102, MADE_UP[0x102])))
    r.now += 4
    assert "Not hearing" in bus_note(r)
    assert all(len(bus_note(x, short=True)) < 30 for x in (r, all_heard(), Reader().hear(frame(0x3, "00", 0)), Reader().hear(frame(0x3, "00", 1))))


class TestListening(OpenpilotTestCase):
  def test_from_the_real_messages(self):
    pm = messaging.PubMaster(["can"])
    r = CanSignals()
    r.update()
    message = messaging.new_message("can", 2)
    for f, (address, data, bus) in zip(message.can, ((0x7E2, REAL[0x7E2], 1), (0x108, "0000640000000000", 0)), strict=True):
      f.address, f.dat, f.src = address, bytes.fromhex(data), bus
    for _ in range(20):
      pm.send("can", message)
      r.update()
    assert r.text("cac") == ("211.7 Ah", True) and r.text("motor_torque") == ("25 Nm", True)

  def test_trouble_never_reaches_the_screen(self):
    calls, now = [], [50.0]
    r = CanSignals(clock=lambda: now[0], open_socket=lambda: calls.append(1) or (_ for _ in ()).throw(OSError("no")))
    for _ in range(100):
      now[0] += 0.05
      r.update()
    assert len(calls) == 1 and r.text("cac") == (NOT_HEARD, False)  # tries again after a while, not in every frame
    now[0] += 5
    r.update()
    assert len(calls) == 2

  def test_nothing_waits_from_before(self):
    opened, now = [], [50.0]
    r = CanSignals(clock=lambda: now[0], open_socket=lambda: opened.append(1) or object())
    with mock.patch.object(messaging, "drain_sock", return_value=[]):
      r.update()
      r.hears(0)
      now[0] += 60
      r.update()
    assert len(opened) == 2

  def test_it_only_listens(self):
    source = inspect.getsource(lib)
    for word in ("sendcan", "PubMaster", "pub_sock", "Panda("):
      assert word not in source


class TestChoice(OpenpilotTestCase):
  def test_off_by_default_with_the_favorites(self):
    params = Params()
    assert not params.get_bool(K.CAN_SIGNALS) and DEFAULTS[K.CAN_SIGNALS] is False
    assert params.get_default_value(K.CAN_SIGNAL_LIST) == CAN_SIGNALS_DEFAULT == ",".join(FAVORITES)
    assert FAVORITES == ("motor_torque", "battery_current", "cac", "cell_min", "cell_max", "isolation")
    with mock.patch.object(ui_state, "params", params):
      ui_state.update_params()
      assert ui_state.can_signals == ()
      params.put_bool(K.CAN_SIGNALS, True, block=True)
      ui_state.update_params()
      assert ui_state.can_signals == FAVORITES
      params.put_bool(K.CAN_SIGNALS, False, block=True)
      ui_state.update_params()

  def test_never_more_than_six_and_no_nonsense(self):
    params = Params()
    assert lib.parse_choice(",".join(BY_KEY)) == tuple(BY_KEY)[:MOST]
    assert lib.parse_choice(" cac, nonsense,,cac ,pedal") == ("cac", "pedal")
    assert lib.parse_choice(None) == lib.parse_choice("") == ()
    assert not lib.toggle_choice(params, "pedal") and lib.read_choice(params) == FAVORITES
    assert lib.toggle_choice(params, "cac") and lib.toggle_choice(params, "pedal")
    assert lib.read_choice(params)[-1] == "pedal" and "cac" not in lib.read_choice(params)
    for key in lib.read_choice(params):
      lib.toggle_choice(params, key)
    assert lib.read_choice(params) == ()
    assert len(",".join(BY_KEY)) <= 256  # fits a copy of the settings


class TestScreens(OpenpilotTestCase):
  @classmethod
  def setUpClass(cls):
    super().setUpClass()
    if not rl.is_window_ready():
      gui_app.init_window("test")

  def test_drawn_with_any_number_of_them(self):
    content = rl.Rectangle(30, 30, 2100, 1020)
    for view, screen in ((CanSignalsView(all_heard()), content), (MiciCanSignalsView(all_heard()), rl.Rectangle(60, 0, 416, 240))):
      for n in range(1, MOST + 1):
        with mock.patch.object(ui_state, "can_signals", tuple(BY_KEY)[-n:]):
          place = view.place(screen)
          assert place.x >= screen.x and place.x + place.width <= screen.x + screen.width
          assert place.y >= screen.y and place.y + place.height <= screen.y + screen.height
          above = view.place(screen, bottom=place.y)
          assert above.y + above.height < place.y
          view.render(place)

  def test_an_alert_to_act_on_has_the_screen(self):
    Size, Status = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus
    content = rl.Rectangle(30, 30, 2100, 1020)
    with mock.patch.object(ui_state, "can_signals", FAVORITES):
      for size, status, shown in ((Size.none, Status.normal, True), (Size.small, Status.normal, True), (Size.small, Status.userPrompt, False),
                                  (Size.mid, Status.normal, False), (Size.mid, Status.critical, False), (Size.full, Status.critical, False)):
        sm = {"selfdriveState": SimpleNamespace(alertSize=size, alertStatus=status, alertType="")}
        with mock.patch.object(ui_state, "sm", sm):
          assert CanSignalsView._should_show() == MiciCanSignalsView._should_show() == shown
          if size == Size.small:  # above it
            for bottom in (None, 900.0, 700.0):
              place = CanSignalsView(all_heard()).place(content, bottom)
              assert place.y + place.height < min(30 + 785, bottom or 2000)
    assert not CanSignalsView._should_show()

  def test_the_page_of_the_3x(self):
    page = CanSignalsPage(reader=all_heard())
    page.render(rl.Rectangle(0, 0, 2160, 1080))
    page._tap("pedal")
    assert page.note().startswith("Six is the most")
    page._tap("cac")
    page._tap("pedal")
    assert "pedal" in lib.read_choice(Params()) and not page.note().startswith("Six")
    page.render(rl.Rectangle(0, 0, 2160, 1080))
    page._favorites()
    assert lib.read_choice(Params()) == FAVORITES

  def test_the_page_of_the_4(self):
    page = CanSignalsLayoutMici(reader=all_heard())
    page._update_state()
    assert page._toggles["cac"].value == "211.7 Ah" and page._toggles["cac"]._checked
    with mock.patch.object(gui_app, "push_widget") as push:
      page._tap("pedal")
    assert push.called and not page._toggles["pedal"]._checked
    page._tap("cac")
    page._tap("pedal")
    assert page._toggles["pedal"]._checked and not page._toggles["cac"]._checked
    page._favorites()
    assert lib.read_choice(Params()) == FAVORITES


if __name__ == "__main__":
  unittest.main()
