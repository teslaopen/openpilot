import os
import signal
import time
from unittest import mock

from opendbc.car.structs import car
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.system.manager import process
from openpilot.system.manager.process_config import managed_processes
from openpilot.system.manager.process import DaemonProcess, PythonProcess, ensure_running

# A second start of these in the middle of a drive is not a clean one: the drive ends with a warning, as upstream
ENDS_THE_DRIVE = {"pandad", "card", "selfdrived", "hardwared", "camerad", "encoderd", "loggerd"}
# Not while driving, or not in a car
OTHER = {"_pandad", "webcamerad", "stream_encoderd", "webrtcd", "joystick", "joystickd", "maneuversd", "lateral_maneuversd", "updated", "tombstoned"}


def sleeps(*_):
  signal.signal(signal.SIGINT, signal.SIG_DFL)
  time.sleep(60)


def crashes(*_):
  os._exit(1)


class TestComesBack(OpenpilotTestCase):
  def test_every_program_is_sorted(self):
    back = {p.name for p in managed_processes.values() if p.restart_if_crash}
    rest = {p.name for p in managed_processes.values() if not p.restart_if_crash and not isinstance(p, DaemonProcess)}
    assert rest == ENDS_THE_DRIVE | OTHER, "a new program: does it come back after a crash?"
    assert {"soundd", "modeld", "plannerd", "radard", "dmonitoringd", "ui", "controlsd"} <= back

  def run_one(self, target, crash=True, **kwargs):
    p = PythonProcess("stand-in", "none", lambda *_: True, **kwargs)
    p.launcher = target
    self.addCleanup(lambda: p.stop(sig=signal.SIGKILL))
    def step():
      ensure_running({"x": p}.values(), True, Params(), car.CarParams.new_message())
    return p, step

  @staticmethod
  def kill(p):
    os.kill(p.proc.pid, signal.SIGKILL)
    p.proc.join(5)
    assert not p.proc.is_alive()

  def test_killed_once(self):
    p, step = self.run_one(sleeps, restart_if_crash=True)
    step()
    first = p.proc.pid
    self.kill(p)
    step()
    assert p.proc.is_alive() and p.proc.pid != first and p.get_process_state_msg().running

  def test_without_it_stays_dead(self):
    p, step = self.run_one(sleeps)
    step()
    self.kill(p)
    step()
    assert not p.get_process_state_msg().running and p.get_process_state_msg().shouldBeRunning

  def test_one_that_always_crashes_waits_and_is_reported(self):
    p, step = self.run_one(crashes, restart_if_crash=True)
    now = 100.0
    starts = []
    with mock.patch.object(process.time, "monotonic", lambda: now):
      for _ in range(40):
        step()
        starts.append(p.proc.pid)
        p.proc.join(5)
        assert not p.get_process_state_msg().running and p.get_process_state_msg().shouldBeRunning
        now += 0.5
    assert len(set(starts)) <= 5  # at most every 5 s
