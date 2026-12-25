"""Are the driving models really on this comma? Reads file sizes only.

An install that could not download its large files keeps tiny text placeholders in their place.
The comma then starts but never gets a path, which looks like a broken install.
"""
from pathlib import Path

from openpilot.selfdrive.modeld.helpers import MODELS_DIR

MIN_MODEL_BYTES = 1_000_000

# name, file the comma runs, file it is built from
MODELS = (
  ("Driving", "driving_tinygrad.pkl", "driving_supercombo.onnx"),
  ("Driver monitoring", "dmonitoring_model_tinygrad.pkl", "dmonitoring_model.onnx"),
)


def _size(path: Path) -> int:
  try:
    return path.stat().st_size
  except OSError:
    return 0


def model_status(models_dir: Path = MODELS_DIR) -> list[str]:
  lines = []
  for name, built, source in MODELS:
    built_size, source_size = _size(models_dir / built), _size(models_dir / source)
    if built_size >= MIN_MODEL_BYTES:
      lines.append(f"{name}: ready, {built_size / 1e6:.0f} MB")
    elif source_size >= MIN_MODEL_BYTES:
      lines.append(f"{name}: downloaded, not built yet. Restart the comma.")
    else:
      lines.append(f"{name}: not downloaded. Connect to Wi-Fi and install again.")
  return lines
