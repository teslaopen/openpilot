# 012: A double stalk-down arms comma mode for 10 seconds and nothing disarms it

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `confirmed` |
| Blocks | steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

Two stalk downs within 1 s arm comma mode for 10 s. Brake or other stalk moves do not disarm it. Downs during the PENDING window also count, so two speed-down taps right after a normal pull can switch to comma.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:52-67`: downs count in OFF and PENDING.
- `tesla_legacy.h:36-40`: arm ends only by time.
- `opendbc/car/tesla/values.py:215-217`: Python windows.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees (Audit 1 finding 6, Audit 2 N7). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees (Risk 5). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Settled in code. Driver rule: no speed taps within about 2 s of engaging; after a double down, assume comma is armed for 10 s.

## Proposed fix

Not applied. Disarm on brake or cancel needs a capture of the stalk first.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
