"""Registry, transport, parsing and gating tests for service commands.

Pure logic only: the sender is a recorder, no car, no messaging. The panda
gate itself is covered in opendbc safety tests (test_tesla_preap.py,
TestTeslaPreapDiagnosticTx) and was also run in a C harness on the host.
"""
import pathlib

import pytest

from openpilot.selfdrive.ui.lib.toolbox_commands import (
  BY_ID, COMMANDS, FLAGSHIP, IMPOSSIBLE, POSSIBLE, CommandSession, IsoTpDecoder,
  TransmitBlocked, isotp_encode, isotp_flow_control, parse_dtc_list,
  parse_uds_response, why_not_yet)


def session(cmd_id, speed=0.0, setting=True, sent=None):
  return CommandSession(BY_ID[cmd_id], speed_mph_fn=lambda: speed,
                        setting_on_fn=lambda: setting,
                        sender=(lambda a, f: sent.append((a, f))) if sent is not None else None)


# ----- registry / catalog -----
def test_flagship_is_u029_first():
  assert COMMANDS[0] is FLAGSHIP
  assert FLAGSHIP.id == "clear_bms_u029"
  assert FLAGSHIP.name == "Clear maximum-charge-reduced limit (BMS_u029)"
  assert FLAGSHIP.payload is None  # routine bytes unknown, never invented
  assert not FLAGSHIP.sendable
  assert "thermal" in FLAGSHIP.warning or "overheat" in FLAGSHIP.warning
  assert "re-latches" not in FLAGSHIP.warning  # plain words on the command itself
  assert "straight back" in FLAGSHIP.warning


def test_registry_groups_and_counts():
  assert len(POSSIBLE) == 23
  assert len(IMPOSSIBLE) == 8
  assert len({c.id for c in COMMANDS}) == len(COMMANDS)
  for cmd in IMPOSSIBLE:
    assert cmd.payload is None and not cmd.sendable
    assert why_not_yet(cmd) == "Not possible through the comma."


def test_sendable_set_is_reads_and_clears_only():
  assert {c.id for c in COMMANDS if c.sendable} == {
    "reachability_bms_session", "reachability_eps_session",
    "read_dtcs_bms", "clear_dtcs_bms", "read_dtcs_eps", "clear_dtcs_eps"}
  for cmd in COMMANDS:
    if cmd.sendable:
      assert cmd.address in (0x602, 0x730)
      assert cmd.payload is not None


def test_known_routine_bytes_are_the_public_report_ones():
  assert BY_ID["bms_routine_clear_contactor_stress"].payload == bytes([0x31, 0x01, 0x04, 0x06])
  assert BY_ID["bms_routine_reset_wot_counter"].payload == bytes([0x31, 0x01, 0x04, 0x07])
  assert BY_ID["bms_routine_open_positive_contactor"].payload == bytes([0x31, 0x01, 0x04, 0x02])
  for cmd_id in ("bms_routine_clear_contactor_stress", "ecu_reset", "security_access_bms"):
    assert not BY_ID[cmd_id].sendable  # routines/resets/security wait for byte proof


def test_every_possible_command_names_its_gates():
  for cmd in POSSIBLE:
    assert cmd.gates, cmd.id
    assert cmd.what and cmd.ecu and cmd.evidence


# ----- ISO-TP -----
def test_isotp_single_frame():
  frames = isotp_encode(bytes([0x10, 0x03]))
  assert frames == [bytes([0x02, 0x10, 0x03, 0, 0, 0, 0, 0])]
  assert IsoTpDecoder().feed(frames[0]) == bytes([0x10, 0x03])


def test_isotp_multi_frame_round_trip_seed_length():
  payload = bytes([0x27, 0x06]) + bytes(range(32))  # send-key with a long key
  frames = isotp_encode(payload)
  assert frames[0][0] >> 4 == 0x1
  assert ((frames[0][0] & 0x0F) << 8 | frames[0][1]) == len(payload)
  decoder = IsoTpDecoder()
  out = None
  for frame in frames:
    out = decoder.feed(frame) or out
  assert out == payload


