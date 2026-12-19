# 023: CI fails on this branch for reasons that are not driving risks

| Field | Value |
|---|---|
| Severity | S4 cleanup |
| Status | `confirmed` |
| Blocks | nothing today |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

Static analysis, process replay and one unit test collection fail on `ap1-autospeed-1.0`.

## Evidence (file:line in the code above)

- Static analysis: ruff ISC002, type-checker errors, codespell (see PR #1 comments).
- Process replay: "Cars missing routes: {'mg'}" because MG moved into the release list.
- `openpilot/system/camerad/test/test_camerad.py:13` imports `panda_ready`, which the pandad rewrite removed. Test-only.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Raised on PR #1.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Not addressed. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Not addressed. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Settled.

## Proposed fix

Not applied.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
