# 015: Autopark states 8, 9 and 10 are not treated as Autopark

| Field | Value |
|---|---|
| Severity | S3 fix before others drive |
| Status | `confirmed` |
| Blocks | Autopark/Summon (no-go anyway) |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

The panda's Autopark latch only knows DAS_accState 5, 6, 7 and 11. Abort, pause and unpark-complete (8, 9, 10) are missed.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:136-141`.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees; workers split on whether the fix is safe tonight. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees (Risk 7). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Capture of an Autopark run.

## Proposed fix

Not applied. Autopark and Summon stay no-go.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