def test_isotp_sequence_gap_and_bad_frames():
  frames = isotp_encode(bytes(range(30)))
  decoder = IsoTpDecoder()
  decoder.feed(frames[0])
  with pytest.raises(ValueError):
    decoder.feed(frames[2])  # skipped consecutive frame
  with pytest.raises(ValueError):
    IsoTpDecoder().feed(bytes([0x00] + [0] * 7))
  with pytest.raises(ValueError):
    isotp_encode(b"")
  assert isotp_flow_control()[0] == 0x30
  assert IsoTpDecoder().feed(isotp_flow_control()) is None


# ----- UDS parsing -----
def test_uds_positive_and_negative():
  ok = parse_uds_response(bytes([0x50, 0x03, 0x00, 0x32]))
  assert ok.ok and ok.service == 0x10
  neg = parse_uds_response(bytes([0x7F, 0x31, 0x33]))
  assert not neg.ok and neg.service == 0x31 and neg.negative_code == 0x33
  assert "security access denied" in neg.describe()
  assert parse_uds_response(bytes([0x7F, 0x14, 0x78])).pending
  with pytest.raises(ValueError):
    parse_uds_response(b"")


def test_dtc_list_parse():
  data = bytes([0xFF, 0x00, 0xC6, 0x01, 0x87, 0x12, 0x34, 0x56, 0x08])
  assert parse_dtc_list(data) == [("00C601", 0x87), ("123456", 0x08)]
  assert parse_dtc_list(b"") == []


# ----- state machine gates -----
def test_transmit_happy_path_parked_confirmed():
  sent = []
  s = session("reachability_bms_session", sent=sent)
  assert not s.transmit_allowed
  assert s.confirm()
  assert s.transmit_allowed
  frames = s.transmit()
  assert sent == [(0x602, frames[0])]
  assert frames[0][:3] == bytes([0x02, 0x10, 0x03])


def test_setting_off_blocks_everything():
  sent = []
  s = session("clear_dtcs_bms", setting=False, sent=sent)
  assert not s.confirm()
  with pytest.raises(TransmitBlocked):
    s.transmit()
  assert sent == []


def test_moving_blocks():
  sent = []
  s = session("read_dtcs_bms", speed=3.0, sent=sent)
  assert not s.confirm()
  with pytest.raises(TransmitBlocked):
    s.transmit()
  assert sent == []


def test_clear_needs_two_confirmations():
  sent = []
  s = session("clear_dtcs_eps", sent=sent)
  assert s.confirm()
  with pytest.raises(TransmitBlocked):
    s.transmit()
  assert s.confirm()
  s.transmit()
  assert sent and sent[0][0] == 0x730


def test_u029_and_routines_cannot_send():
  for cmd_id in ("clear_bms_u029", "bms_routine_open_positive_contactor",
                 "esp_bleed_fl_rr", "ecu_reset", "firmware_flash"):
    sent = []
    s = session(cmd_id, sent=sent)
    s.confirm()
    s.confirm()
    with pytest.raises(TransmitBlocked):
      s.transmit()
    assert sent == [], cmd_id


def test_no_sender_no_transmit():
  s = session("read_dtcs_bms", sent=None)
  s.confirm()
  with pytest.raises(TransmitBlocked):
    s.transmit()


# ----- all-off equivalence / source checks -----
def test_engine_has_no_unconditional_transmit_path():
  src = pathlib.Path(__file__).parents[1].joinpath("lib", "toolbox_commands.py").read_text()
  # sendcan is only reached through DiagnosticChannel.send, called only by
  # CommandSession.transmit after its gates; no socket anywhere.
  assert "import socket" not in src
  assert src.count('PubMaster(["sendcan"])') == 1
  assert "NAPDiagnosticCommands" in src or "setting" in src


def test_setting_default_off_and_warned_lists():
  root = pathlib.Path(__file__).parents[3]
  params_keys = (root / "common" / "params_keys.h").read_text()
  assert '{"NAPDiagnosticCommands", {PERSISTENT, BOOL}}' in params_keys  # no default 1
  kept = (root / "common" / "kept_settings.py").read_text()
  assert "K.DIAGNOSTIC_COMMANDS" in kept.split("ASK_AGAIN")[1].split("}")[0]
  backup = (root / "selfdrive" / "ui" / "lib" / "settings_backup.py").read_text()
  assert backup.count('"NAPDiagnosticCommands"') >= 2  # NEVER_BACKUP + WARNED_KEYS
