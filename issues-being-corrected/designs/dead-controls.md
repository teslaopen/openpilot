# Design: no dead steering, no silent camera block (HW1)

Status: proposal by Claude, 2026-12-17. Not implemented. Needs Muse's check and Evan's decision.
Code read: opendbc `claude/ap1-safety-fixes` at ba2feb7 (base 164418b), openpilot f639e4b.
Answers Muse's Block 5. Related issues: [004](../issues/004-heartbeat-squeeze.md), [005](../issues/005-no-cancel-in-pending.md), [006](../issues/006-python-panda-mode-mismatch.md), [009](../issues/009-elk-lkas-blocked-under-cruise.md).

## The problem in one line

The panda can sit in COMMA with `controls_allowed = false` while cruise is on. Then openpilot cannot steer, the camera's 0x488 is blocked, and nothing ends it until cruise is cycled.

## How the panda gets there today

| Way in | Cruise stays on? | Python finds out |
|---|---|---|
| PENDING expiry with controls already lost (hands-on override during the 1.5 s window, rx lag) | yes | only via selfdrived's controlsMismatch, after up to 2 s |
| COMMA, then 3 heartbeat mismatches (openpilot not engaged) | yes | selfdrived is not engaged; it sends cancel (COMMA accepts it) |
| COMMA, then rx lag over 1 s | yes | usually canError or commIssue first |
| COMMA, then hands-on override | yes | steerDisengage, then cancel |
| Brake | no, Tesla cancels cruise | n/a, panda goes to OFF |

Muse is right that latching FACTORY when controls are dead is wrong: a later type 1 frame would be forwarded and steer, and nothing about this engagement chose Tesla steering. The panda can't filter by type when forwarding, because the forward hook gets only bus and address. The first frame of a new type is forwarded before the rx hook sees it [Likely: rx/fwd order in the pinned panda firmware is unproven here].

## Proposed state

No new mode. BLOCKED becomes "openpilot cannot steer this engagement", with an alert and a way out.

### Panda (opendbc, its own commit)

- **P1. Latch.** At PENDING expiry: armed and controls allowed → COMMA (plus Block 4's heartbeat count reset, already on the branch). Armed and controls not allowed → **BLOCKED**. Not armed → FACTORY (unchanged).
- **P2. Invariant: COMMA implies controls allowed.** At the top of every rx hook: `if (mode == COMMA && !controls_allowed) mode = BLOCKED`. This catches exits from the 1 Hz tick (heartbeat, rx lag) on the next received frame, a few ms later. Nothing can steer in that gap: the TX hook already refuses an active frame whenever controls are off.
- **P3. Stock lane keep passes whenever openpilot can't steer.** Latch the camera passthrough on type 2 **or type 3** (emergency lane keep), on a rising edge while `!(mode == COMMA && controls_allowed)`. Today it is type 2 only, and only while controls are off, so in PENDING and dead COMMA the camera's ELK is blocked (issue 009). While openpilot really steers, it stays as now: the camera's request is ignored, as upstream does for type 2.
- **P4. BLOCKED accepts the silent cancel.** It accepts only that: acc 13, inactive accel, never under stock AEB. PENDING still refuses everything.

### Python (opendbc car port, separate commit from the panda)

- **Y1. Mirror what Python can see.** In `update_hw1_driver_mode`, a rising `steeringDisengage` in pending or comma → "blocked". Python can't see heartbeat or rx-lag exits. Those are covered by selfdrived (not engaged, or controlsMismatch within 2 s) and by the cancel in Y3.
- **Y2. Alert.** "blocked" already raises `invalidLkasSetting`, which shows "Tesla and openpilot both requested / Cancel cruise, then choose again". Change the text to fit both causes: "openpilot is not steering" / "Cancel cruise to reset".
- **Y3. Escape.** In "blocked", send the silent cancel (P4 lets it through). That is what this port already does in comma whenever selfdrived is not engaged, which is standard openpilot behaviour on pcmCruise cars. Side effect: TACC drops and the car regens. The alert says why. If Evan would rather the driver cancel, drop Y3 and keep P4 for later.
- **Y4. Restart.** No change needed. A panda or pandad reset runs `set_safety_hooks`: mode OFF, Autopark latch on, everything forwarded, no TX (the branch's boot test proves this). A card restart sees cruise already on and goes pending → factory (it can't be armed after a restart), so it sends nothing. If only pandad restarts while Python is in comma, the panda is OFF, which is the stock car. selfdrived then raises controlsMismatch and its cancels are refused, which is harmless.

## Why this can't steer dead or block the camera silently

The claims below would hold after P1 to P4 and Y1 to Y3. Each one names the code that makes it true.

1. **openpilot steers only with live controls.** An active 0x488 passes only in COMMA with controls allowed and no stock passthrough. That is the TX hook early-return plus `steer_angle_cmd_checks_vm` (refuses when controls are off), tested by `test_hw1_refused_angle_frame_keeps_baseline` and the generic angle tests. P1 and P2 never set `controls_allowed`. They only move the mode toward BLOCKED, so they can't create a steering path. The only `enter_controls` added (Block 4) is guarded by `controls_allowed` already being true.
2. **Tesla steers only when the driver chose it.** The camera's 0x488 is forwarded in OFF (the stock car), FACTORY (type 1 inside the window, or no arm), and under the passthrough latch (P3: types 2 and 3). The latch is only for lane keep or ELK, which Tesla's own system requests, and only while openpilot can't steer. A type 1 after the window never forwards: COMMA becomes BLOCKED, and BLOCKED blocks 0x488.
3. **No unbounded silent block.** The camera's 0x488 is blocked only in:
   - PENDING, which lasts at most 1.5 s by timer;
   - COMMA with live controls, where openpilot is steering and the heartbeat watches it. If openpilot dies, controls drop within 3 checks and P2 moves to BLOCKED;
   - BLOCKED, where the alert is up (Y1 and Y2, or controlsMismatch where Python can't see the cause), types 2 and 3 still pass (P3), and the way out is the driver's brake or stalk, which always works, or the software cancel (P4 and Y3).
4. **The way out ends in the stock car.** Cruise off sends every mode to OFF, which forwards everything and refuses all TX.

## Still unproven (needs a capture or the car)

- Whether the AP1 camera ever sends type 3.
- Whether the DI accepts an injected cancel. If it doesn't, the driver's brake or stalk is the only way out.
- How EPAS behaves when 0x488 comes only from openpilot as inactive frames, or not at all, during PENDING and BLOCKED.
- The rx/fwd hook order in the pinned panda firmware.
- The heartbeat check cadence and phase on the device.

## Tests this needs before merge

- Panda:
  - The latch with controls lost lands in BLOCKED.
  - A heartbeat exit in COMMA moves to BLOCKED on the next frame.
  - Type 3 passes through when openpilot can't steer, and is ignored while it can.
  - BLOCKED accepts only the silent cancel, and nothing under AEB.
  - A mutation run with no survivors.
- Python: a hands-on override in pending or comma gives "blocked", the alert and cancels.
- Closed loop (still missing everywhere): carstate + carcontroller + libsafety with 1 Hz heartbeat checks across PENDING → COMMA.
