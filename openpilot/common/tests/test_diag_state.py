import json
import time

from openpilot.common.diag_state import (format_elapsed, last_log_lines, read_diag_state,
                                         stale_level, trim_log, write_diag_state)


def test_format_elapsed():
  assert format_elapsed(0) == "0s"
  assert format_elapsed(59) == "59s"
  assert format_elapsed(61) == "1m 01s"
  assert format_elapsed(3661) == "1h 01m"
  assert format_elapsed(-5) == "0s"


def test_stale_level():
  assert stale_level(0) == "ok"
  assert stale_level(119) == "ok"
  assert stale_level(120) == "amber"
  assert stale_level(599) == "amber"
  assert stale_level(600) == "red"


def test_write_read_roundtrip(tmp_path):
  path = str(tmp_path / "diag-state.json")
  state = write_diag_state("build", "Building", percent=79, path=path, now=1000.0)
  assert state["percent"] == 79
  assert "several minutes" in state["hint"]
  assert read_diag_state(path)["step"] == "Building"
  with open(path) as f:
    assert json.load(f)["phase"] == "build"


def test_started_at_kept_across_steps(tmp_path):
  path = str(tmp_path / "diag-state.json")
  write_diag_state("launch", "Starting", path=path, now=1000.0)
  state = write_diag_state("build", "Building", percent=150, path=path, now=1100.0)
  assert state["started_at"] == 1000.0
  assert state["updated_at"] == 1100.0
  assert state["percent"] == 100.0  # clamped


def test_done_resets_started_at(tmp_path):
  path = str(tmp_path / "diag-state.json")
  write_diag_state("manager", "Starting", path=path, now=1000.0)
  write_diag_state("done", "Done", path=path, now=1010.0)
  state = write_diag_state("launch", "Starting again", path=path, now=2000.0)
  assert state["started_at"] == 2000.0


def test_step_update_keeps_progress(tmp_path):
  path = str(tmp_path / "diag-state.json")
  write_diag_state("build", "Building", percent=79, detail="Pass 1", path=path, now=1000.0)
  state = write_diag_state("build", "launch: some step", path=path, now=1001.0)
  assert state["percent"] == 79
  assert state["detail"] == "Pass 1"
  # A new phase starts clean.
  state = write_diag_state("manager", "Starting", path=path, now=1002.0)
  assert state["percent"] is None


def test_missing_and_corrupt_state(tmp_path):
  assert read_diag_state(str(tmp_path / "nope.json")) is None
  bad = tmp_path / "bad.json"
  bad.write_text("{not json")
  assert read_diag_state(str(bad)) is None


def test_last_log_lines(tmp_path):
  log = tmp_path / "install-debug.log"
  log.write_text("\n".join(f"line {i}" for i in range(10)) + "\n\n")
  assert last_log_lines(3, path=str(log)) == ["line 7", "line 8", "line 9"]
  assert last_log_lines(3, path=str(tmp_path / "missing.log")) == []


def test_last_log_lines_reads_only_the_end(tmp_path):
  log = tmp_path / "install-debug.log"
  with open(log, "wb") as f:
    f.truncate(2 * 1024 ** 3)  # sparse, would take seconds and gigabytes to read whole
    f.seek(0, 2)
    f.write(b"\nlast line\n")
  start = time.monotonic()
  assert last_log_lines(1, path=str(log)) == ["last line"]
  assert time.monotonic() - start < 0.1


def test_trim_log(tmp_path):
  log = tmp_path / "install-debug.log"
  assert not trim_log(path=str(log))
  log.write_text("".join(f"line {i}\n" for i in range(1000)))
  assert not trim_log(path=str(log), max_bytes=100000, keep_bytes=100)
  assert trim_log(path=str(log), max_bytes=1000, keep_bytes=100)
  lines = log.read_text().splitlines()
  assert log.stat().st_size <= 100 and lines[-1] == "line 999"
  assert all(ln.startswith("line ") for ln in lines)


def test_reboot_button_hit_both_screens():
  from openpilot.common.diag_state import point_in_reboot_button, reboot_button_rect
  for big, w, h in ((True, 2160, 1080), (False, 536, 240)):
    bx, by, bw, bh = reboot_button_rect(big)
    assert bx + bw <= w and by + bh <= h
    assert point_in_reboot_button(bx + bw / 2, by + bh / 2, big)
    assert point_in_reboot_button(bx, by, big)
    assert not point_in_reboot_button(10, 10, big)
