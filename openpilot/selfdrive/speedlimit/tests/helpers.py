"""What these tests need beside openpilot's own test class. Its test functions ask for things by name (common/test.py)."""
import contextlib
import math
import re
import tempfile
from pathlib import Path


def tmp_path():
  with tempfile.TemporaryDirectory() as folder:
    yield Path(folder)


@contextlib.contextmanager
def raises(kind, match=""):
  try:
    yield
  except kind as e:
    assert re.search(match, str(e)), f"{e!r} doesn't say {match!r}"
  else:
    raise AssertionError(f"{kind} was not raised")


def near(a: float, b: float, off: float = 1e-6) -> bool:
  return math.isclose(a, b, abs_tol=off)
