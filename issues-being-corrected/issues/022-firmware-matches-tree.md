# 022: The panda firmware is built from this opendbc, with ALLOW_DEBUG

| Field | Value |
|---|---|
| Severity | info |
| Status | `confirmed` |
| Blocks | nothing |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

The firmware the device flashes includes `tesla_legacy.h` from this tree and is a debug build.

## Evidence (file:line in the code above)

- CI build log on PR #1: `-Iopendbc_repo -DALLOW_DEBUG`.
- Muse read the pinned panda `a797998` source (`board/main.c:13`, `SConscript:20,98`).

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Confirmed. This was item 6 of my list. Still to prove on the device: the flash succeeds and safety mode 39 is accepted.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

On device: safety mode 39 shown, no relay or rx faults.

## Proposed fix

None.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
