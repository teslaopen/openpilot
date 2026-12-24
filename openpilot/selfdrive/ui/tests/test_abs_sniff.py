"""Stage-gating and recorder tests for the ABS CAN sniff test.

Pure logic only: no messaging, no car, no transmit path exists to test.
"""
import json

from openpilot.selfdrive.ui.lib.abs_sniff import STAGES, AbsSniffTest


class FakeClock:
  def __init__(self):
    self.now = 1000.0

  def __call__(self):
    return self.now

  def advance(self, seconds):
    self.now += seconds


def make(tmp_path, speed=None):
  clock = FakeClock()
  state = {"speed": 0.0}
  test = AbsSniffTest(speed_mph_fn=lambda: state["speed"], clock=clock, out_dir=str(tmp_path))
  return test, clock, state


def complete_stage(test):
  assert test.start_stage()
  assert test.end_stage()
  assert test.confirm_safe()


def test_locked_stage_cannot_start(tmp_path):
  test, _, _ = make(tmp_path)
  assert not test.start_stage()  # safety screen not accepted yet
  assert test.accept_safety()
  assert test.stage_index == 0
  assert not test.start_stage(1)  # skipping ahead is impossible
  assert not test.start_stage(3)
  assert test.start_stage(0)
  assert not test.start_stage()  # already recording


def test_abort_does_not_unlock(tmp_path):
  test, _, _ = make(tmp_path)
  test.accept_safety()
  complete_stage(test)  # baseline done, stage 1 unlocked
  assert test.stage_index == 1
  assert test.start_stage()
  test.record_frame(0, 0x135, b"\x00" * 5)
  assert test.abort()
  assert test.state == "ready"
  assert test.stage_index == 1  # still on the aborted stage
  assert test.stage_status(2) == "locked"
  assert not test.start_stage(2)
  assert test.start_stage(1)  # retry same stage is allowed


def test_safety_confirmation_unlocks_exactly_next(tmp_path):
  test, _, _ = make(tmp_path)
  test.accept_safety()
  assert test.start_stage()
  assert test.end_stage()
  assert test.state == "confirm"
  assert not test.start_stage()  # nothing starts from the confirm screen
  assert test.stage_status(1) == "locked"
  assert test.confirm_safe()
  assert test.stage_index == 1
  assert test.stage_status(0) == "done"
  assert test.stage_status(1) == "current"
  assert test.stage_status(2) == "locked"
  assert not test.confirm_safe()  # cannot confirm twice / skip


def test_not_safe_stops_and_locks_everything(tmp_path):
  test, _, _ = make(tmp_path)
  test.accept_safety()
  complete_stage(test)
  assert test.start_stage()
  assert test.end_stage()
  assert test.confirm_not_safe()
  assert test.state == "stopped"
  assert not test.start_stage()
  test.restart()
  assert test.state == "safety"
  assert test.stage_index == 0
  assert all(test.stage_status(i) == ("current" if i == 0 else "locked") for i in range(len(STAGES)))


def test_baseline_auto_ends_but_does_not_unlock(tmp_path):
  test, clock, _ = make(tmp_path)
  test.accept_safety()
  assert test.start_stage()
  clock.advance(29.0)
  test.update()
  assert test.recording
  clock.advance(1.5)
  test.update()
  assert test.state == "confirm"  # ended itself, still needs user confirmation
  assert test.stage_index == 0


def test_over_speed_flag_and_target_counts(tmp_path):
  test, _, state = make(tmp_path)
  test.accept_safety()
  complete_stage(test)
  complete_stage(test)
  assert test.stage.target_mph == 1.0
  assert test.stage.band == (0.5, 1.5)
  assert test.start_stage()
  state["speed"] = 1.0
  assert test.speed_state() == "in band"
  test.record_frame(0, 0x145, b"\x01\x02\x03\x04\x05\x06\x07\x08")
  state["speed"] = 4.0
  assert test.speed_state() == "too fast"
  test.record_frame(0, 0x145, b"\x01" * 8)
  test.record_frame(2, 0x999, b"\x00")  # unwatched frame still logged
  assert test.end_stage()
  result = test.results[test.stage_index]
  assert result.frames == 3
  assert result.over_speed_frames == 2
  assert result.max_speed_mph == 4.0
  assert test.counts[0x145] == 2
  summary = test.summary()
  assert "0x145" in summary["present"]
  assert "0x115" in summary["absent"]
  assert "0x175" in summary["absent"]
  assert summary["expected_absent_seen"] == []


