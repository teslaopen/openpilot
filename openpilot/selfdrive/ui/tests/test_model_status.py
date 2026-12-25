"""Model file status: tiny pointers named, never offered as downloads."""
import os
import tempfile
import unittest

from openpilot.selfdrive.ui.lib.model_status import (
  classify_model_file, model_file_status, model_status_text, status_line,
)


class TestModelStatus(unittest.TestCase):
  def test_classify(self):
    self.assertEqual(classify_model_file(None), "missing")
    self.assertEqual(classify_model_file(133), "pointer")       # large-file stub
    self.assertEqual(classify_model_file(999_999), "pointer")
    self.assertEqual(classify_model_file(1_000_000), "present")
    self.assertEqual(classify_model_file(765_000_000), "present")

  def test_status_lines_are_honest(self):
    self.assertIn("NOT downloaded", status_line("Stock driving model", "pointer", 133))
    self.assertIn("missing", status_line("Stock driving model", "missing", None))
    self.assertIn("present, 42 MB", status_line("Stock driving model", "present", 42_000_000))

  def test_files_on_disk(self):
    with tempfile.TemporaryDirectory() as d:
      stub = os.path.join(d, "stub.onnx")
      with open(stub, "wb") as f:
        f.write(b"version https://git-lfs.github.com/spec/v1\n" + b"x" * 90)
      self.assertEqual(model_file_status(stub)[0], "pointer")
      self.assertEqual(model_file_status(os.path.join(d, "nope.onnx")), ("missing", None))
      text = model_status_text(d)
      self.assertIn("missing", text)
      self.assertIn("No downloads are offered", text)


if __name__ == "__main__":
  unittest.main()
