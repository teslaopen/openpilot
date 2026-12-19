# 002: "A light hold on the wheel pauses steering" is false

| Field | Value |
|---|---|
| Severity | S1 safety: can leave the car with no steering or wrong control |
| Status | `confirmed` |
| Blocks | steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

The docs and the on-device guide tell the driver that holding the wheel lightly pauses openpilot steering. The code keeps steering active until the EPS reports hands-on level 3, so a light hold can fight the driver.

## Evidence (file:line in the code above)

- `openpilot/selfdrive/controls/controlsd.py:100-101`: `latActive` does not look at `steeringPressed`.
- `opendbc/car/tesla/carcontroller.py:49`: steering stops only when `hands_on_level >= 3`.
- False text: `AP1.md:226`, `AP1.md:394`, `openpilot/selfdrive/ui/layouts/ap1_setup_state.py:107`.
- `openpilot/selfdrive/ui/tests/test_ap1_setup_state.py:43` asserts the false wording, so the test locks the error in.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. I missed this in my first audit; Muse found it.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Audit 1 finding 5. Rejects Gemini's replacement wording "only brake or stalk cancel turns it off". Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Risk 5. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Already settled in code. Driver rule today: to stop it, brake or cancel cruise. Do not test a light hold.

## Proposed fix

Not applied. Correct `AP1.md`, the setup screen and the test. Suggested wording: "A light hold does not stop openpilot steering. A firm takeover stops it for this engagement. To turn it off, brake or cancel cruise." I agree with Muse that a firm takeover also stops steering, so Gemini's "only brake or cancel" is too narrow.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