def test_expected_absent_frame_reported(tmp_path):
  test, _, _ = make(tmp_path)
  test.accept_safety()
  assert test.start_stage()
  test.record_frame(0, 0x553, b"\x00" * 8)
  summary = test.summary()
  assert summary["expected_absent_seen"] == ["0x553"]
  assert any("expected-absent frames were seen" in line for line in test.summary_lines())


def test_log_file_format(tmp_path):
  test, _, state = make(tmp_path)
  test.accept_safety()
  assert test.start_stage()
  state["speed"] = 0.0
  test.marker("brake_pressed")
  test.record_frame(0, 0x208, b"\x10\x20\x30\x40")
  assert test.end_stage()
  assert test.confirm_safe()
  test.close()
  lines = [json.loads(line) for line in open(test.session_path)]
  types = [line["type"] for line in lines]
  assert types[0] == "session_start"
  assert lines[0]["listen_only"] is True
  assert "stage_start" in types and "marker" in types and "stage_end" in types
  frame = next(line for line in lines if line["type"] == "frame")
  assert frame["id"] == "0x208" and frame["data"] == "10203040" and frame["bus"] == 0
  assert frame["stage"] == "parked_baseline" and frame["over_speed"] is False
  assert types[-1] == "summary"
  assert lines[-1]["target_counts"]["0x208"] == 1


def test_close_while_recording_aborts_without_unlock(tmp_path):
  test, _, _ = make(tmp_path)
  test.accept_safety()
  assert test.start_stage()
  test.close()
  assert not test.recording
  assert test.stage_index == 0
  assert test.results[0].outcome == "aborted"


def test_stage_bands():
  bands = {s.id: s.band for s in STAGES}
  assert bands["parked_baseline"] == (0.0, 0.5)
  assert bands["brake_1mph"] == (0.5, 1.5)
  assert bands["brake_2mph"] == (1.5, 2.5)
  assert bands["brake_3mph"] == (2.5, 3.5)
  assert bands["brake_4mph"] == (3.5, 4.5)
  assert bands["brake_5mph"] == (4.5, 5.5)
  assert bands["control_3mph"] == (2.5, 3.5)
  assert [s.target_mph for s in STAGES] == [None, None, 1.0, 2.0, 3.0, 4.0, 5.0, 3.0]


# ----- disc-wipe passive run -----
from openpilot.selfdrive.ui.lib.abs_sniff import DiscWipePassiveRun, decode_disc_wipe_frame


def make_wipe(tmp_path, speed=55.0):
  clock = FakeClock()
  state = {"speed": speed}
  run = DiscWipePassiveRun(speed_mph_fn=lambda: state["speed"], clock=clock, out_dir=str(tmp_path))
  return run, clock, state


def test_disc_wipe_starts_only_on_tap_and_independent_of_staged_locks(tmp_path):
  # A fresh staged test is still locked at safety; the disc-wipe run
  # neither needs it nor unlocks anything in it.
  staged, _, _ = make(tmp_path)
  run, _, _ = make_wipe(tmp_path)
  assert run.state == "instructions"
  assert not run.marker("wipers_continuous")  # nothing records before Start
  run.record_frame(0, 0x208, bytes([0x10, 0, 0, 0]))
  assert run.total_frames == 0
  assert run.start()
  assert not run.start()  # already recording
  assert staged.state == "safety" and staged.stage_index == 0
  assert run.end()
  assert staged.state == "safety" and staged.stage_index == 0


