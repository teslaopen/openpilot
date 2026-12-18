# 006: Python and the panda can disagree on the driver's choice, with no alert

| Field | Value |
|---|---|
| Severity | S1 safety: can leave the car with no steering or wrong control |
| Status | `confirmed` |
| Blocks | steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

Python counts 100 Hz loop frames; the panda uses microsecond timestamps. Near the 1.5 s boundary, or after either side restarts while cruise is on, Python can believe factory while the panda is blocked, or comma while the panda is factory. Either way nothing steers and the alert may not show. There is no readback of the panda's mode.

## Evidence (file:line in the code above)

- `opendbc/car/tesla/carstate.py:60-102` and `opendbc/car/tesla/values.py:215-217`: 150/100/1000 frame windows.
- `opendbc/safety/modes/tesla_legacy.h:29-31`: 1.5 s / 1.0 s / 10 s in microseconds.
- `carstate.py:42`: a fresh Python process starts in off, so a restart mid-cruise goes to factory.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. This was item 3 of my list.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Audit 1 finding 7, Audit 2 N1 and N4. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Risk 6 and section 2. One timing claim is disputed; see 014. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Code is settled. Rolling capture of type-1 latency would show how close real pulls come to the edge. Driver rule: any reboot, blank screen or no-steer with cruise on means brake or cancel.

## Proposed fix

Not applied. Option: publish the panda's HW1 mode in pandaStates and alert on mismatch.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
