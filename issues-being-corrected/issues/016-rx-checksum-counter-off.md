# 016: All HW1 rx checksum and counter checks are off

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `confirmed` |
| Blocks | nothing today; known limit |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

Every HW1 rx check ignores checksum, counter and quality flags, so corrupted or stuck frames are not caught by the panda.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:407-416`: `.ignore_checksum = true, .ignore_counter = true` on all eight.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. This was item 5 of my list.
- 2026-12-18: Field source for a fix: upstream's HW1 port ([opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130), commit b2ef4ef) checks checksum and counter on every HW1 rx message except BrakeMessage, with per-message offsets (DI_torque1/2 +0xFE, DI_state +0xED, ESP_B checksum over its speed group only), validated on one real route with no invalid rx. [Likely] the same formulas fit this car. Planned on `fix/ap1-rx-integrity`. Still 95420ad: unchanged.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees (Audit 1 finding 10). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees (section 2). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Capture to prove each checksum formula before turning checks on.

## Proposed fix

Not applied.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
- 2026-12-18 Claude: added the upstream #4130 evidence.
