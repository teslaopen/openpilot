# 020: The panda decides "moving" from the cruise state, not wheel speed

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `confirmed` |
| Blocks | nothing today |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

`vehicle_moving` is true whenever the cruise state is not STANDSTILL, including parked with cruise off. Brake and steering override rules that depend on it behave differently from what the name says.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:114`.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. This was item 12 of my list.
- 2026-12-18: Upstream's HW1 port takes "moving" from DI_torque2 raw speed != 500 (0 MPH) ([opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130)). See issue 026 for the speed source itself.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees (Audit 2 N7). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees (section 2). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Settled in code.

## Proposed fix

Not applied.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
- 2026-12-18 Claude: added the upstream #4130 evidence.
