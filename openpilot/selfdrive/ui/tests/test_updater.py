import importlib
from unittest import mock


from opendbc.car.structs import car
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib import updater
from openpilot.selfdrive.ui.lib.updater import BUSY, CHECK, DOWNLOAD, Updater, UpdaterStatus
from openpilot.system.updated.while_on import driving

NetworkType = log.DeviceState.NetworkType


class SM(dict):
  def __init__(self, running: bool, wire: bool = False, message: bool = False):
    manager, device = log.ManagerState.new_message(), log.DeviceState.new_message(networkType=NetworkType.wifi)
    manager.processes = [{"name": "ui", "running": True}, {"name": "updated", "running": running}]
    panda = log.PandaState.new_message(pandaType="tres", ignitionLine=wire, ignitionCan=message)
    gps = log.GpsLocationData.new_message()
    super().__init__(managerState=manager, deviceState=device, pandaStates=[panda], carState=car.CarState.new_message(),
                     selfdriveState=log.SelfdriveState.new_message(), gpsLocation=gps, gpsLocationExternal=gps.copy())
    self.alive = dict.fromkeys(self, True)


class TestUpdater(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    self.params = Params()
    self.ui = mock.Mock(started=False, params=self.params, sm=SM(True))
    self.now = 1000.0
    self.sent = []
    for name, new in (("send", self.sent.append), ("time", mock.Mock(monotonic=lambda: self.now))):
      patch = mock.patch.object(updater, name, new)
      patch.start()
      self.addCleanup(patch.stop)
    self.updater = Updater(self.ui)
    self.warned = []

  def put(self, **values):
    for key, value in values.items():
      self.params.put(key, value, block=True)

  def test_says_what_it_does(self):
    assert self.updater.update() == UpdaterStatus.NOT_CHECKED
    for status in BUSY:
      self.put(UpdaterState=status.value)
      assert self.updater.update() == status and not status.can_press
    self.put(UpdaterState="idle", UpdateAvailable=True)
    assert self.updater.update() == UpdaterStatus.READY
    self.put(UpdaterFetchAvailable=True)
    assert self.updater.update() == UpdaterStatus.AVAILABLE
    self.put(UpdateFailedCount=1)
    assert self.updater.update() == UpdaterStatus.FAILED
    self.ui.sm["deviceState"].networkType = NetworkType.none
    assert self.updater.update() == UpdaterStatus.OFFLINE and UpdaterStatus.OFFLINE.can_press

  def test_asks_first_while_the_car_counts_as_on(self):
    self.put(UpdaterState="downloading...")  # stopped halfway when the car went on
    self.ui.started, self.ui.sm = True, SM(False, wire=True)
    assert self.updater.update() == UpdaterStatus.CAR_ON and not self.updater.allowed
    self.updater.press(self.warned.append)
    assert self.updater.update() == UpdaterStatus.CAR_ON and len(self.warned) == 1 and self.sent == []
    assert not self.params.get_bool("UpdateWhileOn")
    self.warned[0]()
    assert self.params.get_bool("UpdateWhileOn") and self.updater.update() == UpdaterStatus.CHECKING
    self.put(UpdaterState="idle", UpdaterFetchAvailable=True)
    self.ui.sm = SM(True, wire=True)
    self.updater.update()
    assert self.sent == [CHECK]
    self.put(UpdateFailedCount=1)
    self.updater.update()
    self.put(UpdateFailedCount=0)
    self.updater.press(self.warned.append)  # no second question
    assert self.updater.update() == UpdaterStatus.DOWNLOADING and len(self.warned) == 1

  def test_never_while_driving(self):
    self.ui.started, self.ui.sm = True, SM(True, message=True)
    self.updater.press(self.warned.append)
    moves = (("carState", "vEgoRaw", 0.5), ("selfdriveState", "enabled", True))
    for service, field, value in moves:
      for allowed in (False, True):
        self.put(UpdateWhileOn=allowed, UpdateAvailable=True)
        self.ui.sm = SM(True, message=True)
        setattr(self.ui.sm[service], field, value)
        assert self.updater.update() == UpdaterStatus.DRIVING and not UpdaterStatus.DRIVING.can_press
        self.updater.press(self.warned.append)
        self.updater.install()
        self.params.put_bool("UpdateWhileOn", False, block=True)
        self.warned[0]()  # the car went off while the question was open
        assert not self.params.get_bool("UpdateWhileOn") and not self.params.get_bool("DoReboot")
    assert len(self.warned) == 1 and self.sent == []

  def test_gps_says_that_it_moves_without_the_car(self):
    sm = SM(True)
    sm.alive["carState"] = sm.alive["selfdriveState"] = False
    assert not driving(sm)
    sm["gpsLocation"].speed = 10.0
    assert not driving(sm)  # no fix
    sm["gpsLocation"].hasFix = True
    assert driving(sm)

  def test_install(self):
    self.ui.started = True
    self.updater.install()
    assert not self.params.get_bool("DoReboot")
    self.put(UpdateWhileOn=True)
    self.updater.install()
    assert self.params.get_bool("DoReboot")

  def test_what_makes_it_count_as_on(self):
    words = set()
    for wire, message in ((True, False), (False, True), (True, True)):
      self.ui.sm = SM(True, wire, message)
      words.add(self.updater.why_on())
    assert words == {"the ignition wire", "the car's computer", "the ignition wire and the car's computer"}

  def test_last_error(self):
    assert self.updater.went_wrong() == ""
    self.put(LastUpdateException="command failed: ['git']\nfatal: unable to access 'x': Could not resolve host: github.com\n")
    assert self.updater.went_wrong().endswith("Could not resolve host: github.com")

  def test_can_be_pressed_after_the_updater_died(self):
    self.put(UpdaterState="finalizing update...")
    assert not self.updater.update().can_press
    self.ui.sm = SM(running=False)
    assert self.updater.update().can_press
    self.updater.press(self.warned.append)
    assert self.updater.update() == UpdaterStatus.CHECKING and self.sent == []  # nobody to ask yet
    self.put(UpdaterState="idle")
    self.ui.sm = SM(running=True)
    self.updater.update()
    assert self.sent == [CHECK]

  def test_waits_for_a_slow_start_and_gives_up_in_the_end(self):
    self.updater.press(self.warned.append)
    for _ in range(int(updater.NO_ANSWER_S) - 1):
      self.now += 1
      assert self.updater.update() == UpdaterStatus.CHECKING
    assert len(self.sent) > 1
    self.now += 2
    assert self.updater.update() == UpdaterStatus.NO_ANSWER and UpdaterStatus.NO_ANSWER.can_press
    self.updater.press(self.warned.append)
    assert self.updater.update() == UpdaterStatus.CHECKING

  def test_a_check_too_quick_to_see(self):
    self.put(UpdateFailedCount=1)
    self.updater.press(self.warned.append)
    self.updater.update()
    self.put(UpdateFailedCount=2)
    assert self.updater.update() == UpdaterStatus.FAILED

  def test_press_downloads_what_is_there(self):
    self.put(UpdaterFetchAvailable=True)
    self.updater.press(self.warned.append)
    assert self.updater.update() == UpdaterStatus.DOWNLOADING and self.sent == [DOWNLOAD]

  def test_another_branch_while_it_is_busy(self):
    self.put(UpdaterState="downloading...")
    self.updater.ask(CHECK)
    for _ in range(3):
      assert self.updater.update() == UpdaterStatus.DOWNLOADING
    assert self.sent == [CHECK]

  def test_switched_off(self):
    self.put(DisableUpdates=True)
    assert self.updater.update() == UpdaterStatus.SWITCHED_OFF and not UpdaterStatus.SWITCHED_OFF.can_press

  def test_both_screens_have_words_for_everything(self):
    for module in ("layouts", "mici.layouts"):
      page = importlib.import_module(f"openpilot.selfdrive.ui.{module}.settings.software")
      with self.subTest(module):
        assert set(UpdaterStatus) - set(page.STATUS_TEXT) <= {UpdaterStatus.UP_TO_DATE}
