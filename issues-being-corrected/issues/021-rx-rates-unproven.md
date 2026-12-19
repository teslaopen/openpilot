# 021: The panda's expected message rates have not been seen on this car

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `needs-capture` |
| Blocks | rolling capture |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

Each HW1 rx check has an expected rate; 0x045 (stalk) is marked unproven in the code. If a message is slower than that, the panda flags it invalid and drops controls.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:407-416`.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. This was item 7 of my list.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees (Audit 1 finding 9). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Parked census of rates.

## Proposed fix

Adjust rates only from a capture.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
