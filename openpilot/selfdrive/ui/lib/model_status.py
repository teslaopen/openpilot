"""Driving-model file status (experimental, display only).

There is no model catalog or download host in this build, so this never
offers a download and never switches models. It only answers, honestly:
is the stock driving model file really on the device, or is it a tiny
large-file pointer left by a clone without the large-file tool (about
130 bytes of text where hundreds of megabytes of weights should be)?
That failure looks like a broken install; naming it saves a reflash.
"""

import os

# Real model files are megabytes. Anything under this is a pointer stub
# or a truncated download, never usable weights.
MIN_MODEL_BYTES = 1_000_000

MODEL_FILES = (
  ("Stock driving model", "openpilot/selfdrive/modeld/models/driving_supercombo.onnx"),
  ("Big driving model", "openpilot/selfdrive/modeld/models/big_driving_tinygrad.pkl"),
)


def classify_model_file(size_bytes):
  """'missing', 'pointer' (tiny stub) or 'present' for a file size/None."""
  if size_bytes is None:
    return "missing"
  if size_bytes < MIN_MODEL_BYTES:
    return "pointer"
  return "present"


def model_file_status(path):
  try:
    size = os.path.getsize(path)
  except OSError:
    return "missing", None
  return classify_model_file(size), size


def status_line(label, status, size_bytes):
  if status == "present":
    return f"{label}: present, {size_bytes / 1e6:.0f} MB"
  if status == "pointer":
    return f"{label}: NOT downloaded (tiny {size_bytes}-byte pointer file, not the model)"
  return f"{label}: missing"


def model_status_text(basedir):
  lines = []
  for label, rel in MODEL_FILES:
    status, size = model_file_status(os.path.join(basedir, rel))
    lines.append(status_line(label, status, size))
  lines.append("Stock model only in this build. No downloads are offered here, "
               "and nothing switches models from this screen.")
  return "\n".join(lines)
