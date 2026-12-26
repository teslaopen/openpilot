# 018: The safety tests cover less of the real default setup than they seem to

| Field | Value |
|---|---|
| Severity | S3 fix before others drive |
| Status | `confirmed` |
| Blocks | nothing today |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

The HW1 safety tests clear the boot-time Autopark latch, run with LONG_CONTROL on, and force comma mode. No test joins Python and the panda with heartbeat ticks.

## Evidence (file:line in the code above)

- `opendbc/safety/tests/libsafety/safety.c:238-239`: `init_tests` sets `tesla_autopark` false, with a comment saying it is on purpose.
- Muse ran `test_tesla_hw1` (61 OK, 4 skipped) and `test_tesla` (26 OK). I could not run them (missing `capnp`), but I compiled `safety.c` with `-Werror` in debug and release.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. My item 2 (tests not run) is now partly answered by Muse's run, which I have not repeated.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees (Audit 1 finding 11). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees; raised the `init_tests` point (section 4). Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Add a boot test without `init_tests`, a default-config class and one closed-loop test.

## Proposed fix

Not applied.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
