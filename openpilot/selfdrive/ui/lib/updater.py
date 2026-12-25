"""What the updater is doing, and asking it for a check or a download. For the software pages of both screens.

The updater (system/updated) only runs while the car is off. It says what it does in UpdaterState, but it can't take that back
when it is stopped in the middle, so a state only counts while the updater runs."""
import subprocess
import threading
import time
from enum import Enum

from openpilot.cereal import log
from openpilot.common.swaglog import cloudlog

PROCESS = "openpilot.system.updated.updated"
CHECK, DOWNLOAD = "SIGUSR1", "SIGHUP"

ASK_AGAIN_S = 5.0     # it may just be starting. Asking twice before it begins counts once
NOT_RUNNING_S = 20.0  # the manager starts a crashed updater again after 5 s
NO_ANSWER_S = 120.0   # its first steps after the start can take a while on a full disk


class UpdaterStatus(Enum):
  CAR_ON = "car on"
  SWITCHED_OFF = "switched off"
  CHECKING = "checking..."
  DOWNLOADING = "downloading..."
  FINISHING = "finalizing update..."
  NO_ANSWER = "no answer"
  OFFLINE = "offline"
  FAILED = "failed"
  AVAILABLE = "available"
  READY = "ready to install"
  UP_TO_DATE = "up to date"
  NOT_CHECKED = "not checked"

  @property
  def can_press(self) -> bool:
    return self not in (UpdaterStatus.CAR_ON, UpdaterStatus.SWITCHED_OFF, *BUSY)


BUSY = (UpdaterStatus.CHECKING, UpdaterStatus.DOWNLOADING, UpdaterStatus.FINISHING)


def send(signal: str):
  threading.Thread(target=lambda: subprocess.run(["pkill", f"-{signal}", "-f", PROCESS], check=False), daemon=True).start()


class Updater:
  def __init__(self, ui_state):
    self._ui_state = ui_state
    self._params = ui_state.params
    self._asked: str | None = None  # the signal, until the updater begins
    self._asked_at = 0.0
    self._sent_at: float | None = None
    self._before: tuple = ()
    self._no_answer = False

  @property
  def running(self) -> bool:
    """True also while the manager hasn't said anything yet."""
    sm = self._ui_state.sm
    if not sm.alive["managerState"]:
      return True
    return any(p.name == "updated" and p.running for p in sm["managerState"].processes)

  def _results(self) -> tuple:
    """Changes when a check or a download is done, also one that was too quick to be seen in UpdaterState."""
    return str(self._params.get("LastUpdateTime")), self._params.get("UpdateFailedCount") or 0

  def ask(self, signal: str):
    cloudlog.info(f"software: asking the updater to {'download' if signal == DOWNLOAD else 'check'}")
    self._asked, self._asked_at, self._sent_at = signal, time.monotonic(), None
    self._before = self._results()
    self._no_answer = False

  def press(self):
    """Downloads what the last check found, otherwise checks."""
    status = self.update()
    if status.can_press:
      self.ask(DOWNLOAD if status == UpdaterStatus.AVAILABLE else CHECK)

  def update(self) -> UpdaterStatus:
    if self._ui_state.started:
      self._asked, self._no_answer = None, False
      return UpdaterStatus.CAR_ON
    if self._params.get_bool("DisableUpdates"):
      self._asked, self._no_answer = None, False
      return UpdaterStatus.SWITCHED_OFF

    running = self.running
    state = self._params.get("UpdaterState")
    if running and state in {s.value for s in BUSY}:
      if self._asked is not None and self._sent_at is None:
        send(self._asked)  # another branch was picked meanwhile: the updater looks at it when it's done with this
      self._asked, self._no_answer = None, False
      return UpdaterStatus(state)

    if self._asked is not None:
      now = time.monotonic()
      if self._sent_at is not None and self._results() != self._before:
        self._asked = None
      elif now - self._asked_at > (NO_ANSWER_S if running else NOT_RUNNING_S):
        cloudlog.error(f"software: no answer from the updater, running: {running}")
        self._asked, self._no_answer = None, True
      else:
        if running and (self._sent_at is None or now - self._sent_at > ASK_AGAIN_S):
          self._sent_at = now
          send(self._asked)
        return UpdaterStatus.DOWNLOADING if self._asked == DOWNLOAD else UpdaterStatus.CHECKING

    if self._no_answer:
      return UpdaterStatus.NO_ANSWER
    if self._params.get("UpdateFailedCount"):
      online = self._ui_state.sm["deviceState"].networkType != log.DeviceState.NetworkType.none
      return UpdaterStatus.FAILED if online else UpdaterStatus.OFFLINE
    if self._params.get_bool("UpdaterFetchAvailable"):
      return UpdaterStatus.AVAILABLE
    if self._params.get_bool("UpdateAvailable"):
      return UpdaterStatus.READY
    return UpdaterStatus.UP_TO_DATE if self._params.get("LastUpdateTime") else UpdaterStatus.NOT_CHECKED
