import os
import signal
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.system.manager.process_config import managed_processes
from openpilot.system.updated import updated


class Stop(BaseException):
  pass


class TestUpdated(OpenpilotTestCase):
  """The updater's loop on a small repository. The overlay is a plain copy here, because a real one needs root."""
  def setUp(self):
    super().setUp()
    self.params = Params()
    root = Path(self.enterContext(tempfile.TemporaryDirectory()))
    self.remote, self.base, self.merged, self.final = (root / n for n in ("remote", "openpilot", "merged", "finalized"))
    self.git(root, "init", "-q", "-b", "preapone", str(self.remote))
    self.new_version()
    self.git(root, "clone", "-q", str(self.remote), str(self.base))
    self.git(root, "clone", "-q", str(self.remote), str(self.merged))
    for name, value in (("BASEDIR", str(self.base)), ("OVERLAY_MERGED", str(self.merged)), ("FINALIZED", str(self.final)),
                        ("STAGING_ROOT", str(root / "staging")), ("OVERLAY_INIT", root / "init"), ("LOCK_FILE", str(root / "lock")),
                        ("init_overlay", lambda: None), ("system_time_valid", lambda: True)):
      self.enterContext(mock.patch.object(updated, name, value))
    self.enterContext(mock.patch.object(updated.os, "setpgrp"))
    self.fetches = 0
    self.enterContext(mock.patch.object(updated.Updater, "fetch_update", self.fetch))
    for sig in (signal.SIGHUP, signal.SIGUSR1):
      self.addCleanup(signal.signal, sig, signal.getsignal(sig))

  @staticmethod
  def git(cwd, *args):
    return subprocess.check_output(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, stderr=subprocess.STDOUT, text=True).strip()

  def new_version(self):
    self.git(self.remote, "commit", "-q", "--allow-empty", "-m", "new")

  def fetch(self):
    """What fetch_update leaves behind."""
    self.fetches += 1
    self.git(self.merged, "fetch", "-q", "origin")
    self.git(self.merged, "reset", "-q", "--hard", "origin/preapone")
    subprocess.check_call(["rm", "-rf", str(self.final)])
    subprocess.check_call(["cp", "-r", str(self.merged), str(self.final)])
    (self.final / ".overlay_consistent").touch()

  def run_rounds(self, *between):
    """Runs the updater. Each time it would sleep, the next of these happens."""
    steps = iter(between)
    def sleep(helper, t):
      step = next(steps, None)
      if step is None:
        raise Stop
      step()
    with mock.patch.object(updated.WaitTimeHelper, "sleep", sleep), self.assertRaises(Stop):
      updated.main()

  @staticmethod
  def wait():
    pass

  @staticmethod
  def press_check():
    os.kill(os.getpid(), signal.SIGUSR1)

  @staticmethod
  def press_download():
    os.kill(os.getpid(), signal.SIGHUP)

  def test_nothing_new_is_not_downloaded_again(self):
    self.run_rounds(self.wait, self.wait, self.wait)
    assert self.fetches == 0
    assert self.params.get("UpdaterState") == "idle" and self.params.get("LastUpdateTime") is not None
    assert not self.params.get_bool("UpdaterFetchAvailable") and not self.params.get_bool("UpdateAvailable")

  def test_a_new_version_is_downloaded_once(self):
    self.new_version()
    self.run_rounds(self.wait, self.wait, self.wait)
    assert self.fetches == 1
    assert self.params.get_bool("UpdateAvailable") and not self.params.get_bool("UpdaterFetchAvailable")
    self.new_version()  # after a restart of the updater, which drops the old download
    self.run_rounds(self.wait, self.wait)
    assert self.fetches == 2

  def test_a_download_stopped_halfway_is_not_up_to_date(self):
    self.new_version()
    self.fetch()
    (self.final / ".overlay_consistent").unlink()
    self.run_rounds(self.press_check)
    assert self.fetches == 1 and self.params.get_bool("UpdaterFetchAvailable")
    self.run_rounds(self.press_check, self.press_download)
    assert self.fetches == 2 and self.params.get_bool("UpdateAvailable")

  def test_a_cut_off_download_still_shows_after_a_restart(self):
    self.run_rounds(self.wait)
    self.new_version()
    with mock.patch.object(updated.Updater, "fetch_update", side_effect=Stop), self.assertRaises(Stop):
      self.run_rounds(self.wait)
      raise Stop
    self.run_rounds()  # started again, before its first look
    assert self.params.get_bool("UpdaterFetchAvailable")

  def test_a_check_asked_for_during_a_download_stays_a_check(self):
    self.new_version()
    real = self.fetch
    def fetch(_):
      real()
      self.press_check()
      self.new_version()
    with mock.patch.object(updated.Updater, "fetch_update", fetch):
      self.run_rounds(self.wait, self.wait)
    assert self.fetches == 1 and self.params.get_bool("UpdaterFetchAvailable")

  def test_metered(self):
    self.params.put_bool("NetworkMetered", True, block=True)
    self.run_rounds(self.wait)  # nothing new counts as a download for the three days
    self.new_version()
    self.run_rounds(self.wait)
    assert self.fetches == 0 and self.params.get_bool("UpdaterFetchAvailable")
    self.run_rounds(self.press_download)
    assert self.fetches == 1

  def test_runs_only_with_the_car_off(self):
    p = managed_processes["updated"]
    assert p.should_run(False, self.params, None) and not p.should_run(True, self.params, None)
    self.params.put_bool("UpdateWhileOn", True, block=True)
    assert p.should_run(True, self.params, None)
    assert p.restart_if_crash
    self.params.put_bool("DisableUpdates", True, block=True)
    assert not p.should_run(False, self.params, None) and not p.should_run(True, self.params, None)
