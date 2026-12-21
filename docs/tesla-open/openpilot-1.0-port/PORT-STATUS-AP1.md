# teslaopen AP1 1.0 port — status (Task B)

Date: 2026-12-19 (late). **Built locally, NOT pushed.** Joe explicitly
approved processing the upstream v1.0 tree (copy/checkout/build/test)
despite the earlier vendored-binary flag; that cleared the gate.
Live `ap1`/`preap` untouched; new branch `ap1-1.0` only.
Old partial copy `ap1-1.0/` superseded — do not use it.

## Branches / heads

- openpilot `ap1-1.0` = `62285bfc8` in
  `~/workspace/openpilot-1.0-port/ap1-1.0-build` (blobless clone of
  commaai/openpilot, sparse checkout openpilot/common/system/docs/scripts).
  Base = upstream release commit `5df3948` "release: openpilot 1.0"
  (what shipped; 4 commits after v1.0 tag `8773a6b`: Scarab rename +
  mici UI). 7 commits, 24 files, +2136/−24 vs base. No qrcode_*.npz.
- opendbc `ap1-1.0` = `d758f950af9fa4cbe08a5d5b4880890fcdb69bbb` in
  `~/workspace/openpilot-1.0-port/opendbc-ap1-1.0-build` (blobless
  commaai/opendbc). Base = 1.0 pin `66b40028`, then JackStromberg's 3
  commits cherry-picked clean, authorship intact:
  `06d15204` Model S HW1 (449dca2), `84661f3a` safety (b2ef4ef),
  `cdbf5041` Bosch radar (1ebaab4), plus teslaopen `d758f950`
  STOCK_AEB_DISABLED flag. therotherman/opendbc untouched.
- openpilot `opendbc_repo` gitlink → `d758f950…`, `.gitmodules`
  opendbc → https://github.com/teslaopen/opendbc.git (repo does not
  exist yet — creation steps below). Panda pin = upstream `2ac5253d`
  (decision: default upstream from 1.0; xnor `a797998` not carried —
  HW1 safety lives in opendbc and compiles into panda from the
  opendbc pin; revisit only with device evidence of incompatibility).
  Model S HW1 only; no Model X.

## teslaopen layer carried (from wt-ap1 on 7179e07)

1. `1312289fb` driving-feel controls (ea2eb0069, applied clean;
   already 1.0-planner-shaped). Defaults = stock: follow step 5 =
   1.45 s, Standard/Standard, lane offset 0 = zero correction.
   Longitudinal prefs only when `CP.openpilotLongitudinalControl`;
   stock-TACC default: autospeed planner output never actuated
   (controlsd.py:102 `longActive` gate), no stoplight claim.
2. `b3e563889` driving-feel UI (4f2e4de0f minus AP1.md hunk).
3. `737ecae4c` update-dialog scroll fix (4fd3eb42e; upstream 1.0
   still has the raw-string height bug, fix still needed).
4. `a746f6016` Developer update history + maneuver description
   (802596973).
5. `1f74a982b` extra cameras (86940f1d1; device.py button re-added
   against 1.0 layout).
6. `226e1daa8` Speed Control rename (2c671e87d intent) + AEB option.
   "openpilot Speed Control (gas + brake)", gated OFF default
   (AlphaLongitudinalEnabled, confirm dialog, hidden on release).
   Copy fixed: AEB kept/not guaranteed, NOT "AEB off".
7. `62285bfc8` AP1.md (rewritten for Jack architecture, Jack credit,
   options table) + RELEASES entry + submodule pin/URL.
- Guided setup NOT carried: 7179e07 ap1_setup text describes xnor
  double-stalk-down selection, tesla_legacy panda arbitration, and
  Model X — false for this port, so not "clean". AP1.md covers setup.

## AEB option (Joe: "turn on or off AEB Tesla side")

Verified mechanism [Certain, in code]:
- Camera `DAS_control` 0x2b9, `DAS_aebEvent==1` = AEB active
  (opendbc tesla_can.dbc VAL_ 697; safety tesla.h:276).
- Panda fwd hook (tesla.h:411 pre-change): camera DAS_control blocked
  only when longitudinal on AND stock AEB not active → during AEB the
  camera frame forwards, openpilot TX refused (tx hook). That is how
  Jack keeps stock AEB (`interface.py:69`). Stock-TACC mode forwards
  always: AEB untouched.
