# openpilot 1.0 ports — status 2026-12-19

## Pre-AP (Task A): done locally, NOT pushed
- Local branch `preap-1.0` at `e8d9f9e17` in `~/workspace/openpilot-1.0-port/preap-1.0`
  (merge `435361fe8` of teslaopen preap `41a9f9c54` onto upstream v1.0 `8773a6b3f`
  + docs `e8d9f9e17`). Detail: PORT-STATUS-PREAP.md.
- Ported (79 files vs v1.0): EPAS flasher+guided setup incl. 15s preflight wait,
  stalk following opt-in/default-off, driving-feel adapted to 1.0 planner
  (defaults=stock), update-dialog scroll fix, Developer update history +
  maneuver description, "openpilot Speed Control (gas + brake)" gated OFF,
  extra-cameras check. No qrcode_*.npz touched.
- Autospeed bounding: e2e candidate (model accel/curve/shouldStop) excluded on
  pre-AP unless Speed Control opt-in (`driving_prefs.e2e_autospeed_allowed`,
  longitudinal_planner.py:174-175); stalk output stays within stalk-tap
  authority; no stoplight claim on no-brake paths.
- Tests: py_compile 59 files OK; driving_prefs+lateral_offset 45 OK;
  nap_setup_state 12; extra_cameras 7; flash_epas_sim 20. UI/device/on-car
  NOT tested (no cereal/raylib/scons on VM).
- Blockers: opendbc/panda interim pins (therotherman/opendbc 13698d341 — must
  not delete; NotAutopilot/panda 282fae705) vs upstream pins; opendbc rebase
  onto 1.0 + safety tests + panda decision blocks build/road test.
  Cereal EventNames renumbered @107-114 (old logs decode differently).
- Source discrepancy: task head `e190a40` not found locally; merged live
  `41a9f9c54` + re-applied rename. Verify before pushing.
- Push: 2,023 files vs live preap; only as new `preap-1.0` branch. Connector
  snapshot cannot carry binary EPAS firmware or submodule pins; bundle needs
  full fetch (sparse/blobless worktree incomplete). NOT pushed — also a
  security gate flagged processing this tree (see below).

## AP1 (Task B): blocked at security gate, nothing built/pushed
Detail: PORT-STATUS-AP1.md.
- Copying upstream tree flagged; work stopped. Needs Joe's explicit approval
  naming processing the upstream v1.0 tree (copy/checkout/build/test), or an
  alternative vetted source. Generic "keep going" does not clear it.
- Verified read-only: v1.0 tag 8773a6b is 4 commits before release commit
  5df3948 (model + 3 mici UI files) — confirm base. Jack's 3 opendbc commits
  (449dca2/b2ef4ef/1ebaab4) can cherry-pick onto v1.0 opendbc pin 66b40028,
  attribution intact. Panda pin upstream 2ac5253d vs xnor a797998 — decision.
- AEB copy discrepancy: Jack's code keeps stock AEB during alpha-long
  (interface.py:69); our copy says "Tesla AEB off" — fix copy or decide.
- Jack audit vs issues 001-029 / unmerged therotherman fixes (99a3be5,
  5bfd651): those sources not in local clones; audit pending fetch/provision.
  No Jack fix integrated/rejected yet — table to be filled once unblocked.
- teslaopen/opendbc creation + interim pin: documented in PORT-STATUS-AP1.md;
  therotherman/opendbc untouched.

## Decisions needed from Joe
1. Explicit go-ahead to process upstream v1.0 tree despite flag (names step),
   for AP1 build + preap-1.0 push/bundle.
2. Base: v1.0 tag 8773a6b vs release commit 5df3948.
3. Panda pin: upstream vs xnor/NotAutopilot.
4. AEB copy wording given Jack keeps stock AEB.
5. Verify preap head discrepancy (e190a40 vs 41a9f9c54).

## Update 2026-12-19 late (Joe approved processing upstream v1.0 tree)