def test_disc_wipe_decode_unity_layout():
  assert decode_disc_wipe_frame(0x208, bytes([0x10, 0, 0, 0])) == {"disc_wipe_request": 1}
  assert decode_disc_wipe_frame(0x208, bytes([0x20, 0, 0, 0])) == {"disc_wipe_request": 2}
  assert decode_disc_wipe_frame(0x208, bytes([0x00, 0, 0, 0])) == {"disc_wipe_request": 0}
  decoded = decode_disc_wipe_frame(0x135, bytes([0x10, 0, 0, 0, 0]))
  assert decoded["disc_wiping_active"] is True and decoded["abs_brake_event"] is False
  # pressure raw 200 -> 200*0.25-42.5 = 7.5 bar relative; bits 32-41
  frame = bytearray(8)
  frame[4] = 200 & 0xFF
  frame[5] = (200 >> 8) & 0x03
  decoded = decode_disc_wipe_frame(0x145, bytes(frame))
  assert decoded["master_cyl_pressure_raw"] == 200
  assert decoded["master_cyl_pressure_bar_relative"] == 7.5
  assert decode_disc_wipe_frame(0x115, b"\x00" * 6) is None
  assert decode_disc_wipe_frame(0x208, b"") is None


def test_disc_wipe_events_markers_and_summary(tmp_path):
  run, clock, state = make_wipe(tmp_path)
  assert run.start()
  run.marker("wipers_continuous")
  clock.advance(60.0)
  run.update()  # speed sample at 55 mph
  run.record_frame(0, 0x208, bytes([0x10, 0, 0, 0]))   # light request starts
  clock.advance(0.5)
  run.record_frame(0, 0x135, bytes([0x10, 0, 0, 0, 0]))  # wipe active
  frame = bytearray(8); frame[4] = 200
  run.record_frame(0, 0x145, bytes(frame))
  clock.advance(2.0)
  run.record_frame(0, 0x208, bytes([0x00, 0, 0, 0]))   # request ends (held 2.5 s)
  clock.advance(1.0)
  run.record_frame(0, 0x135, bytes([0x00, 0, 0, 0, 0]))  # wipe active ends (3.0 s)
  run.marker("rain_heavier")
  state["speed"] = 60.0
  clock.advance(0.2)
  run.update()
  assert run.end()
  summary = run.summary()
  assert summary["run"] == "disc_wipe_passive"
  assert summary["target_counts"]["0x208"] == 2
  assert summary["target_counts"]["0x135"] == 2
  assert summary["target_counts"]["0x145"] == 1
  assert "0x115" in summary["absent"]
  assert summary["max_speed_mph"] == 60.0
  assert [m["marker"] for m in summary["markers"]] == ["wipers_continuous", "rain_heavier"]
  decoded = summary["decoded_unity_layout_unproven"]
  assert decoded["request_events"] == [{"value": 1, "start_s": 60.0, "hold_s": 2.5}]
  assert decoded["wipe_active_events"][0]["duration_s"] == 3.0
  assert decoded["wipe_active_events"][0]["delay_from_request_s"] == 0.5
  assert decoded["pressure_bar_relative_max"] == 7.5
  lines = [json.loads(line) for line in open(run.session_path)]
  assert lines[0]["type"] == "session_start" and lines[0]["listen_only"] is True
  frames = [line for line in lines if line["type"] == "frame"]
  assert all(f["stage"] == "disc_wipe_passive" and f["data"] for f in frames)
  assert frames[0]["decoded_unity_layout_unproven"] == {"disc_wipe_request": 1}
  assert lines[-1]["type"] == "summary"
  assert any("wipe request event" in line for line in run.summary_lines())