- Implemented: param `TeslaStockAebEnabled` default `"1"` (AEB ON);
  Developer toggle "Tesla Emergency Braking (AEB)" (HW1 only, confirm
  dialog to disable, onroad cycle); `selfdrive/car/tesla_aeb.py` +
  card.py set/clear safety bit 8 deterministically (stale-cache safe)
  only for HW1 + Speed Control on; opendbc
  `TeslaSafetyFlags.STOCK_AEB_DISABLED=8`, fwd hook blocks camera
  DAS_control during AEB when set. Flag honoured only under
  ALLOW_DEBUG like LONG_CONTROL → release panda ignores it, AEB kept.
  TX hook unchanged: OP never sends aebEvent≠0, never TXs long during
  AEB — safety not weakened, only forwarding stopped.
- Honest limits in UI/AP1.md: disabling is unproven to fully disable
  Tesla-side AEB (possible parallel path, KB 0x209 question; DI may
  fault/coast since OP also pauses); no effect with Speed Control
  off; never provoke AEB to test — passive DI_aebState/cluster A/B
  parked only. Capture still needed before claiming "AEB off" works.

## Options audit (Joe: every feature tuneable in interface)

| Feature | UI option | Default | Units/range | Live? |
|---|---|---|---|---|
| Lane position | Toggles → Driving feel stepper | Center | −60…+60 cm / 10 | Yes ~1 s |
| Following gap | Toggles → Driving feel stepper | 1.45 s | 0.70–1.90 s | Yes; Speed-Control only |
| Accel profile | Toggles segmented | Standard | Gentle/Standard/Brisk | Yes; SC only, ≤ stock ceiling |
| Braking profile | Toggles segmented | Standard | Smooth/Standard/Firm | Yes; SC only, emergency full |
| Speed Control (gas+brake) | Developer toggle + confirm | Off | on/off | Restart (safety param) |
| Tesla Emergency Braking (AEB) | Developer toggle + confirm-off | On | on/off | Restart; SC only |
| Extra Cameras | Device → CHECK button | — | read-only probe | On demand (button is the opt-in) |
| Update history | Developer → VIEW button | — | RELEASES excerpt | On demand |
| Guided setup | not carried (see above) | — | — | AP1.md instead |

Bounds enforced in code (driving_prefs clamps, planner caps, panda
limits); no option disables panda safety.

## Tests (run on VM)

- py_compile: 19 touched openpilot .py OK; opendbc tesla/*.py +
  safety test OK.
- Unit: test_driving_prefs 21 OK, test_lateral_offset 28 OK,
  test_tesla_aeb 5 OK, test_extra_cameras 7 OK (pytest-style, run via
  harness; no pytest on VM).
- opendbc safety C: gcc briefing compile check OK with and without
  `-DALLOW_DEBUG` (-Wall -Wextra -Werror).
- Patch series: both `git am` cleanly onto bases in fresh worktrees,
  Jack authorship preserved.
- NOT run: opendbc Python safety/car tests (no capnp/scons/venv on
  VM; setup.sh not run), cereal/raylib UI render, device build,
  panda flash, on-car anything. UI/on-car untested.

## Push: infeasible via connector, package prepared

GitHub connected, but snapshot push = no history/submodule pins,
≤2000 files/16 MiB UTF-8 — cannot carry openpilot tree. Prepared
`~/workspace/your_files/ap1-1.0-package.zip`: openpilot-patches (7),
opendbc-patches (4), AP1.md, PUSH-INSTRUCTIONS.md with exact steps:
create empty teslaopen/opendbc (don't init, don't delete
therotherman/opendbc), push opendbc ap1-1.0 from build clone, then
openpilot ap1-1.0; gitlink hash warning for the patch path.

## Remains / blockers

1. Joe: create teslaopen/opendbc + push both branches (above), or
   select repos for Muse and accept snapshot limits (not viable).
2. Device build + parked checks (fingerprint, dashcamOnly false,
   radar, EPAS no-fault, stock TACC engage/brake override, Autopark
   exclusion, defog/12V) before any road test; Speed Control last.
3. opendbc Python safety tests in proper venv (incl. new
   TestTeslaHW1LongitudinalAebDisabledSafety) + car tests.
4. AEB-off efficacy capture (passive only); first-AEB-frame behaviour.
5. Jack audit vs issues 001–029 / unmerged therotherman fixes still
   pending those sources (not in local clones); no fix integrated or
   rejected yet. Known Jack coverage: ESP_B cross-check, GTW checksum,
   brake RX, dashcamOnly without camera (interface.py:76).
6. Panda upstream pin on-device compatibility; mici (comma four) UI
   coverage of driving-feel/Developer toggles unverified.
