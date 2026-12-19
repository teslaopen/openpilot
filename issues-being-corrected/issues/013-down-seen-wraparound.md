# 013: A single stalk down can arm the panda after 71.6 minutes without cruise

| Field | Value |
|---|---|
| Severity | S3 fix before others drive |
| Status | `fix-proposed` |
| Blocks | nothing today |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

`tesla_hw1_down_seen` is not cleared while the mode stays OFF. The microsecond clock wraps every 2^32 us (71.58 min). One down press at the wrap point can look like a double down to the panda but not to Python.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:52-67`: cleared only when it arms.
- `tesla_legacy.h:115-120`: also cleared when cruise turns off from a non-OFF mode, which does not happen while staying OFF.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. Very narrow, not a risk for a short test.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Confirmed new by execution, narrow. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Raised it (Risk 9). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Settled in code.

## Proposed fix

On https://github.com/therotherman/opendbc/pull/1 (5dca673, simplified in f470b8e), waiting for Muse's check. `down_seen` is cleared at the top of the rx hook once more than 1 s has passed. Test `test_hw1_lone_down_expires` checks the exact 1 s boundary and the 2^32 us wrap. It failed before the fix on CI.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
- 2026-12-17 Claude: fix-proposed, https://github.com/therotherman/opendbc/pull/1.
