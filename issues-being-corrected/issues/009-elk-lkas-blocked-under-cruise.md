# 009: Tesla's emergency lane keep is blocked while cruise is on

| Field | Value |
|---|---|
| Severity | S2 know before driving |
| Status | `confirmed` |
| Blocks | nothing today; the driver needs to know |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

While cruise is on and the mode is PENDING, COMMA or BLOCKED, the panda blocks the camera's 0x488, including type 3 emergency lane keep. Only a type 2 lane-keep frame that started before controls were allowed is forwarded.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:146-152`: only type 2, latched while controls are not allowed.
- `tesla_legacy.h:310-318`: block in PENDING, COMMA and BLOCKED.
- Type values: `opendbc/dbc/tesla_can.dbc:928`.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree.
- 2026-12-17 (later): Proposed in [the dead-controls design](../designs/dead-controls.md), P3: latch the camera passthrough on type 2 or 3 whenever openpilot can't steer (not COMMA with live controls). Not implemented. Whether the AP1 camera ever sends type 3 needs a capture.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Audit 1 finding 8; refinement that a pre-latched type 2 is forwarded. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees (Risk 7), but misses the pre-latched case. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Code is settled.

## Proposed fix

Not applied. Forwarding type 3 in PENDING needs design; Muse rejects Gemini's version.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
