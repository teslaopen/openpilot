# 029: openpilot's 'limited by safety' flag compares against output from 2-3 frames earlier

| Field | Value |
|---|---|
| Severity | S4 |
| Status | `open` |
| Blocks | nothing today |
| Code checked | openpilot 7179e07 (teslaopen ap1), opendbc 95420ad |
| Raised by | Claude, from upstream openpilot issue #39493 |

## Claim

controlsd sets `steer_limited_by_safety` by comparing this frame's request with carOutput from an earlier request, so the flag turns on whenever the request changes fast. For angle cars like Tesla it feeds the steering-saturated check, so alerts can be early or missed. Upstream, open, not fixed.

## Evidence (file:line in the code above)

- `openpilot/selfdrive/controls/controlsd.py:182` (7179e07): the same compare.
- Field source: [openpilot issue #39493](https://github.com/commaai/openpilot/issues/39493) (2026-11-28, measured on 1010 torque segments; angle branch not measured).

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-18: [Likely] applies, same line. Not AP1-specific; wait for upstream.

### Muse (commits as Robot)
### Gemini
### Evan (human decision)

## What would settle it

Upstream fix.

## Proposed fix

Not applied.

## Log

- 2026-12-18 Claude: raised from the field-report sweep (REPORTS.md).
