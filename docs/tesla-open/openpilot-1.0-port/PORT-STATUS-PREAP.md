# Pre-AP port onto upstream openpilot v1.0 — status (Task A)

Date: 2026-12-19. Local only, **nothing pushed**. Joe authorized processing
the upstream v1.0 tree (per task); the SCOPE.md security gate is therefore
lifted for this work.

## Branch / head

- Worktree: `~/workspace/openpilot-1.0-port/preap-1.0` (sparse cone:
  openpilot/{selfdrive,common,system,cereal}, common, system, scripts,
  docs, docs-nap, .github + root files; blobless promisor clone shared
  with `upstream/`).
- Branch: `preap-1.0`, head `e8d9f9e17`.
- Commits on top of v1.0:
  1. `435361fe8` Merge teslaopen preap (`41a9f9c54`) onto upstream
     openpilot v1.0 (`8773a6b3f`) — parents exactly those two; merge base
     `3469d9aad` as in SCOPE.md. All port adaptations are in the merge
     resolution (documented in the commit message).
  2. `e8d9f9e17` preap-1.0: honest README banner + autospeed bounding docs.
- Source discrepancy [Certain]: task said wt-preap head `e190a40`; that
  object does not exist locally. `~/workspace/driving-prefs/wt-preap` HEAD
  is `b3f9fb727` (feat/driving-prefs-preap + Speed Control rename), and
  teslaopen/preap live head in the upstream clone is `41a9f9c54`, which
  already contains driving-feel (squashed `ad6d4161e`), update-dialog fix,
  EPAS 15 s preflight, and Developer update history. I merged `41a9f9c54`
  (the live branch) and re-applied the `b3f9fb727` Speed Control rename
  (tici + mici) in the merge resolution. If `e190a40` is a newer preap
  head, it needs a follow-up merge/cherry-pick — check before pushing.

## What ported

79 files changed vs v1.0 (+10,771/−130). Real conflicts were ~31 paths
(merge-tree predicted ~50 incl. file-location; 447 acados conflicts
resolved by taking upstream wholesale — vendored `third_party/acados`
deleted, packaged `comma-deps-acados` kept; CI workflows taken upstream
wholesale, preap `migrate-lfs`/`vendor-acados` workflows dropped).

Carried over, relocated to the 1.0 `openpilot/` layout:
- EPAS flasher + guided setup incl. 15 s preflight wait
  (`scripts/nap/flash_epas.py` deadline `start + 15.0`,
  `openpilot/common/nap_setup_state.py`, tici+mici nap/nap_setup UI,
  script runners under `openpilot/system/ui/...`).
- Stalk following ("Follow the car in front", opt-in, default off:
  `NAPFollowLeadEnabled` PERSISTENT BOOL with no default true in
  `openpilot/common/params_keys.h`; restart-after-change copy kept).
- Driving-feel prefs adapted to 1.0 planner (below), defaults = pre-port
  behaviour (gap 5 = 1.5 s, Standard/Standard, lane offset 0 = exact zero
  correction in controlsd before `clip_curvature`).
- Update-dialog scroll fix (`offroad_alerts.py`), Developer update
  history + maneuver description, "openpilot Speed Control (gas + brake)"
  rename (alpha gated OFF default: `AlphaLongitudinalEnabled`
  PERSISTENT|DEVELOPMENT_ONLY, toggle default from param = off).
- Extra-cameras check (tici nap panel + mici button, clean).
- Radar 8 Hz validity fix, card pre-AP software-cruise target,
  selfdrived pedal-long alerts / steering-only-on-brake, car_events,
  soundd onroad, tici (comma 3) boot block, docs-nap, AGENTS.md.

Dropped as superseded upstream (documented in merge commit): lateral MPC
(removed in 1.0), pandad unsupported-panda skip (1.0 pandad rewritten —
revisit with panda pin decision), loggerd VA-API/Darwin link hacks,
setup_xvfb hardening, acados codegen API changes, personality-UI removal
(upstream 1.0 personality UI kept; see remains).

cereal: pre-AP `EventName` entries renumbered @107–114 in
`openpilot/cereal/log.capnp` (upstream took @100/@102/@104/@105/@106).
Old preap logs will decode those events differently. No `qrcode_*.npz`
touched (0 in diff vs v1.0) [Certain].

## Autospeed bounding design (no-brake paths)

How 1.0 gating works [Certain, read in code]:
- Planner has no Experimental-mode gate. It always computes
  `output_a_target_e2e = modelV2.action.desiredAcceleration + curve_offset`
  (`openpilot/selfdrive/controls/lib/longitudinal_planner.py:156-157`,
  curve offset from `CurveSpeed`, accel-boost applied :163) and selects
  `min(mpc, cruise, e2e)` (:177 in ported tree; upstream :116-122).
  `shouldStop` is `any()` over candidates, so the model's red-light
  `shouldStop` propagates upstream.
- Actuation gate is downstream: `CC.longActive = ... and
  CP.openpilotLongitudinalControl` (`controlsd.py:109`), and
  `actuators.accel` comes from `longitudinalPlan.aTarget` only then.
  Stock dumb cruise (`openpilotLongitudinalControl=False, pcmCruise=True`
  per docs-nap/engagement.md) therefore never actuates planner output.
  Stalk following flips `openpilotLongitudinalControl=True,
  pcmCruise=False`, so planner output *does* reach the stalk-tap
  actuator in opendbc — that is the path that needed bounding.

