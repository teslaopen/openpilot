# 014: A refused steering frame still updates the panda's last-angle memory

| Field | Value |
|---|---|
| Severity | S3 fix before others drive |
| Status | `fix-proposed` |
| Blocks | nothing today |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

In the TX hook the angle-limit check runs before the PENDING/BLOCKED check, and the limit check stores the requested angle. A frame that is then refused still moves the reference for the next frame's rate limit. Gemini says ordinary Python loop jitter can trigger this.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:218-220`: `steer_angle_cmd_checks_vm` runs first.
- `tesla_legacy.h:232-234`: the PENDING/BLOCKED active-frame check runs after.
- `opendbc/safety/lateral.h:218`: stores `desired_angle_last`.
- `opendbc/car/tesla/carcontroller.py:59-60`: Python sends inactive frames in pending, so an active frame in PENDING needs Python to already be in comma (issue 006).

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Mechanism confirmed. Gemini's jitter trigger is not shown; it needs the 006 mismatch first. Worth fixing anyway.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Mechanism confirmed (Audit 2 N9); Gemini's trigger refuted as stated. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Claims Python jitter triggers it (Risk 6c). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

A libsafety test that sends an active frame in PENDING and checks `desired_angle_last` is unchanged.

## Proposed fix

On https://github.com/therotherman/opendbc/pull/1 (5dca673), waiting for Muse's check. Known violations (bad type, stock LKAS, PENDING or BLOCKED with an active frame) are checked first. A refused frame then only resets the baseline to the measured angle, as any violation does. Test `test_hw1_refused_angle_frame_keeps_baseline` failed before the fix on CI (0 != 9).

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
- 2026-12-17 Claude: fix-proposed, https://github.com/therotherman/opendbc/pull/1. The status was disputed only on Gemini's trigger; the mechanism is agreed.
