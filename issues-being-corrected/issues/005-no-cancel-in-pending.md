# 005: openpilot cannot cancel cruise during the 1.5 s window, and may spam cancels after a failed engagement

| Field | Value |
|---|---|
| Severity | S1 safety: can leave the car with no steering or wrong control |
| Status | `confirmed` |
| Blocks | steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

In PENDING and BLOCKED, both Python and the panda refuse DAS_control, so openpilot has no way to cancel cruise. If engagement is refused at the comma latch (for example no calibration), openpilot sends a cancel every loop with the same counter. Whether Tesla's DI accepts that cancel is unknown.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:206-209`: DAS_control is a violation in PENDING and BLOCKED.
- `opendbc/car/tesla/carcontroller.py:59-61,84-88`: no cancel in pending/blocked, and an unthrottled cancel otherwise.
- `openpilot/selfdrive/controls/controlsd.py:162`: cancel whenever cruise is on and openpilot is not enabled.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. The driver is the cancel.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Audit 1 finding 4, Audit 2 N2. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Risk 4. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Rolling capture: does DI drop cruise on openpilot's cancel? Until then, assume it may not.

## Proposed fix

Not applied. Throttle the cancel to the stock DAS_control rate after a capture shows what DI accepts.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