### AP1 1.0: built locally, NOT pushed
- openpilot `ap1-1.0` 62285bfc8 (base release 5df3948), opendbc `ap1-1.0`
  d758f950 (1.0 pin + JackStromberg 3 commits cherry-picked, credit intact).
  Detail PORT-STATUS-AP1.md; package your_files/ap1-1.0-package.zip with push
  instructions (Joe creates teslaopen/opendbc, pushes both; connector snapshot
  infeasible). Live ap1/preap untouched.
- Layer: driving-feel (defaults stock, live), scroll fix, update history,
  extra cameras, Speed Control rename gated OFF, AP1.md Jack credit. Guided
  setup not carried (xnor stalk-latch text false here).
- AEB: verified panda forwards DAS_control during DAS_aebEvent==1; copy =
  "AEB kept, not guaranteed". New "Tesla Emergency Braking (AEB)" toggle
  default ON, confirm to disable, HW1 + Speed Control only, ALLOW_DEBUG-gated
  safety bit; unproven to fully disable Tesla-side AEB, passive capture needed.
- Options principle: every carried feature has plain-name UI option, safe
  default, units, live where feasible (table in PORT-STATUS-AP1.md).
- Tests: py_compile 19, unit 21+28+5+7, safety gcc -Werror. Untested: opendbc
  Python safety/car, UI render, device/on-car.

### Jack audit complete (JACK-AUDIT.md)
001-029: verified-integrate 5 (001,002,010,011,014), already-covered 8,
rejected/held 9, not-applicable 7. Neither unmerged branch merges as-is.
NOT yet integrated into ap1-1.0 build (next commits): 001 alpha gate ignores
is_release (force Speed Control off/consent), radar A/B stale point fix,
refused 0x488 angle baseline fix, honest copy items 002/010/011/009.
Jack tests not independently verified (execution-risk flag on clone).

### Pre-AP options audit (read-only, gated)
Tici options largely present; mici parity is biggest gap (no Follow toggle,
no Driving feel, no Emergency Disable/Reset, no Update history). Params
without UI listed in audit; AEB correctly non-toggleable on preap.
Implementation needs Joe explicit approval naming processing local preap-1.0
tree (edit/py_compile/test/local commits) despite flag.

## Morning update 2026-12-20 (audit fixes integrated locally)

Joe had already received the overnight build/audit summary late
2026-12-19; this run verified state and integrated the remaining
verified audit items within his Dec 19 authorization. Nothing pushed.

- GitHub verified 2026-12-20 morning: live `ap1` = `90ce0115a`,
  live `preap` = `e190a40fe` (unchanged); `ap1-1.0` / `preap-1.0`
  do not exist on GitHub yet (404).
- opendbc `ap1-1.0` now `bf1072fd5`: 001 release gate (stale
  AlphaLongitudinalEnabled forced off when is_release), radar A/B
  mismatch drops tracked stale point (+test), 014 refused steering
  frame resets angle baseline to measured (+safety C compiles clean
  with/without ALLOW_DEBUG, -Wall -Wextra -Werror; Python tests
  still blocked on VM: no capnp).
- openpilot `ap1-1.0` now `48bb8038f`: AP1.md honest-limits copy
  (002 light wheel hold, 009 ELK not intact, 010 calibration
  >15 mph re-verified in 1.0 calibrationd, 011 live Speed Control
  state / release forced off) + opendbc gitlink to `bf1072fd5`.
- `your_files/ap1-1.0-package.zip` regenerated (5 opendbc + 8
  openpilot patches, updated heads/instructions); opendbc patch
  series verified to apply onto `66b40028` with identical tree.
- Still gated on Joe: manual push (create teslaopen/opendbc),
  pre-AP mici options parity (explicit approval naming that step),
  preap head reconcile (merged 41a9f9c54 vs live e190a40fe),
  opendbc rebase/panda pin for preap-1.0, device/parked checks.
