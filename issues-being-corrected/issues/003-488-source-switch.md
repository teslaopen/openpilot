# 003: Every cruise pull swaps who sends the steering frame for 1.5 seconds

| Field | Value |
|---|---|
| Severity | S1 safety: can leave the car with no steering or wrong control |
| Status | `needs-capture` |
| Blocks | rolling capture, steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

On every cruise engagement, including a plain Tesla single pull, the panda blocks the camera's 0x488 for up to 1.5 s and openpilot sends inactive 0x488 frames with its own counter. Then it switches back. How the 2014 EPAS reacts to two counter jumps is unknown.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:115-124`: cruise rising puts HW1 mode in PENDING.
- `tesla_legacy.h:36-48`: PENDING ends after 1.5 s as COMMA or FACTORY.
- `tesla_legacy.h:310-318`: camera 0x488 is blocked unless mode is OFF or FACTORY.
- `opendbc/car/tesla/carcontroller.py:53-68`: counter `(frame//2)%16`, frame runs freely in OFF, so its phase is unrelated to the camera's.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. This was item 4 of my list. The code effect is certain; the car's reaction is a guess until captured.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Audit 1 finding 2; says "regular pulls stay factory" is false at frame level. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Risk 3. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Low-speed, daylight single pull with full rlogs: EPAS `eacStatus` and `eacErrorCode` across t=0 and t=1.5 s.

## Proposed fix

Not applied. Option: seed openpilot's counter from the last camera counter. Decide after the capture.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
