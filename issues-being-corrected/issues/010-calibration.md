# 010: Calibration needs straight driving above 15 mph; a stale calibration may carry over

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `confirmed` |
| Blocks | steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

openpilot only calibrates above 15 mph. Slow loops never finish calibration, so engagement is refused, which leads into 004 and 005. Muse also reports that a mock boot can keep another car's calibration.

## Evidence (file:line in the code above)

- `openpilot/selfdrive/locationd/calibrationd.py:24`: `MIN_SPEED_FILTER = 15 * CV.MPH_TO_MS`.
- Stale-calibration path: Muse cites `calibrationd.py:277-281`. I have not checked this one myself.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree on the 15 mph floor. Stale calibration not checked by me yet.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Audit 2 N5. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees (section 3). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

On device: if it shows calibrated before any straight drive above 15 mph, treat it as suspect.

## Proposed fix

Not applied. Docs should state the 15 mph floor.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
