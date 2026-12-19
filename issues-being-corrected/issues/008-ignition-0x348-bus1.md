# 008: Ignition comes from 0x348 on bus 0 or 1 with no checksum; the radar-collision claim is unproven

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `disputed` |
| Blocks | parked logging |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

Ignition (which keeps the device onroad and the relay closed) comes only from GTW_status 0x348, on bus 0 or bus 1, with a counter check and no checksum. Gemini says the Bosch radar on HW1 bus 1 may send a message at 0x348 and flip ignition off mid-drive.

## Evidence (file:line in the code above)

- `opendbc/safety/ignition.h:108-121`: accepts 0x348 on bus 0 and bus 1, counter must step by one, no checksum.
- Bosch radar IDs come from `opendbc/dbc/generator/tesla/tesla_radar_bosch.py:134-140`: point messages at 0x310 + 3k and the next ID. Near 0x348 that gives 0x346, 0x347, 0x349, 0x34A. 0x348 is not a defined radar message.
- A stray bus-1 frame would also need the right counter, and bus 0 overwrites ignition on its next frame.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Mechanism confirmed. The collision is unproven, not code-proven: the radar's defined IDs skip 0x348. I agree with Muse that this is a parked capture check, not a critical defect.
- 2026-12-18: Upstream's HW1 port checks GTW_status's checksum (address bytes 0x48 + 0x03 plus bytes 0-6, compared with byte 7) as well as the counter, and only on bus 0, "because 0x348 overlaps with PSA" ([opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130), `ignition.h`). That answers the collision question with a check instead of an argument. The DBC agrees on the layout (`tesla_can.dbc:410-411`: checksum 63\|8, counter 51\|4). Planned on `fix/ap1-rx-integrity`.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Hypothetical. Capture gate, not critical (Gemini verification, R1b). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Critical/high, code-proven (Risk 1). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Parked census on bus 1: does any 0x348 appear? Also bus 0 0x348 length, counter and bit 0 through park, wake, drive and off.

## Proposed fix

Not applied. Restricting bus 1 could break other harnesses; decide after the capture.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
- 2026-12-18 Claude: added the upstream #4130 evidence.
