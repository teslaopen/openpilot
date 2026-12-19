# 024: The panda reads the brake as released when BrakeMessage says its status is unknown or faulted

| Field | Value |
|---|---|
| Severity | S3 |
| Status | `open` |
| Blocks | nothing today |
| Code checked | openpilot 7179e07 (teslaopen ap1), opendbc 95420ad |
| Raised by | Claude, from upstream opendbc PR #4130 |

## Claim

BrakeMessage (0x20a) `driverBrakeStatus` has two named values in the DBC, 1 NOT_APPLIED and 2 APPLIED. The panda treats every value except 2 as "not pressed", and its rx check ignores the quality of the value. A brake module that reports 0 or 3 (not initialised, or no valid value) while the driver brakes would not exit controls from the brake. Tesla's own drive inverter still cancels cruise on a real brake press, which also exits controls, so this is defence in depth, not the only brake path.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:96-99` (opendbc 95420ad): `brake_pressed = ((data[0] >> 2) & 3) == 2`.
- `opendbc/safety/modes/tesla_legacy.h:412`: BrakeMessage rx check has `.ignore_quality_flag = true`.
- `opendbc/car/tesla/carstate.py:211`: Python does the same (`driverBrakeStatus == 2`).
- `opendbc/dbc/tesla_can.dbc:825`: `VAL_ 522 driverBrakeStatus 2 "APPLIED" 1 "NOT_APPLIED"`; 0 and 3 are unnamed.
- Field source: upstream HW1 port, [opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130), commit b2ef4ef, `tesla_get_quality_flag_valid`: for 0x20a only 1 or 2 is valid. The author validated the port on one real 2014-16 Model S route.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-18: [Certain] the fork ignores the value's quality. [Likely] a 0 or 3 never appears in normal driving, since upstream ran a real route with the check on and saw no invalid rx. Fix: give tesla_legacy a `get_quality_flag_valid` hook that accepts only 1 or 2 for 0x20a on HW1, and drop `.ignore_quality_flag` on that rx check. Needs a test that a 0 or 3 makes rx invalid and blocks engagement.

### Muse (commits as Robot)
### Gemini
### Evan (human decision)

## What would settle it

A safety test, plus a parked capture showing driverBrakeStatus is only ever 1 or 2 on this car.

## Proposed fix

Not applied yet. Planned on branch `fix/ap1-rx-integrity` (see START-HERE.md).

## Log

- 2026-12-18 Claude: raised from the field-report sweep (REPORTS.md).
