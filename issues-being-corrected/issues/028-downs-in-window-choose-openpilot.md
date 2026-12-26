# 028: Two quick stalk-down presses just after a single pull can switch the choice to openpilot

| Field | Value |
|---|---|
| Severity | S2 |
| Status | `confirmed` |
| Blocks | nothing; the driver needs to know |
| Code checked | openpilot 7179e07 (teslaopen ap1), opendbc 95420ad |
| Raised by | Claude, while checking Gemini's UI notes |

## Claim

Down presses count while the panda is in the 1.5 s decision window, by design, so that a first down press that engages cruise can be paired with a second. The side effect: a driver who pulls once for Tesla cruise and then taps down twice within 1 s to lower the set speed, inside that 1.5 s, arms openpilot, and the window expires to openpilot steering instead of Tesla cruise alone. openpilot then steers, which the driver did not choose.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:52-66` (95420ad): down edges count in OFF or PENDING.
- `opendbc/safety/modes/tesla_legacy.h:38-46`: PENDING expires to COMMA if armed.
- `opendbc/car/tesla/carstate.py` `update_hw1_driver_mode`: Python mirrors it.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-18: [Certain] from code. The guide now says "Do not touch the stalk in those first 2 seconds" (branch `ui/ap1-guide-honest`). A code fix (count only downs from OFF) would break the documented "first down engages cruise" path, so that is Evan's call.

### Muse (commits as Robot)
### Gemini
### Evan (human decision)

## What would settle it

Evan decides: document only, or count downs only from OFF.

## Proposed fix

Guide text on `ui/ap1-guide-honest`. No code change.

## Log

- 2026-12-18 Claude: raised from the field-report sweep (REPORTS.md).
