# Index of issues

New here? Read [START-HERE.md](START-HERE.md) first. Field reports: [REPORTS.md](REPORTS.md). Gemini UI notes checked: [GEMINI-UI-VERIFICATION.md](GEMINI-UI-VERIFICATION.md).

Sorted by severity, then number. Update the status here when you change it in the issue file.

| # | Issue | Sev | Status | Blocks |
|---|---|---|---|---|
| [001](issues/001-stale-alpha-longitudinal.md) | A leftover setting can turn on openpilot speed control without asking | S1 | `confirmed` | steering-only drive |
| [002](issues/002-wheel-hold-does-not-pause.md) | "A light hold on the wheel pauses steering" is false | S1 | `confirmed` | steering-only drive |
| [003](issues/003-488-source-switch.md) | Every cruise pull swaps who sends the steering frame for 1.5 seconds | S1 | `needs-capture` | rolling capture, steering-only drive |
| [004](issues/004-heartbeat-squeeze.md) | Controls can be lost for the whole engagement, leaving Tesla cruise with nobody steering | S1 | `fix-proposed` | steering-only drive |
| [005](issues/005-no-cancel-in-pending.md) | openpilot cannot cancel cruise during the 1.5 s window, and may spam cancels after a failed engagement | S1 | `confirmed` | steering-only drive |
| [006](issues/006-python-panda-mode-mismatch.md) | Python and the panda can disagree on the driver's choice, with no alert | S1 | `confirmed` | steering-only drive |
| [007](issues/007-can-length-mismatch.md) | Python accepts any CAN length; the panda needs the exact one | S2 | `confirmed` | rolling capture |
| [008](issues/008-ignition-0x348-bus1.md) | Ignition comes from 0x348 on bus 0 or 1 with no checksum; the radar-collision claim is unproven | S2 | `disputed` | parked logging |
| [009](issues/009-elk-lkas-blocked-under-cruise.md) | Tesla's emergency lane keep is blocked while cruise is on | S2 | `confirmed` | nothing today; the driver needs to know |
| [010](issues/010-calibration.md) | Calibration needs straight driving above 15 mph; a stale calibration may carry over | S2 | `confirmed` | steering-only drive |
| [011](issues/011-speed-screen-contradiction.md) | The setup screen says speed control "is off" even when it is on | S2 | `confirmed` | nothing; misleading text |
| [012](issues/012-stalk-arm-window.md) | A double stalk-down arms comma mode for 10 seconds and nothing disarms it | S2 | `confirmed` | steering-only drive |
| [016](issues/016-rx-checksum-counter-off.md) | All HW1 rx checksum and counter checks are off | S2 | `confirmed` | nothing today; known limit |
| [020](issues/020-vehicle-moving-from-cruise.md) | The panda decides "moving" from the cruise state, not wheel speed | S2 | `confirmed` | nothing today |
| [021](issues/021-rx-rates-unproven.md) | The panda's expected message rates have not been seen on this car | S2 | `needs-capture` | rolling capture |
| [027](issues/027-no-output-strand.md) | After a brief ignition or onroad drop, the panda can stay in no-output for the rest of the drive | S2 | `needs-capture` | steering-only drive |
| [026](issues/026-one-speed-source.md) | The panda takes speed from one message, unchecked, with no cross-check | S2 | `open` | road drives above walking speed |
| [028](issues/028-downs-in-window-choose-openpilot.md) | Two quick stalk-down presses just after a single pull can switch the choice to openpilot | S2 | `confirmed` | nothing; the driver needs to know |
| [013](issues/013-down-seen-wraparound.md) | A single stalk down can arm the panda after 71.6 minutes without cruise | S3 | `fix-proposed` | nothing today |
| [014](issues/014-refused-frame-updates-angle.md) | A refused steering frame still updates the panda's last-angle memory | S3 | `fix-proposed` | nothing today |
| [015](issues/015-autopark-states.md) | Autopark states 8, 9 and 10 are not treated as Autopark | S3 | `confirmed` | Autopark/Summon (no-go anyway) |
| [017](issues/017-steer-ratio-15-vs-14.md) | Panda steering limits use a steer ratio of 15; the Model S HW1 uses 14 | S3 | `open` | nothing today |
| [018](issues/018-tests-thinner-than-they-look.md) | The safety tests cover less of the real default setup than they seem to | S3 | `confirmed` | nothing today |
| [024](issues/024-brake-status-quality-unchecked.md) | The panda reads the brake as released when BrakeMessage's status is unknown | S3 | `open` | nothing today |
| [025](issues/025-no-dashcam-without-camera.md) | No dashcam mode when the camera is not seen; one HW1 fingerprint looks like a protocol header | S3 | `open` | nothing today |
| [019](issues/019-canbus-global.md) | Bus numbers live in a process-wide object | S4 | `confirmed` | nothing today |
| [023](issues/023-branch-ci-failures.md) | CI fails on this branch for reasons that are not driving risks | S4 | `confirmed` | nothing today |
| [029](issues/029-stale-steer-limited-flag.md) | openpilot's "limited by safety" flag compares against stale output (upstream) | S4 | `open` | nothing today |
| [022](issues/022-firmware-matches-tree.md) | The panda firmware is built from this opendbc, with ALLOW_DEBUG | info | `confirmed` | nothing |

## Designs

- [Dead controls: no dead steering, no silent camera block](designs/dead-controls.md) (proposal, Block 5)

## Scorecard of the three audits (Claude, 2026-12-17)

- **Muse's verification is mostly right.** Where Muse and Gemini disagree (008, 007 freeze, 014 trigger), the code supports Muse.
- **Gemini mostly repeats Muse's earlier audits correctly.** Its "six new defects" are fewer: the wraparound (013) and the test gap (018) are real and new, the 0x348 radar collision (008) is unproven, and two claims (007 freeze, 014 trigger) are overstated. Several line numbers are off by a few lines.
- **My own first audit missed real items** that Muse found: 002 (wheel hold), 004 (heartbeat squeeze), 005 (no cancel in PENDING, cancel spam) and 010 (15 mph calibration). The items I did raise all hold. 017 (steer ratio) is mine and still unanswered.
