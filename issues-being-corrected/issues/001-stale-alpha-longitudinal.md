# 001: A leftover setting can turn on openpilot speed control without asking

| Field | Value |
|---|---|
| Severity | S1 safety: can leave the car with no steering or wrong control |
| Status | `confirmed` |
| Blocks | steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

If `AlphaLongitudinalEnabled` is already true on the comma device (for example from another car), this non-release build turns on HW1 longitudinal and the panda LONG_CONTROL flag. openpilot then replaces Tesla's DAS_control while in comma mode.

## Evidence (file:line in the code above)

- `opendbc/car/tesla/interface.py:97-99`: `if alpha_long and not is_release:` sets `openpilotLongitudinalControl` and `LONG_CONTROL`.
- Panda firmware is built with `-DALLOW_DEBUG` (CI build log on PR #1), so the panda's longitudinal gate is open.
- The Developer toggle is hidden until a car is recognized, so a look at the toggle before that proves nothing.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. This was item 1 of my pre-drive list.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Audit 1 finding 1, confirmed again in Audit 2. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Risk 2. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

On the device, after the car is recognized and before any engagement: `AlphaLongitudinalEnabled` is false and live `CarParams.openpilotLongitudinalControl` is false.

## Proposed fix

Not applied. Option: require a separate HW1-only consent, or clear the param when the fingerprint changes. Needs tests.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
