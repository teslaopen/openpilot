# 011: The setup screen says speed control "is off" even when it is on

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `confirmed` |
| Blocks | nothing; misleading text |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

Step 0 of the on-device setup guide always says the speed control "is off". A later line says it is ON when the stale param is set. The two can show together.

## Evidence (file:line in the code above)

- `openpilot/selfdrive/ui/layouts/ap1_setup_state.py:54-55` (fixed text) and `:139-143` (dynamic text).

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees (Audit 2 N6). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees (section 3). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Settled in code.

## Proposed fix

Not applied. Make step 0 use the live value.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
