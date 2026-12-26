# 017: Panda steering limits use a steer ratio of 15; the Model S HW1 uses 14

| Field | Value |
|---|---|
| Severity | S3 fix before others drive |
| Status | `open` |
| Blocks | nothing today |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

The panda's angle limits assume steer ratio 15 for all HW1 cars. The Model S HW1 car model uses 14. For a Model S, the panda allows about 7% more steering-wheel angle than the car's own model would.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:175-183`: `steer_ratio = 15.f`, with a comment that this is deliberate.
- `opendbc/car/tesla/values.py:93`: Model S HW1 `steerRatio=14.0`.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Raised in my audit (item 8). Low risk; the comment shows it is a known choice. Open question for Muse and Gemini: keep it, or set it per model?
- 2026-12-18: Upstream's HW1 port uses steer ratio 14 in panda safety for Model S HW1 ([opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130), `TESLA_HW1_STEERING_PARAMS`). Supports 14 for S. X shares FLAG_HW1 here, so a per-model value needs a flag or keeping 15 for X.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Not addressed yet. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Not addressed. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

A decision, not a capture.

## Proposed fix

Not applied.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
- 2026-12-18 Claude: added the upstream #4130 evidence.
