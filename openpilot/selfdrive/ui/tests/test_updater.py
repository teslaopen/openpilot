import importlib
from unittest import mock

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib import updater
from openpilot.selfdrive.ui.lib.updater import BUSY, CHECK, DOWNLOAD, Updater, UpdaterStatus

NetworkType = log.DeviceState.NetworkType


class SM(dict):
  def __init__(self, running: bool):
    manager, device = log.ManagerState.new_message(), log.DeviceState.new_message(networkType=NetworkType.wifi)
    manager.processes = [{"name": "ui", "running": True}, {"name": "updated", "running": running}]
    super().__init__(managerState=manager, deviceState=device)
    self.alive = {"managerState": True}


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

  def test_never_while_the_car_is_on(self):
    self.put(UpdaterState="downloading...")  # stopped halfway when the car went on
    self.ui.started = True
    assert self.updater.update() == UpdaterStatus.CAR_ON and not UpdaterStatus.CAR_ON.can_press
    self.updater.press()
    self.updater.update()
    assert self.sent == []

  def test_can_be_pressed_after_the_updater_died(self):
    self.put(UpdaterState="finalizing update...")
    assert not self.updater.update().can_press
    self.ui.sm = SM(running=False)
    assert self.updater.update().can_press
    self.updater.press()
    assert self.updater.update() == UpdaterStatus.CHECKING and self.sent == []  # nobody to ask yet
    self.put(UpdaterState="idle")
    self.ui.sm = SM(running=True)
    self.updater.update()
    assert self.sent == [CHECK]

  def test_waits_for_a_slow_start_and_gives_up_in_the_end(self):
    self.updater.press()
    for _ in range(int(updater.NO_ANSWER_S) - 1):
      self.now += 1
      assert self.updater.update() == UpdaterStatus.CHECKING
    assert len(self.sent) > 1
    self.now += 2
    assert self.updater.update() == UpdaterStatus.NO_ANSWER and UpdaterStatus.NO_ANSWER.can_press
    self.updater.press()
    assert self.updater.update() == UpdaterStatus.CHECKING

  def test_a_check_too_quick_to_see(self):
    self.put(UpdateFailedCount=1)
    self.updater.press()
    self.updater.update()
    self.put(UpdateFailedCount=2)
    assert self.updater.update() == UpdaterStatus.FAILED

  def test_press_downloads_what_is_there(self):
    self.put(UpdaterFetchAvailable=True)
    self.updater.press()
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
