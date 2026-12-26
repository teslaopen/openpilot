import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from openpilot.common.basedir import BASEDIR


class TestLfsSh(unittest.TestCase):
  """tools/lfs.sh runs for both the installer, which must go on, and the updater, which must not"""

  def _pull(self, checkout: Path, staging: Path, lfs_ok: bool) -> int:
    (checkout / "tools").mkdir(parents=True)
    shutil.copy(os.path.join(BASEDIR, "tools/lfs.sh"), checkout / "tools/lfs.sh")
    lfs = checkout / "lfs.py"
    lfs.write_text(f"#!/bin/sh\nexit {0 if lfs_ok else 3}\n")
    lfs.chmod(0o755)
    return subprocess.run([str(checkout / "tools/lfs.sh"), "pull"], cwd="/", env={**os.environ, "STAGING_ROOT": str(staging)},
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode

  def test_exit_code(self):
    for in_staging, lfs_ok, expected in ((True, False, 3), (True, True, 0), (False, False, 0), (False, True, 0)):
      with self.subTest(in_staging=in_staging, lfs_ok=lfs_ok), tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        staging = root / "safe_staging"
        checkout = (staging if in_staging else root) / "merged"
        self.assertEqual(self._pull(checkout, staging, lfs_ok), expected)


if __name__ == "__main__":
  unittest.main()
