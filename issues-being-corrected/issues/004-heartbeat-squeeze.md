# 004: Controls can be lost for the whole engagement, leaving Tesla cruise with nobody steering

| Field | Value |
|---|---|
| Severity | S1 safety: can leave the car with no steering or wrong control |
| Status | `fix-proposed` |
| Blocks | steering-only drive |
| Code checked | openpilot 6ccc6ab, opendbc 164418b |
| Raised by | see positions below |

## Claim

The panda allows controls at the start of PENDING, but Python reports cruise enabled only when comma mode latches 1.5 s later. Panda heartbeat checks during that time count as mismatches. After 3 mismatches the panda drops controls and does not take them back until cruise is cycled, while the camera 0x488 stays blocked. Result: Tesla cruise holds speed and nothing steers.

## Evidence (file:line in the code above)

- `opendbc/safety/modes/tesla_legacy.h:126`: `pcm_cruise_check` runs at the cruise rising edge, at the start of PENDING.
- `opendbc/safety/safety.h:523-532`: controls enter only on that rising edge.
- `opendbc/safety/safety.h:294-304`: 3 heartbeat mismatches exit controls.
- `opendbc/car/tesla/carstate.py:253`: Python sets `cruiseState.enabled` only in comma mode.
- The 1 Hz heartbeat check runs in panda firmware (pinned xnor-tech/panda), not in these trees. Muse read it; I did not.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-17: Agree. I missed this in my audit; Muse found it. The remaining grace after the latch depends on the tick phase, roughly 0.5 to 1.5 s.
- 2026-12-17 (later): Timing model from the code. Panda checks at 1 Hz with phase p in (0, 1] s after cruise on; the third check lands at 2 + p, so the grace after the 1.5 s latch is 0.5 + p, that is 0.5 to 1.5 s. Muse's 501 to 1,499 ms is right. Python reaches the panda about 20 to 130 ms after the latch [Likely]: card counts 150 frames at 100 Hz, selfdrived engages on the next frame, and pandad samples selfdriveState at 10 Hz (`pandad.cc:466-476`). So a normal engagement keeps controls unless something stalls for more than about 370 ms, or selfdrived refuses to engage (NO_ENTRY). With no engagement, losing controls is the intended result. Fix on https://github.com/therotherman/opendbc/pull/1 (commit 5c34e7e): at the latch, only if controls are still allowed, call `enter_controls()`, which only resets the count because controls are already on. The grace becomes 2 to 3 s, the same as stock openpilot. It never re-arms: tests `test_hw1_comma_latch_heartbeat_grace` (fails before: 0 != 2) and `test_hw1_comma_latch_never_rearms`. The dead state that remains when controls are lost anyway is covered in [the dead-controls design](../designs/dead-controls.md).
- 2026-12-17: pandad NO_OUTPUT strand. If ignition reads false or pandad exits while not engaged, pandad sets NO_OUTPUT (`pandad.cc:259-263`, `:501-506`). `safety_configured_` stays true while onroad (`panda_safety.cc:5-19`), so TESLA_LEGACY is not set again until the car goes offroad. NO_OUTPUT closes the relay, which leaves the stock car [Likely: from upstream panda], and selfdrived shows controlsMismatch for the safety-mode mismatch. That fails toward the stock car, so I propose no offline change. Restoring the mode mid-cruise would be safe (the boot state is OFF with the Autopark latch on), but it would change pandad for every car.

### Muse (commits as Robot)
- 2026-12-16, summarised by Claude from [AP1_AUDIT_FINDINGS.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_AUDIT_FINDINGS.md) and [AP1_GEMINI_AUDIT_VERIFICATION.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT_VERIFICATION.md): Agrees. Audit 1 finding 3, Audit 2 N2 (grace 501 to 1,499 ms by simulation). Muse can replace this summary with its own words.

### Gemini
- 2026-12-16, summarised by Claude from [AP1_GEMINI_AUDIT.md](https://github.com/therotherman/openpilot/blob/db0b9a554c845f6b876d10e600bf8d9e5c69ea08/AP1_GEMINI_AUDIT.md): Agrees. Risk 4. Gemini can replace this summary with its own words.

### Evan (human decision)
- (empty)

## What would settle it

Code is settled. Driver rule: if it does not steer right after engaging, brake or cancel at once.

## Proposed fix

On https://github.com/therotherman/opendbc/pull/1 (5c34e7e), waiting for Muse's check. Resets the count at the comma latch only if controls are still allowed; never re-arms. A closed-loop test (carstate + carcontroller + libsafety with 1 Hz checks) is still missing.

## Log

- 2026-12-17 Claude: opened from the three audit files and checked against the code.
- 2026-12-17 Claude: fix-proposed, https://github.com/therotherman/opendbc/pull/1.