Bounding implemented: in the planner, the e2e candidate (incl. curve
slowdown, accel boost, and model `shouldStop`) is only added to the
candidate list when `e2e_autospeed_allowed(is_preap,
alpha_longitudinal_enabled)` (`driving_prefs.py`, planner :174-175).
On pre-AP that is true only with `AlphaLongitudinalEnabled` on — the
explicit gas+brake (pedal/iBooster) opt-in, off by default. Stalk
following and stock cruise get MPC-following + driver set-speed cruise
candidates only, i.e. exactly the pre-1.0 preap behaviour, bounded by
stalk-tap authority in opendbc (tap rate, driver maximum, ~18 mph floor;
engagement.md). No stoplight-stopping claim on those paths: README
banner, RELEASES entry, Developer toggle copy (tici+mici), and
docs-nap/engagement.md all say so plainly. MPC/cruise `shouldStop`
(lead-based) is retained as before; only the model candidate is excluded.
Non-pre-AP cars keep upstream 1.0 autospeed unchanged.

Driving-feel adaptation notes: follow gap via
`long_mpc.get_T_FOLLOW(personality, nap_follow_dist)` (1–7 → 0.7–1.9 s,
default 1.5 s; upstream standard personality is 1.45 s — default kept at
preap stock, not upstream); jerk cost factor into `mpc.set_weights`;
Gentle caps positive output at 65% of ACCEL_MAX (1.0 planner has no
`get_max_accel`/turn clip, so Brisk's planner bound is a no-op and Brisk
differs only via jerk cost — documented in code); Smooth comfort decel
cap −1.0 with emergency restore (FCW/forceDecel/lead ≤1.5× safe
distance); adaptive-accel lead cap applied to selected output;
non-finite vCruise guard kept.

## opendbc / panda pin strategy

Interim pins kept as the known pre-AP pair, clearly marked in
RELEASES.md, README banner, and merge commit:
- `opendbc_repo`: therotherman/opendbc `13698d341` (`.gitmodules` branch
  `wiper-fix-preap`). **therotherman/opendbc must not be deleted.**
  Upstream 1.0 pins commaai/opendbc `66b400280`.
- `panda`: NotAutopilot/panda `282fae705` (branch `master-nap`).
  Upstream 1.0 pins commaai/panda `2ac5253dd`.

[Certain] The interim opendbc is 0.11-era; 1.0 openpilot imports
opendbc APIs (`opendbc.car.interfaces.ACCEL_MIN/MAX`,
`car_helpers.interfaces`, `vehicle_model`, `opendbc.can.CANParser`,
`opendbc.car.uds`) and CarParams fields that the interim fork may not
match. I did not diff the opendbc API (submodule not checked out) and did
not force/invent compatibility. Port needed: rebase the preap opendbc
commits (incl. stalk ACC, EPAS safety, unmerged safety fixes per
briefing) onto 1.0 opendbc, run its safety tests, then decide panda
(upstream vs NotAutopilot fork — never weaken panda safety; the 1.0
pandad flow may require the upstream panda). Until then this branch is
**not road-ready** and likely does not build/run end-to-end on a device.

## Tests (VM, exact)

- `py_compile` on all 59 touched .py files: OK (after fixing a
  comment-swallowed comma in process_config.py found by this check).
- `python3 -m unittest openpilot.selfdrive.controls.tests.test_driving_prefs
  openpilot.selfdrive.controls.tests.test_lateral_offset` → **45 OK**
  (driving prefs incl. 3 new autospeed-gating tests, lateral offset).
- `test_nap_setup_state` (pytest-style, run via direct harness; no pytest
  on VM) → **12 passed, 0 failed**.
- `test_extra_cameras` (tmp_path supplied by harness) → **7 passed**.
- `test_flash_epas_sim` (minimal pytest stub harness for
  fixture/parametrize; fixed stale `common/` path and `cereal` stub to
  `openpilot.cereal`) → **20 passed, 0 failed** (11 test fns,
  parametrized cases).
- Not run: anything needing cereal/raylib/scons/pytest or submodules —
  UI render, planner/controlsd integration, longitudinal maneuver sims,
  process replay, opendbc safety, device build, on-car. Planner changes
  are compile-checked and unit-covered only at the pure-helper level.

## Remains / blockers

1. opendbc 1.0 port + panda decision (long pole, above). Blocks build,
   fingerprinting, safety validation, and any road test.
2. Confirm preap source head (`e190a40` missing; merged live `41a9f9c54`
   + rename from wt `b3f9fb727`).
3. On-device: scons build, UI render tici+mici (nap panels, driving
   feel — mici has no driving-feel section, as before), params migration
   (`ExperimentalMode` param retained for interim opendbc; unused in
   1.0 Python), personality copy mismatch (upstream "aggressive follows
   closer" does not change pre-AP follow gap, which the Driving-feel gap
   overrides; personality still affects jerk).
4. Parked/road validation by tester drivers only after (1): stalk
   following bounds, alpha Speed Control + autospeed stops, EPAS
   preflight/flash, lane-offset gains (starting points per SUMMARY.md).
5. LFS: `.lfsconfig` taken upstream (preap LinuxLover LFS url dropped);
   confirm model/asset fetch path for teslaopen before any install test.

## Push feasibility

Local branch only; parent handles push/bundle. Vs teslaopen preap head
(`41a9f9c54`): **2,023 files changed** (+77,848/−170,687) — that is the
upstream 1.0 delta, expected for a new `preap-1.0` branch (not a merge
into `preap`). Vs v1.0: 79 files. Push as a new branch only; do not
force onto `preap`/`ap1`. Bundle/push will need the blobless promisor
objects (upstream clone) or a full fetch — the sparse worktree alone is
not a complete repo copy.