def test_disc_wipe_abort_and_close_keep_partial_log(tmp_path):
  run, clock, _ = make_wipe(tmp_path)
  assert run.start()
  run.record_frame(0, 0x208, bytes([0x20, 0, 0, 0]))  # strong, still open at abort
  clock.advance(5.0)
  assert run.abort()
  assert run.state == "aborted"
  assert not run.end()
  decoded = run.summary()["decoded_unity_layout_unproven"]
  assert decoded["request_events"][0]["value"] == 2
  assert decoded["request_events"][0]["still_open_at_end"] is True
  lines = [json.loads(line) for line in open(run.session_path)]
  assert lines[-1]["type"] == "summary" and lines[-1]["outcome"] == "aborted"

  run2, _, _ = make_wipe(tmp_path)
  assert run2.start()
  run2.close()  # leaving page aborts, keeps log
  assert run2.state == "aborted" and not run2.recording



# ----- four ABS/stability pressure-event sequences -----
from openpilot.selfdrive.ui.lib.abs_sniff import EVENT_ORDER, EVENT_SEQUENCES, AbsEventTest


def make_event(tmp_path, sequence_id):
  clock = FakeClock()
  state = {"speed": 0.0}
  test = AbsEventTest(sequence_id, speed_mph_fn=lambda: state["speed"], clock=clock, out_dir=str(tmp_path))
  return test, clock, state


def test_event_sequences_defined_with_gating_shape():
  assert EVENT_ORDER == ("hill_hold", "traction", "diagnostic_bleed", "abs_stop")
  assert [s.id for s in EVENT_SEQUENCES["hill_hold"].stages] == [
    "hill_uphill_drive", "hill_downhill_reverse", "hill_uphill_long_wait"]
  assert [s.target_mph for s in EVENT_SEQUENCES["abs_stop"].stages] == [10.0, 15.0, 20.0]
  assert all(s.ceiling_mph == 15.0 for s in EVENT_SEQUENCES["traction"].stages)
  prefixes = {seq.file_prefix for seq in EVENT_SEQUENCES.values()}
  assert len(prefixes) == 4
  for seq in EVENT_SEQUENCES.values():
    assert seq.safety_lines and seq.purpose
    for stage in seq.stages:
      assert stage.markers and stage.short_title and stage.short_instruction
      assert len(stage.markers) <= 6  # UI marker slots


def test_event_gating_abort_and_not_safe(tmp_path):
  for sequence_id in EVENT_ORDER:
    test, _, _ = make_event(tmp_path, sequence_id)
    assert not test.start_stage()  # safety not accepted
    assert test.accept_safety()
    assert not test.start_stage(1)  # locked stage cannot start
    assert test.start_stage(0)
    assert test.abort()
    assert test.stage_index == 0 and test.stage_status(1) == "locked"  # abort never unlocks
    assert test.start_stage(0)  # retry same stage
    assert test.end_stage()
    assert test.confirm_safe()
    assert test.stage_index == 1  # exactly next unlocked
    assert not test.start_stage(2)
    assert test.start_stage(1)
    assert test.end_stage()
    assert test.confirm_not_safe()
    assert test.state == "stopped"
    assert not test.start_stage()


def test_event_full_run_summary_and_log(tmp_path):
  test, clock, state = make_event(tmp_path, "hill_hold")
  test.accept_safety()
  # Stage 1: pedal released, hill flag on then off, car moves at 1.2 s.
  assert test.start_stage()
  test.marker("pedal_released")
  test.record_frame(0, 0x135, bytes([0x01, 0, 0, 0, 0]))  # hill_start_assist=1 (Unity layout)
  clock.advance(1.2)
  test.record_frame(0, 0x135, bytes([0x00, 0, 0, 0, 0]))
  test.marker("car_moved")
  test.record_frame(0, 0x145, bytes([0, 0x20, 0, 0, 200, 0, 0, 0]))
  assert test.end_stage() and test.confirm_safe()
  for _ in range(2):
    assert test.start_stage()
    clock.advance(2.0)
    assert test.end_stage() and test.confirm_safe()
  assert test.state == "done"
  summary = test.summary()
  assert summary["sequence"] == "hill_hold"
  assert [s["outcome"] for s in summary["stages"]] == ["completed safely"] * 3
  intervals = {(i["stage"], i["from"], i["to"]): i["seconds"] for i in summary["marker_intervals"]}
  assert intervals[("hill_uphill_drive", "pedal_released", "car_moved")] == 1.2
  flags = summary["decoded_unity_layout_unproven"]["flag_events"]
  assert flags[0]["flag"] == "hill_start_assist" and flags[0]["duration_s"] == 1.2
  assert "abs_sniff_hillhold_" in summary["session_path"]
  lines = [json.loads(line) for line in open(summary["session_path"])]
  assert lines[0]["listen_only"] is True and lines[0]["sequence"] == "hill_hold"
  assert lines[-1]["type"] == "summary"
  frames = [line for line in lines if line["type"] == "frame"]
  assert all(f["data"] for f in frames)  # raw truth always logged


