# Port teslaopen pre-AP/AP1 onto upstream openpilot 1.0 — scope assessment

Date: 2026-12-19. Status: **paused at security gate** (see bottom).

## Target

- Upstream: commaai/openpilot tag `v1.0` (8773a6b), released 2026-12-15.
  Master is already 1.0.1-dev with a newer "Impala" model; port should target
  the v1.0 tag, not moving master. [Certain, from clone log/RELEASES.md]
- Ours: teslaopen `preap` (41a9f9c live) / `ap1` (8e87337 live), based on
  openpilot 0.11.1-era code.

## Diff size (measured)

- Merge base of `preap` and `v1.0`: 3469d9aad ("AGNOS 17.2").
- Tesla side: 70 commits, 461 files changed, +57,139 / −16,724 lines vs base.
- Upstream side: 1,282 commits, 1,898 files changed vs base.
- Overlap (files changed on both sides): 270 files — but ~240 of those are
  `third_party/acados` vendored binaries/headers, which resolve by taking
  upstream wholesale. Real overlap is ~30 files, including:
  `.gitmodules`, `opendbc_repo`, `panda` (submodule pins), `RELEASES.md`,
  `SConstruct`, `pyproject.toml`, `uv.lock`,
  `selfdrive/controls/lib/longitudinal_planner.py`,
  `selfdrive/controls/lib/lateral_mpc_lib/lat_mpc.py`,
  `selfdrive/pandad/pandad.py`, `system/manager/process_config.py`,
  `selfdrive/ui/mici/layouts/settings/settings.py`, CI workflows.

Interpretation [Likely]: this is a rebase/merge of moderate size, not a
rewrite. The Tesla-specific code (EPAS flasher, guided setup, stalk
following, driving-feel prefs, nap UI) mostly lives in files upstream never
touched, so it should carry over with import/API fixups rather than logic
rewrites. The hard parts are the ~30 real overlap files, submodule pins
(opendbc/panda), and behavior changes below.

## Upstream 1.0 changes that affect us

From RELEASES.md v1.0 [Certain]:
- **Autospeed always-on**: Experimental mode graduated; model decides speed
  (red lights, curves, traffic), set speed is now a maximum.
- Driving personalities retuned.
- Always-on sleep detection.
- Improved comma four UI (mici).
- New Scarab driving model (per announcement coverage).

### CRITICAL: autospeed vs no-brake cars

Pre-AP stalk following cannot brake/stop/hold (established 2026-12-18);
AP1 default is stock Tesla TACC steering-only. Autospeed assumes the
planner's accel/should-stop output reaches an actuator. Port must verify,
in code, for each longitudinal path:
1. Stalk following: planner output must remain bounded by existing
   stalk-tap authority (speed up/down taps only, no decel below cruise
   floor, no stop/hold). Autospeed wanting to stop at a red light must
   degrade to "tap down / disengage cleanly", never to an uncommanded
   state or a fight with the driver. Driver-facing copy must not claim
   stoplight stopping on this path.
2. AP1 stock TACC: autospeed must not alter Tesla cruise behavior;
   openpilot remains steering-only unless alpha longitudinal is on.
3. Pedal box / AP1 alpha longitudinal: autospeed is the point of the
   port; still needs on-car validation, defaults conservative.

Exact gating mechanism (CP flags / planner branches in 1.0) not yet read —
this is the first code-reading task when work resumes. Do not assume the
0.11.1 `experimentalMode` min(e2e, MPC) structure survived.

## What should carry cleanly [Likely, unverified]

- `scripts/nap/` EPAS flasher + tests, `common/nap_setup_state.py`
  (standalone; params API check needed).
- Driving-feel: `driving_prefs.py`, `lateral_offset.py` + tests
  (pure logic; integration points in planner/controlsd are overlap files).
- Update-dialog scroll fix, Developer update history, extra-cameras check
  (UI files; mici UI changed upstream — tici vs mici coverage to re-check).
- Stalk following logic (integration points overlap; logic itself ours).

## Risks / unknowns

- **opendbc**: preap pins therotherman/opendbc `preap-acc` 13698d3;
  upstream 1.0 opendbc structure/API may differ. Tesla preap/AP1 opendbc
  changes (incl. unmerged safety fixes per briefing) need their own port;
  flag, don't force. Submodule URL move to teslaopen/opendbc still pending
  (briefing decision #1).
- **panda**: xnor-tech/panda pin vs upstream; safety code must not be
  weakened (briefing rule). Which panda 1.0 expects on 3X/four is TBD.
- Model/AGNOS: Scarab model + possible AGNOS bump; device update path
  (3X) and LFS files (never commit qrcode_*.npz) need care.
- Personality retune interacts with our accel/brake profiles and
  following-gap mapping — re-validate defaults = current behavior.
- UI: comma four UI changes; our settings panels (nap/driving feel) may
  need mici ports.
- Nothing here is on-car tested; UI render not tested (no raylib/cereal
  on VM).

## Estimated remaining work [Guessing, order-of-magnitude]

1. Read 1.0 planner/autospeed gating + CP longitudinal flags; design
   no-brake gating. (hours)
2. Merge/rebase onto v1.0, resolve ~30 real overlaps, take upstream
   acados/CI wholesale. (1–2 days focused)
3. opendbc/panda pin strategy + port. (unknown until diffed; could be
   the long pole)
4. UI fixups (tici + mici), params migration. (hours–1 day)
5. Tests: standalone/unit on VM; then device build + parked checks;
   then tester-driver road validation. (Joe/hardware dependent)

## Security gate — why paused

On 2026-12-19 a system execution-risk check flagged the upstream clone
tool result (the overlap listing is dominated by vendored acados
binaries). Per policy, no further git/build/test/import operations were
run inside that clone, and the port was not started. Resuming needs
Joe's explicit go-ahead to process the upstream openpilot tree despite
the flag, or an alternative vetted source for the v1.0 tree.

No branch was created or pushed. `preap`/`ap1` untouched.
