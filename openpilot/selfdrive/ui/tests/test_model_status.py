import tempfile
import unittest
from pathlib import Path

from openpilot.selfdrive.ui.lib.model_status import MODELS, model_status


class TestModelStatus(unittest.TestCase):
  def test_states(self):
    with tempfile.TemporaryDirectory() as d:
      folder = Path(d)
      assert all("not downloaded" in line for line in model_status(folder))
      for _, _, source in MODELS:
        (folder / source).write_text("version https://git-lfs.github.com/spec/v1\n" + "x" * 90)
      assert all("not downloaded" in line for line in model_status(folder))
      for _, _, source in MODELS:
        (folder / source).write_bytes(b"0" * 2_000_000)
      assert all("not built yet" in line for line in model_status(folder))
      for _, built, _ in MODELS:
        (folder / built).write_bytes(b"0" * 42_000_000)
      assert model_status(folder) == ["Driving: ready, 42 MB", "Driver monitoring: ready, 42 MB"]


if __name__ == "__main__":
  unittest.main()