def test_event_over_speed_ceiling_flags(tmp_path):
  test, _, state = make_event(tmp_path, "traction")
  test.accept_safety()
  assert test.start_stage()
  state["speed"] = 10.0
  test.record_frame(0, 0x155, b"\x00" * 8)
  assert test.speed_state() == "in band"
  state["speed"] = 16.0  # above 15 mph traction ceiling
  assert test.speed_state() == "too fast"
  test.record_frame(0, 0x155, b"\x00" * 8)
  assert test.results[0].over_speed_frames == 1
  assert test.results[0].max_speed_mph == 16.0
  assert test.abort()
  assert test.stage_index == 0


def test_bleed_frames_not_in_baseline_reported(tmp_path):
  test, clock, _ = make_event(tmp_path, "diagnostic_bleed")
  test.accept_safety()
  assert test.start_stage()  # baseline
  test.record_frame(0, 0x155, b"\x00" * 8)
  test.record_frame(0, 0x135, b"\x00" * 5)
  assert test.end_stage() and test.confirm_safe()
  assert test.start_stage()  # tool connected: new frame ID appears
  test.marker("toolbox_connected")
  test.record_frame(0, 0x155, b"\x00" * 8)
  test.record_frame(2, 0x7E8, b"\x03\x7f\x00")  # example diagnostic-looking frame
  assert test.end_stage() and test.confirm_safe()
  summary = test.summary()
  assert summary["frames_not_in_first_stage"]["bleed_tool_connected"] == ["0x7E8"]
  assert any("not seen in first stage" in line for line in test.summary_lines())
  assert "abs_sniff_bleed_" in summary["session_path"]


def test_abs_stop_flag_event_and_intervals(tmp_path):
  test, clock, state = make_event(tmp_path, "abs_stop")
  test.accept_safety()
  assert test.start_stage()
  state["speed"] = 10.0
  test.marker("brake_pressed_hard")
  clock.advance(0.4)
  test.record_frame(0, 0x135, bytes([0x04, 0, 0, 0, 0]))  # abs_brake_event
  test.marker("abs_felt")
  clock.advance(1.6)
  test.record_frame(0, 0x135, bytes([0x00, 0, 0, 0, 0]))
  state["speed"] = 0.0
  test.marker("stopped")
  assert test.end_stage() and test.confirm_safe()
  summary = test.summary()
  intervals = {(i["from"], i["to"]): i["seconds"] for i in summary["marker_intervals"]}
  assert intervals[("brake_pressed_hard", "stopped")] == 2.0
  assert intervals[("brake_pressed_hard", "abs_felt")] == 0.4
  flags = summary["decoded_unity_layout_unproven"]["flag_events"]
  assert flags[0]["flag"] == "abs_brake_event" and flags[0]["duration_s"] == 1.6
  assert test.stage_index == 1  # 15 mph unlocked only now
  assert not test.start_stage(2)  # 20 mph still locked


def test_event_close_while_recording_aborts(tmp_path):
  test, _, _ = make_event(tmp_path, "traction")
  test.accept_safety()
  assert test.start_stage()
  test.record_frame(0, 0x135, b"\x00" * 5)
  test.close()
  assert not test.recording and test.stage_index == 0
  assert test.results[0].outcome == "aborted"
  lines = [json.loads(line) for line in open(test.session_path)]
  assert lines[-1]["type"] == "summary"
