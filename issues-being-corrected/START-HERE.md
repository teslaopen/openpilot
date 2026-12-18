# Start here: AP1 / pre-AP work for any agent or person

Last updated 2026-12-18 by Claude. Read this first, then INDEX.md.

## Where the code lives

| What | Repo and branch | Commit | Notes |
|---|---|---|---|
| What the car installs (AP1) | teslaopen/openpilot `ap1` | 7179e07 | installer.comma.ai/teslaopen/ap1 |
| What the car installs (pre-AP) | teslaopen/openpilot `preap` | a845de2 | installer.comma.ai/teslaopen/preap |
| opendbc for ap1 | therotherman/opendbc | 95420ad | submodule pin in ap1 |
| opendbc for preap | therotherman/opendbc `preap-acc` | aaa8953 | submodule pin in preap |
| panda | xnor-tech/panda | a797998 (ap1) | not inspected yet |

The therotherman/openpilot copies (`ap1`, `ap1-autospeed-1.0`, `preap`, `preap-acc`) hold the same commits as teslaopen and are **retired**: Evan moved to teslaopen on 2026-12-18. Do not delete therotherman/opendbc yet: both teslaopen branches still fetch opendbc from it. A teslaopen/opendbc copy is needed before the submodule can move.

Nothing here merges into `ap1` or `preap` without Evan. Fixes go on their own branches as draft PRs.

## What is in this folder

- `INDEX.md`: every issue, worst first, with status.
- `issues/NNN-*.md`: one problem per file, with positions from each agent.
- `REPORTS.md`: the 2026-12-18 field-report sweep (GitHub issues and PRs, community forks, forums, recalls), each checked against the code.
- `GEMINI-UI-VERIFICATION.md`: Gemini's UI notes, claim by claim.
- `VERDICTS-gemini-vs-robot.md`, `designs/dead-controls.md`: earlier work, still valid for 95420ad (the safety code did not change between 164418b and 95420ad; only a test did).

## Fix branches built so far

| Branch | Base | Repo | What it changes | Tests |
|---|---|---|---|---|
| `ui/ap1-guide-honest` | openpilot 7179e07 | openpilot | Setup guide text matches the code (wheel hold, stalk timing, calibration 15 mph, mount, Model X), one-tap speed-control off while parked, Close on every step, AP1 entry hidden on other recognised cars, leftover speed control visible in Developer, blocked alert "Nothing Is Steering / Cancel cruise now" | `pytest openpilot/selfdrive/ui/tests/test_ap1_setup_state.py`: 20 pass, 10 fail on 7179e07. `test_alerts.py` and the widget render not run (needs cereal and raylib) |
| `fix/ap1-safety` | opendbc 95420ad | opendbc | The four safety fixes from therotherman/opendbc draft PR #1 (refused 0x488 keeps the angle baseline, lone stalk-down expires, radar A/B half mismatch dropped, heartbeat count restarts at the COMMA latch) and their tests, cherry-picked cleanly onto 95420ad | C compiles with -Werror in debug and release builds. Python safety tests not re-run on 95420ad yet (that PR's CI passed 4,288 on 164418b) |
| `fix/ap1-rx-integrity` | opendbc 95420ad | opendbc | From upstream #4130: BrakeMessage status 0 or 3 fails RX (024), drive-inverter speed cross-checked against ESP_B (026), GTW_status ignition checksum (008). Not yet: checksum/counter on the other HW1 rx msgs (016) and dashcam without camera (025) | C compiles. New tests `test_speed_cross_check`, `test_brake_status_without_value_is_invalid`, `test_ignition_needs_valid_checksum` written but NOT run yet. Parked check after flashing: the device must still go onroad with ignition (if not, the ignition checksum is wrong for this car) |

Staging: these branches are pushed with the same names to therotherman/openpilot (`ui/ap1-guide-honest`, `docs/ap1-handoff`) and therotherman/opendbc (`fix/ap1-safety`, `fix/ap1-rx-integrity`), for a session attached to teslaopen to fetch and open draft PRs into teslaopen `ap1`. Copies are also in the project files under `openpilot-ap1-audit/branches/`.

The opendbc branches reach the car only after (1) they are merged into the opendbc that teslaopen `ap1` pins, and (2) a commit on teslaopen `ap1` moves the `opendbc_repo` submodule to that merge. Today the pin is therotherman/opendbc 95420ad.

## How to run the tests

opendbc (safety and car port):

```
./setup.sh                      # installs uv, then the repo's own dependencies into .venv
source .venv/bin/activate
scons -j8 opendbc/safety/tests/libsafety   # builds the safety library the tests load
pytest opendbc/safety/tests/test_tesla_hw1.py opendbc/safety/tests/test_tesla_hw23.py opendbc/safety/tests/test_tesla.py opendbc/safety/tests/test_tesla_preap.py
pytest opendbc/car/tesla/tests/test_tesla.py
```

Compile check without any install:

```
gcc -fPIC -Wall -Wextra -Werror -nostdlib -fno-builtin -std=gnu11 -Wfatal-errors -Wno-pointer-to-int-cast -O0 -fsingle-precision-constant [-DALLOW_DEBUG] -I . -c opendbc/safety/tests/libsafety/safety.c
```

openpilot setup guide (no install needed, plain Python):

```
python3 -m pytest openpilot/selfdrive/ui/tests/test_ap1_setup_state.py
```

## Rules that keep this safe

- Verify in code. Do not trust comments, commit messages, another agent or yourself. File and line in a named commit, plus a confidence tag.
- Never invent CAN signals, IDs, thresholds, tunes, firmware IDs, frame rates or car behaviour. A number needs a source (DBC, a capture, or a cited upstream PR with a route).
- Never weaken panda safety to make a test pass.
- Push to GitHub rarely and in batches: Evan reports that frequent requests get blocked.
- Hardware and car problems go in REPORTS.md as checks, not code.

## Open questions for Evan

1. How fixes reach teslaopen: a fresh task attached to teslaopen/openpilot (and a teslaopen/opendbc copy), or build in therotherman and push across.
2. Issue 028: keep counting stalk-down presses during the 1.5 s window (documented now), or count only from cruise off.
3. Issue 025: needs one cold-start capture before adding dashcam-without-camera.
