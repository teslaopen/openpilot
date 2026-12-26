import subprocess
import sys
import unittest

from openpilot.common.basedir import BASEDIR


class TestUnblockStdout(unittest.TestCase):
  def _exit_code(self, code: str) -> int:
    prog = f"import os, signal, sys\nfrom openpilot.system.manager.helpers import unblock_stdout\nunblock_stdout()\n{code}"
    return subprocess.run([sys.executable, "-c", prog], cwd=BASEDIR, stdout=subprocess.DEVNULL, timeout=30).returncode

  def test_exit_codes(self):
    self.assertEqual(self._exit_code("sys.exit(0)"), 0)
    self.assertEqual(self._exit_code("sys.exit(3)"), 3)
    # out of memory, crash in native code: must not read as a clean exit
    self.assertEqual(self._exit_code("os.kill(os.getpid(), signal.SIGKILL)"), 137)
    self.assertEqual(self._exit_code("os.kill(os.getpid(), signal.SIGSEGV)"), 139)


if __name__ == "__main__":
  unittest.main()
