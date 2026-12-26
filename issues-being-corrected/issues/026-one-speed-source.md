# 026: The panda takes vehicle speed from one message with no cross-check, and with its checksum and counter off

| Field | Value |
|---|---|
| Severity | S2 |
| Status | `open` |
| Blocks | nothing today; road drives above walking speed |
| Code checked | openpilot 7179e07 (teslaopen ap1), opendbc 95420ad |
| Raised by | Claude, from upstream opendbc PR #4130 |

## Claim

The panda's angle and rate limits scale with vehicle speed. On HW1 that speed comes only from ESP_B (0x155), with checksum and counter ignored (issue 016). A frozen or corrupted ESP_B speed would give the panda the wrong limits, and nothing compares it with a second source. Upstream's HW1 port takes speed from the drive inverter (DI_torque2, 0x118) and exits controls when ESP_B disagrees by more than 2 m/s.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:84-88` (95420ad): speed from 0x155 only.
- `opendbc/safety/modes/tesla_legacy.h:408-416`: every HW1 rx check ignores checksum and counter.
- `opendbc/safety/safety.h` `speed_mismatch_check()` exists and is unused by tesla_legacy.
- Field source: [opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130) commit b2ef4ef, `tesla_hw1_rx_hook`: DI_torque2 speed, `speed_mismatch_check(esp_speed)`, `vehicle_moving = raw_speed != 500`.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-18: [Certain] single source today. Same upstream change also answers issue 020 (moving from wheel speed, not cruise state). [Likely] DI_torque2 decoding is right for this car: same DBC, and upstream ran it on a real HW1 route.

### Muse (commits as Robot)
### Gemini
### Evan (human decision)

## What would settle it

Safety tests, then a capture comparing DI_torque2 and ESP_B speeds on this car.

## Proposed fix

Not applied yet. Candidate for `fix/ap1-rx-integrity`.

## Log

- 2026-12-18 Claude: raised from the field-report sweep (REPORTS.md).
