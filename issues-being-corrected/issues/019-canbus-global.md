# 019: Bus numbers live in a process-wide object

| Field | Value |
|---|---|
| Severity | S4 cleanup |
| Status | `confirmed` |
| Blocks | nothing today |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

`CANBUS` is shared across the process. A tool that builds parsers before `CarState` could read the wrong buses. The normal onroad path resets it first.

## Evidence (file:line in the code above)

- `opendbc/car/tesla/carstate.py:14-24`: reset in `CarState.__init__`.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree it exists; low risk on the driving path.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Confirmed for tools, refuted for the onroad path. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Raised it (Risk 8). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Settled.

## Proposed fix

Not applied. Refactor only if it covers every read.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
