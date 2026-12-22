# Warnings and fixes for the coordinator agent (Robot): Tesla Open branches, 2026-12-22

From: an independent read-only audit (Workstream C style). Nothing was pushed. Every finding has file:line in the per-branch files under `openpilot-ap1-audit/branch-audits-2026-12-22/`. Tags: [Certain] = read in code or proven by a test or sim; [Likely] = strong inference; [Guessing] = gap.

Heads audited (git ls-remote 2026-12-22 02:15Z). Re-check before acting; they move:

```
teslaopen/openpilot  preap      30c249df9  (code = bfc2f1ce0; first pass at 64065b5d7)
teslaopen/openpilot  preap-1.0  ca94d5af8  (code = cd7479ac9; first pass at 3c6095b65)
teslaopen/openpilot  ap1-1.0    5199fd4d9  (code = fc9581633)
teslaopen/openpilot  ap1        bdc7ebb01  (code = d4d73b156)
therotherman/opendbc preap-acc  13698d3    (live preap pin)
therotherman/opendbc preap-1.0  2925871    (preap-1.0 pin)
therotherman/opendbc preap-1.0-python 05b7b95
therotherman/opendbc preap-1.0-wip    7df8a095
teslaopen/opendbc    ap1-1.0    bf1072fd5  (ap1-1.0 pin)
BogPilot/openpilot   bogpilot-1.0-testing 304c8b36 (reference)
```

## Verdicts

| Branch | Verdict | Why |
|---|---|---|
| preap (live) | GO, informed tester, with 3 driver warnings | Steering + stalk following work as designed. Cancel <0.6 s is ignored, following never speeds back up, no brake-now alert. |
| preap-1.0 | NO-GO on the road; parked checks only | Follow floor undone after 1 s; panda firmware not built or flashed; cancel and ratchet carried over. |
| opendbc preap-1.0 | Right base; fix the items below | Suite passes. |
| opendbc preap-1.0-python | Don't merge | Duplicates preap-1.0 with different ordinals; merge breaks capnp and the CAR enum. |
| ap1-1.0 | GO, informed testers, stock TACC only | Dec 21 blockers fixed. Braking cap remains in Speed Control. |
| ap1 (live) | GO, stock TACC only | Unchanged code. Braking cap remains in Speed Control. |

## Blockers, in the order to fix (each: what, where, fix, test)

1. **Driver cancel within 600 ms is ignored, and steering stays on.** preap and preap-1.0 [Certain].
   - Live: `opendbc/safety/modes/tesla_preap.h:452` (13698d3) and `preap/engagement.py:190-193`.
   - 1.0: `tesla_preap.h:435` (2925871). Tests assert it: live `test_tesla_preap.py:297-306`, 1.0 `:115-129`.
   - Fix: on 2925871 a fresh stalk counter already tells a driver frame from an echo. Accept a fresh-counter cancel at any time, and keep the window only for repeated-counter frames. Do the same in engagement.py: only treat a CANCEL as an echo if it arrives within ~150 ms of our own spoofed CANCEL TX.
   - Tests: driver cancel at 100 ms and 300 ms after engage disengages (panda + Python).
   - Also fix the coordination doc. Its parked-check line says "Stalk cancel disengages (incl. <600 ms)", which is false on every pre-AP head today.
2. **preap-1.0 follow floor is undone after about 1 s.** `openpilot/selfdrive/controls/lib/longitudinal_planner.py:95` calls `clamp_follow_distance(...)` without `brake_authority`, so it defaults to True (`driving_prefs.py:87`) [Certain].
   - Fix: pass `brake_authority=self._brake_authority`. Make the UI steppers (`ui/layouts/settings/nap.py:208, 247`, `ui/mici/layouts/settings/nap.py:129`) use the same floor.
   - Test: no pedal, NAPFollowDistance=1, run 40 planner updates, assert `nap_follow_dist == 3`.
   - Port the same floor to live preap, where `NAPFollowDistance` is PERSISTENT with no floor (`common/params_keys.h:135`).
3. **Stalk following only ever slows down.** preap and preap-1.0 [Certain; sim: 60 mph → 36 mph after a 6 s lead slowdown, no recovery in 24 s].
   - In pre-AP software cruise, card sets vCruise = `CS.cruiseState.speed` = DI_cruiseSet: live `selfdrive/car/card.py:197-202`, 1.0 `card.py:193-210`.
   - carcontroller passes it as `max_speed_units`: 13698d3 `tesla/carcontroller.py:141`, 2925871 `:127`. Each down step lowers the "driver max".
   - Fix: keep a driver maximum on CarState. Set it from DI_cruiseSet at engage, and again after each driver stalk change once the 3 s driver pause ends. Use it for `hudControl.setSpeed` and `max_speed_units`.
   - Test: the sim above returns to 60.
   - The coordination doc's "never above driver max" holds today only because of this bug.
4. **Panda has no upward set-speed bound** [Certain]. The doc says "panda-side driver-max not feasible". I disagree: the panda already parses 0x368, and DI_cruiseSet is byte 6 of the same frame (`tesla_preap.dbc` DI_cruiseSet 48|8@1+).
   - Latch the readback when controls_allowed rises, lower the latch when the readback falls, and allow +1 (lever 16 while ENABLED) only below the latch. Raise the latch only on a real driver UP frame (fresh counter, lever 16/4 on RX).
   - Add tests. Do this after fixing 3, so the two agree.
5. **opendbc preap-1.0-python must not be merged onto preap-1.0** [Certain on the merged text].
   - Both branch from wip. `git merge-tree` conflicts only in PREAP-1.0-PORT.md, but the result has every pre-AP CarState field twice with different ordinals (`car.capnp` merged lines 206-227), `TESLA_MODEL_S_PREAP` twice in `values.py` (lines 64, 76) with different radar DBCs, and duplicate interface hunks.
   - Fix: drop it, or rebase onto 2925871 keeping only what's missing. Add CI that compiles car.capnp and imports `opendbc.car.tesla.values`.
6. **No alert when stalk following can't slow enough** [Likely; none found]. Add an audible event when planner accel < about -1.0 m/s² and the set speed is at the ~18 mph floor (`stalk_acc.py:31`) or readback has stopped answering. Pedal mode has pedalMaxRegen; the stalk path has nothing.
7. **preap-1.0 recognition is only half done** [Certain on code].
   - The opt-in gate works (`card.py:113-118`; only `nap_setup.py:121-124` writes it).
   - But there is no CAN sanity gate, and nothing forces the fingerprint: `fingerprints.py:71` says NAPForcePreAP forces it, yet no code reads it for that. A pre-AP car that misses the single CAN fingerprint (`fingerprints.py:75-80`) is told "This car isn't supported" (`nap_setup_state.py:141-143`).
   - State where that fingerprint was recorded (hard rule: no invented signals).
8. **ap1 and ap1-1.0 braking cap in Speed Control** [Certain]. `driving_prefs.py:61` `{Smooth -1.0, Standard -1.5, Firm -1.5}`, applied at `longitudinal_planner.py:142-155`. "Emergency" excludes red lights, stop signs and curves with no lead.
   - Fix: preap's design. Standard and Firm get no comfort cap, never cap when the model says stop or when the e2e/curve candidate wins, plus ~2 s hysteresis.
   - Test: default prefs equal `np.clip(a, ACCEL_MIN, ACCEL_MAX)`.
   - Correct AP1.md, RELEASES and the doc ("defaults unchanged").

## Should fix (not blocking an informed-tester drive)

- Stalk follow-distance value can write NAPFollowDistance=1 (0.7 s) at boot if the stalk reports 0, because `prev_stalk_follow` starts at 0 (13698d3 `tesla/carstate.py:49`, `preap/carstate.py:119-125`) [Certain on code; Guessing on what a pre-AP stalk sends]. Start it at None and skip the first reading. Accept the dial only on cars that have one.
- EPAS 0x370 checksum enforcement on 2925871 is tested only against its own formula (`test_tesla_preap.py:25-34`). Add real 0x370 frames from a logged pre-AP drive as fixtures before road use.
- Pre-AP safety tests on 2925871 no longer inherit the common angle-steering suite: 29 tests vs 124 on live. Inherit it.
- `e2e`/autospeed gate, lane hard-zero, and 0x2B9/0x214/gear/GTW gates on 2925871 are good. Keep them.
- Road edges with no std are now ignored (preap-1.0 `lateral_offset.py:327, 330`). Treat a missing std as "no offset toward that side" instead.
- Installer debug (all branches):
  - `build.py` merges scons stdout into the progress pipe. Set `PYTHONUNBUFFERED=1` for scons so "progress:" lines aren't split.
  - Show only the last ~80 lines (or lines that look like errors) in the failure TextWindow.
  - ap1 lacks preap's log rotation (bfc2f1ce0). Carry it over.
- comma 4 "follow the car in front" button has no limit text (live `ui/mici/layouts/settings/nap.py:103`).
- `tesla_aeb.py:31` literal 8 is correct for bf1072fd5 but should import the enum.
- Vendored panda omits the MISRA checker and suppression lists, so the panda MISRA test can't run.

## Coordination doc "Fixed 2026-12-21" claims: which hold

| Claim | Holds? | Evidence |
|---|---|---|
| 3X Steering crash fixed | Yes (Dec 21 audit) | Regression test in 2ce3c9e |
| comma 4 parity: Follow toggle + driving feel on all branches | Mostly | Live preap mici `nap.py:103`; ap1-1.0 restored in 2eb1a0290. Live follow button lacks limit text. |
| Driving-feel defaults = prior behavior | **No** | ap1/ap1-1.0: Standard caps braking at -1.5 in Speed Control (`driving_prefs.py:61`). Live preap: NAPFollowDistance now PERSISTENT (`params_keys.h:135`). |
| No-pedal: calibration only demanded with pedal box | Yes | `car_specific.py:100-109` (d327494f0) |
| No-pedal following: never above driver max | Only by accident | It can't go up at all (blocker 3); no panda bound (blocker 4) |
| ~18 mph floor, cannot brake/stop | Yes | `stalk_acc.py:31`; no brake message in TX list |
| Installer debug shows steps + logs | Yes, with caveats | Merged pipes; no rotation on ap1 |
| ap1-1.0 pins exist, real Jack port | Yes | bf1072fd5 on teslaopen/opendbc, JackStromberg commits 06d1520/84661f3/cdbf504 kept; panda 2ac5253dd |
| ap1-1.0 AEB default ON, Speed Control gated off | Yes | `tesla_aeb.py`; STOCK_AEB_DISABLED = 8 matches `values.py:156` |
| preap-1.0: BogPilot panda vendored (1.0 health/SPI) | Yes for vendoring; health/SPI Likely | All 203 shared files byte-identical to 304c8b36. pandad not compiled here. |
| preap-1.0: opendbc flag-32 SAFETY_TESLA + rx_all | Yes | 2925871 `tesla.h:313-316, 365`; tests pass |
| S1: recognition opt-in | Partly | Opt-in yes; CAN sanity gate and force path missing (blocker 7) |
| S1: autospeed needs brake authority | Yes | `driving_prefs.py:170-173`, `longitudinal_planner.py:79, 176` |
| S1: follow floor 1.1 s | **No** | Undone at `longitudinal_planner.py:95` (blocker 2) |
| S1: lane-offset hard-zero | Yes | `lateral_offset.py:311-316, 499` |
| Parked check "Stalk cancel disengages (incl. <600 ms)" | **No** | Blocker 1; the doc's own Open list says the window was kept |

## Tests run here (Dec 22)

- opendbc 13698d3: preap car tests 96 passed; `test_tesla_preap.py` 124 passed, 12 skipped.
- opendbc 2925871: full safety suite 3,648 passed, 1,590 skipped, 3 failed (MISRA mutation; cppcheck not set up here); `car/tesla` 99 passed. Slip factor -0.0005666 matches 1.0 VehicleModel.
- teslaopen/opendbc bf1072fd5: `test_tesla.py` + `car/tesla` 267 passed, 113 skipped.
- Not run: any openpilot-side test needing compiled params_pyx/msgq, pandad or firmware build, process replay, on-car anything.

## What I could not see

Workstream B patches (on your machine), Workstream D's parked-check script, on-device install logs.

## Addendum 04:55Z: cross-check of controlsd restart commit (preap e097cf96c, preap-1.0 4ae7fa4c0)

Heads at check (ls-remote 04:55Z): preap e097cf96c, preap-1.0 4ae7fa4c0 (= bf861bb1b docs + the same change). Read-only.

1. **Is restart_if_crash safe? Yes. It never re-engages by itself** [Likely, from code; not run on a car].
   - While controlsd is down: selfdrived raises processNotRunning (SOFT_DISABLE, `selfdrive/selfdrived/selfdrived.py:332-338`, `events.py:868-871`) and disengages within SOFT_DISABLE_TIME 3 s (`selfdrived/state.py:7`).
   - card stops sending any steering frame because carControl isn't alive (`selfdrive/car/card.py:257-260`). pandad's heartbeat reports not engaged (`selfdrive/pandad/pandad.cc:380`), so panda drops controls_allowed after its heartbeat mismatches (upstream panda behaviour; not checked in the 282fae7 tree).
   - After the restart: re-engage needs a rising edge of `cruiseState.enabled` (`selfdrive/car/car_specific.py:203-205`). The pre-AP engagement FSM in card (opendbc 13698d3 `preap/engagement.py`) still holds cruiseEnabled=True, so a lone pull does nothing. The driver must push cancel, then pull (double-pull for following). The panda's `cruise_engaged_prev` is also still true, so it likewise needs cancel→pull.
   - Gap: no alert says "push cancel, then pull to re-engage". cruiseMismatch has no alert (`events.py:449-451`). Fix: when selfdrived is disabled but the FSM says engaged for more than 1 s, reset the FSM (cancel) so the next pull is a clean edge, and show a short "Pull stalk to re-engage" alert.
   - Caveat: if controlsd crashes during startup (not a one-off mid-drive), restart_if_crash makes a crash loop about once per manager tick, and the driver still sees Process Not Running.
2. **Is lane offset the root cause? Unproven, and not the most likely** [Guessing]. `inputs_from_model` already wraps its model reads and returns None on short arrays (`selfdrive/controls/lib/lateral_offset.py:432-439`), and 26 unit tests pass.
   - Other things at e097cf96c that can throw on a pre-AP car:
     - `self.params.get("CarParams", block=True)` / `DrivingLaneOffsetCm` at init (`controlsd.py:36, 52`). If the on-device params build is older than `params_keys.h`, UnknownKeyName fires at every start, which gives a crash loop.
     - The `DrivingLaneOffsetCm` read at `controlsd.py:133`, which is outside the new try.
     - `CI.get_pid_accel_limits` → opendbc `preap/interface.py get_preap_accel_limits` (reads Params).
     - LongControl/LatControlAngle with pre-AP tuning, and the publish path.
   - Only the traceback settles it (item 4).
3. **Does the except flood the log? Yes, if the fault persists** [Certain on code]. `cloudlog.exception` runs on every 100 Hz loop with no rate limit (`controlsd.py:142-145`): about 100 tracebacks a second into swaglog, plus the CPU cost. The driver also gets no sign that Lane Position switched off.
   - Fix: log the first exception and then at most once per 10 s, count the rest, and add a one-time "Lane position off" info alert.
   - Also move the param read at line 133 inside the try.
4. **Getting the real traceback** [Likely on exact JSON spacing]. Uncaught process exceptions are logged by `system/sentry.py:31` (`cloudlog.error("crash", exc_info=...)`) with `daemon` bound to the process name (`system/manager/process.py:30-31`). Logs are JSON lines in `/data/log/swaglog.<index>` (`common/swaglog.py`, `system/hardware/hw.py:28`). On the device (SSH key set in Settings > Developer):
   ```
   cd /data/log
   grep -h '"exc_info"' swaglog.* | grep -F '"daemon": "controlsd"' | tail -n 3 | python3 -c 'import sys,json; [print(json.loads(l)["exc_info"], "\n-----") for l in sys.stdin]'
   ```
   If that prints nothing:
   ```
   grep -h 'controlsd' /data/log/swaglog.* | grep -i -E 'crash|traceback|exception|process_not_running' | tail -n 20
   tmux capture-pane -pt comma -S -3000 | grep -n -A30 Traceback | tail -n 60
   ```
   Old swaglogs may have been rotated (2,500 × 256 KB). Pull them before more drives.
5. **Spinner change** (`system/ui/spinner.py`): safe. UI only, no driving code [Certain]. One cosmetic issue [Likely, on mici's 240 px height]: `total_height` (line 58) leaves out the progress bar, and with bar + 3 lines of 40 px the third line lands at y≈235 and clips. Fix: add `PROGRESS_BAR_HEIGHT + spacing` to total_height when progress is shown, or keep 2 lines on mici.
6. Still open at preap-1.0 4ae7fa4c0: the follow-floor bug (`longitudinal_planner.py:95`, blocker 2 above) is unchanged. bf861bb1b's "robot#2" docs entry is a different checker's notes, not this hand-off. Blockers 1-8 above are not in it yet.

## Install hangs at ~74% (added 2026-12-22 07:00Z)

Symptom: comma installer sits at ~74% on preap / preap-1.0.

Findings:
- [Certain] Both branches clone cleanly from GitHub with the installer's exact command (`git clone --progress <url> -b <branch> --depth=1 --recurse-submodules`): preap e097cf96c in 13 s, preap-1.0 in 10 s from a cloud machine. Every pinned submodule commit (opendbc 140dd39 on preap, panda 282fae7, msgq, rednose, teleoprtc, tinygrad 2f55005) fetches anonymously; no credential prompt.
- [Certain] The installer (selfdrive/ui/installer/installer.cc executeGitCommand) maps "Receiving objects" to 0-91% and restarts that scale for each submodule clone. `--depth=1` does not make submodules shallow, so each submodule is cloned with full history.
- [Certain] tinygrad_repo is cloned last and is by far the largest: 131,909 objects, 126.8 MiB full history. A depth-1 fetch of the pinned commit is 1,508 objects, 9.96 MiB.
- [Likely] ~74% on screen is tinygrad's download at ~81% of its 127 MiB, stalling on slow Wi-Fi or a hotspot. The install-debug log cannot show this: it starts in launch_chffrplus.sh, after the clone.

Fix (do this on preap and preap-1.0, then ap1 / ap1-1.0 if they share the layout):
1. In .gitmodules, add `shallow = true` under `[submodule "tinygrad"]`, and under panda and opendbc (each ~9-12 MiB full). GitHub serves a pinned commit by SHA, so a shallow submodule fetch of a non-tip pin works.
2. Test: rerun the installer command above on a clean machine; confirm every submodule checks out its pinned SHA and tinygrad_repo downloads ~10 MiB instead of ~127 MiB.
3. Check that the updater (system/updated/updated.py, `git submodule update`) still works on a shallow submodule after a pin bump; if it fetches by SHA it should, verify on one update.
4. Document in the install guide: the 0-91% bar restarts per submodule, so it moving backward is normal; first install wants good Wi-Fi and up to 15-20 minutes.

## Update 2026-12-22 08:15Z: install section superseded, LFS check on preap-1.0

- The `shallow = true` advice above is superseded. preap-1.0 now vendors all submodules (99fe69b), which removes the per-submodule clone entirely. Do not re-add shallow settings.
- The 79% abort root cause in AGENT-COORDINATION.md (custom spinner_comma.png pointer, 726,167 bytes, never uploaded) matches this audit's reading: the installer bar only covers the clone, and a failing silent LFS tail aborts with no error [Likely; LFS bucket not reachable from this audit's machine].
- [Certain] preap-1.0 b0fb30c0 has 245 LFS pointers. 241 match stock commaai/openpilot master exactly. The other 4 (big_driving_tinygrad.pkl 764,648,487 B, the two big_driving_warp_*_tinygrad.pkl, driving_supercombo.onnx) all appear in commaai/openpilot history (Dec 2026 model and tinygrad commits), so they are stock objects, not custom uploads. No other custom pointer remains on preap-1.0.
- [Certain] live preap 2c52b4de still carries the custom spinner pointer (oid 23a511ea..., 726,167 B). Its .lfsconfig has `fetchexclude = *` and launch pulls only models and fonts, so this pointer is probably not an installer abort there [Likely], but the spinner image is a placeholder. Restore the upstream pointer on live preap too, and HEAD-check every pointer against the LFS host it actually uses (LinuxLover3000 GitHub LFS for live preap; not checked here, no access).
- [Certain] e66f765 (cancel echo window, driver maximum @67, panda upward bound, brake-now @68/@116, recognition gate) has NOT been independently audited yet. Treat its blocker fixes as unverified until re-audited and tested on a car.

## Audit of e66f765 and what landed after it (2026-12-22 08:40Z)

Heads (git ls-remote 08:20Z; re-check, they move):

```
teslaopen/openpilot  preap-1.0  c1d3ef9b9  (= preapone; e66f765 + b0fb30c0 + 5e3896f5c + c1d3ef9b9)
teslaopen/openpilot  preap      df8cc5338
teslaopen/openpilot  ap1        6b54f626e
teslaopen/openpilot  ap1-1.0    851609cf7  (= apone)
therotherman/opendbc preap-acc  140dd39    (live preap pin)
```

### 0. NEW TOP BLOCKER, all four branches: log.capnp does not compile, so openpilot cannot start [Certain]

The "alert once when not steering or lane setting fails" commit (preap-1.0 de0bb8316, preap 2c52b4de1, ap1 12efc7f22, ap1-1.0 ef4e4ee35) added `laneOffsetUnavailable` with ordinals capnp rejects:

| Branch | Error from the capnp compiler | Line |
|---|---|---|
| preap-1.0 c1d3ef9b9 | `ControlsState.laneOffsetUnavailable @66` duplicates the inline deprecated `personality @66` ("Duplicate ordinal number") | openpilot/cereal/log.capnp:901 vs :1015 |
| ap1 6b54f626e, ap1-1.0 851609cf7 | `EventName.laneOffsetUnavailable @115` but the last EventName is @106 ("Skipped ordinal @107"), plus the same ControlsState @66 duplicate | openpilot/cereal/log.capnp:118, :891 vs :1005 |
| preap df8cc5338 | `EventName @115` with last @105 ("Skipped ordinal @106"), plus ControlsState @66 duplicating `personalityDEPRECATED @66` | cereal/log.capnp:118, :879 vs :1019 |

- Proof: `python -c "import openpilot.cereal"` on preap-1.0 c1d3ef9b9 aborts the interpreter with `log.capnp:1014: failed: Duplicate ordinal number` (pycapnp 2.3.0). Each branch's log.capnp was loaded against its own pinned car.capnp; all four fail.
- Effect [Likely]: on device the scons cereal build fails, so the launcher stops on "Building the software failed" (preap-1.0 with the new diagnostics screen). Before the diagnostics work this looks like a stuck logo. Any device reports of a failed build or stuck logo after 07:15Z should be read with this in mind before blaming install, AGNOS or Wi-Fi.
- Fix (one line or two per branch): ControlsState `laneOffsetUnavailable @66` -> `@67` on all four; EventName `@115` -> `@106` on preap, `@107` on ap1 and ap1-1.0 (preap-1.0 keeps @115; its 108-114 exist). After the fix all four compile, and `import openpilot.cereal` works on preap-1.0 (preapBrakeNow = 116, laneOffsetUnavailable = 115). Ready-made patches: `patches-schema-fix/<branch>/0001-cereal-fix-laneOffsetUnavailable-ordinals-so-log.cap.patch`, one per branch, each against the head above.
- Prevent it: add a CI or pre-push step that runs `python -c "import openpilot.cereal"` (or `cereal` on live preap) and compiles car.capnp. The coordination doc's "always re-check ordinals" advice was applied to EventName but not to ControlsState or the older bases.

### 1. e66f765 claims, checked against the code

| Claim | Status | Evidence |
|---|---|---|
| Driver cancel honored right after engage | PARTIAL, much better | panda tesla_preap.h:454-459 and engagement.py:212-219 now ignore a cancel only within 300 ms of our own CANCEL TX (stock_cc_spoofer.py:72-78; spoof is one-shot). Remaining gaps below (1a, 1b). |
| Driver maximum captured once at engage, CarState @67 | PARTIAL | engagement.py:139-146 and 242-253; card.py:206-212 and carcontroller.py:127-131 use it. @67/@68 are free and car.capnp compiles [Certain]. Gaps 1c, 1d. |
| Panda upward bound, fail closed | PARTIAL, adds a block only, never weakens [Certain] | tesla_preap.h:441-452 latch, :550-562 TX check. Gaps 1a, 1c, 1e. |
| Brake-now alert CarState @68 -> EventName @116 | FIXED as specified, narrow trigger (1f) | stalk_acc.py:102-109, car_events.py:111-112, events.py:1084-1090. @116 is free on preap-1.0 [Certain]. |
| Recognition gate | FIXED | car_helpers.py:144-166 forces only when nothing matched, only with NAPForcePreAP, only if the 8 RX-checked messages are on bus 0 with exact lengths; recognition.py:23-32 matches tesla_preap.h:663-671 [Certain]. |
| Panda change is in what preap-1.0 builds | Yes [Likely] | panda/SConscript:4,99 takes `opendbc.INCLUDE_PATH`; pyproject.toml:175 makes opendbc the in-tree `opendbc_repo` (editable). Not built for the panda MCU here. |
| Follow floor (old blocker 2) | FIXED | longitudinal_planner.py:95 now passes `brake_authority=self._brake_authority` [Certain]. |

Gaps, worst first:

- **1a. A host that repeats CANCEL masks a held driver cancel in panda indefinitely** [Certain, test]. `CANCEL (lever 1)` is always allowed in TX and every allowed TX restarts the 300 ms window (tesla_preap.h:567-570). Test: host CANCEL every 100 ms, driver holding cancel for 3 s: controls_allowed stays true. Today's Python sends CANCEL once per request, so this needs a host bug, but panda is supposed to hold even then. Fix: a host CANCEL opens the echo window at most once per second (CANCEL TX itself stays always allowed).
- **1b. Python drops a driver cancel tap that lands inside the window** [Certain on code]. `_make_button_event` only fires on a button change (engagement.py:102-106), so a cancel inside the 300 ms window is ignored and never retried while held; the comment "a held cancel ... is honored once this short echo window passes" is true for panda only. Window opens only after our CANCEL TX (first pull of a double pull, and disengage), so the exposure is small: a fast double pull (<~400 ms apart) followed by a cancel right away. Panda will still drop controls on a held cancel and the host then sees the mismatch. Tester instruction: if a cancel right after engaging does not take, push it again and hold.
- **1c. A held down stalk (or 2nd detent) moves the driver maximum by one unit only** [Certain on code and panda test; Guessing on how far the DI walks while held]. Both engagement.py:242-253 and tesla_preap.h:462-477 count one step per lever transition. If the DI lowers the set speed further while the stalk is held, the maximum stays near the old value, and following steps back up above the speed the driver chose (panda test: held down 65 -> 55, panda then allowed 9 up-steps to 64). Fix in panda: after a real driver down move, follow the readback DOWN for 3 s, never up. Fix in Python the same way: when the 3 s driver pause ends, set `driver_max_units = min(driver_max_units, di_cruise_set_units)` if the last driver move was down. Also our own down-spoof within 300 ms of a real driver down hides the driver move (same echo test), same fix covers it.
- **1d. Single-pull engage never captures a driver maximum** [Certain on code]. `_capture_driver_max` runs only in `_handle_double_pull` (engagement.py:167-168). With double pull off, `preapDriverMaxSpeed` stays 0 and card.py / carcontroller fall back to DI_cruiseSet, i.e. the old ratchet (only slows). Safe direction; following won't recover. Panda latches on every pull, so the two disagree. Capture in the single-pull branch too.
- **1e. A readback lagging 200 ms lets two up-steps through** [Certain, test]. The TX check compares against the live readback (tesla_preap.h:553-555), with a 200 ms rate limit. Readback 64, max 65: steps at t and t+210 ms are both allowed, overshoot to 66. Python's 0.7 s up interval normally prevents it; panda should not rely on that. Fix: after an allowed +1, block the next +1 until the readback has risen above its value at that step, or 1 s passes.
- **1f. Brake-now fires only at the ~18 mph floor or with a dead readback** [Certain on code; this matches the earlier recommendation, which was too narrow]. stalk_acc.py:105-109. A lead braking hard at highway speed, with the set speed stepping down and the readback answering, gives no alert, while the car can only regen. Suggest also firing when the planner accel is well below what the car is achieving (for example accel - aEgo < -0.7 m/s² for 0.5 s) and naming the threshold as a tuneable, not a fixed new number. Tester instruction until then: following never brakes; brake yourself for any closing lead.
- **1g. Driver maximum at engage can be the old stock set speed** [Likely]. If stock cruise was ENABLED at 70 while driving 55, both Python and panda latch 70 (engagement.py:142-143, tesla_preap.h:444-447), and following may climb back to 70. That is the driver's own earlier setting, but say it in the tester notes: "engage resumes up to the cruise speed that was already set".
- **1h. DI_cruiseSet byte 6 rests on one field report** [Likely]. tesla_preap.dbc:244 (48|8) is swapped relative to upstream tesla_can.dbc:258 (32|9, 0.5), based on a tester seeing 28 shown as 14. test_di_state_layout.py:27-29 uses 28/28 and can't tell the layouts apart. Parked check can't prove it; first drive: set 40 while going 35 and confirm the comma shows 40, not 35. The panda bound depends on this byte.
- **1i. The "echo" itself is unproven** [Guessing]. Panda does not normally see its own TX in the RX hook, and the CANParser does not read returned TX frames on bus 0. If no echo exists, the 300 ms windows only ever ignore real driver input. Log one engage with a CAN dump and check for a lever 1 frame after our spoof before keeping the window.

Panda fixes 1a, 1c and 1e are written with tests in `patches-preap-panda-bound/0001-Tesla-pre-AP-safety-tighten-the-upward-bound-and-the.patch` (against preap-1.0 c1d3ef9b9). They only add blocks or shorten a suppression; CANCEL TX stays always allowed. tesla + tesla_preap safety suites: 134 passed, 53 skipped (130 before, plus 4 new tests). Python fixes 1b-1d are described above, not written.

### 2. Install and boot changes (e66f765, 5e3896f5c, c1d3ef9b9)

- Boot guard (launch_boot_guard.sh): `reboot_once` writes, syncs and reads back the mark before rebooting and never falls through (waits 120 s, then the fail screen). AGNOS update is mark-guarded per version pair; more than 3 manager-less boots in 30 minutes skips the OS update. I found no path that reboots in a loop [Likely].
- Nits: launch_chffrplus.sh:161-164 still has a bare `sudo reboot` in the staged-overlay path (not through `reboot_once`). It consumes the staged update first, so it can't loop [Likely], but it breaks the "one reboot path" rule.
- Silent hang: launch_chffrplus.sh:277-282 (manager exits non-zero after more than 300 s) waits forever with no diagnostics state. A crash mid-drive leaves a frozen or blank screen with no message. Show the failed screen there too.
- Once an OS update fails, its mark is never cleared, so that device stays on the old AGNOS for that version pair. If 1.0 needs the newer AGNOS, the build or runtime may then fail. Tell testers how to clear it (delete `/data/.agnos_reboot_once_*` over SSH) or clear the mark after a successful manager start.
- diag_state tests: 7 passed. The diagnostics screen itself was not run here (no display).

### 3. Mirrors

- Live preap df8cc5338: install/boot/diagnostics fixes are mirrored. The audit fixes are not: its opendbc pin 140dd39 still has the 600 ms cancel window (tesla_preap.h:103, :452; engagement.py:9, :191) and card.py:200 still uses DI_cruiseSet as vCruise (ratchet). Live preap old blockers 1, 3, 4 and 6 stand.
- ap1 6b54f626e and ap1-1.0 851609cf7: install/boot fixes mirrored; Standard/Firm braking cap removed (driving_prefs.py docstring and DECEL table, not re-tested here). The pre-AP items don't apply. Both have blocker 0.

### 4. Tests run here

- `opendbc/safety/tests/test_tesla_preap.py` + `test_tesla.py` at c1d3ef9b9: 130 passed, 53 skipped. With the panda patch: 134 passed, 53 skipped.
- Whole `opendbc/safety/tests` with the panda patch: 3656 passed, 1590 skipped, 3 failed. The 3 failures are MISRA tests (`misra/test_mutation.py`, including chrysler.h) and fail the same way on the unpatched base; cppcheck isn't installed here. MISRA not checked.
- `opendbc/car/tesla/preap/tests`: 112 passed (includes the new engagement, recognition and stalk_acc tests).
- `openpilot/common/tests/test_diag_state.py`: 7 passed.
- capnp: all four log.capnp files fail to compile as listed in section 0; with the schema patches all four compile.
- Not run: panda MCU build and flash, pandad, UI, the full openpilot test suite, anything on a car.

### 5. Verdict at preap-1.0 c1d3ef9b9

- **NO-GO as pushed: openpilot cannot start** (blocker 0) [Certain].
- With the schema patch applied: OK for informed-tester parked checks, then a cautious first drive (daylight, light traffic, foot covering the brake), with these warnings [Likely]:
  1. Following never brakes. Brake-now only alerts at the ~18 mph floor; brake yourself for any closing lead.
  2. Brake pedal alone may not stop steering. Cancel stalk or a firm wheel turn does.
  3. If a cancel right after engaging doesn't take, push and hold it.
  4. After lowering the set speed by holding the stalk, following may climb back toward the earlier speed. Use single taps, or cancel and re-engage.
  5. First drive: confirm the shown set speed matches the cluster at a speed different from the road speed (set 40 at 35).
  6. Engage with stock cruise already set at a higher speed: following may resume up to that speed.
- Apply the panda patch before wider testing; it closes 1a, 1c and 1e.

## Recheck of the new heads (2026-12-22 09:20Z)

Heads (git ls-remote 09:20Z):

```
teslaopen/openpilot  preap-1.0  9bda65212  (= preapone)
teslaopen/openpilot  preap      dd706676b
teslaopen/openpilot  ap1        f87925f8d
teslaopen/openpilot  ap1-1.0    687fb5f50  (= apone)
```

- **Blocker 0 fixed on all four** [Certain]. Each log.capnp compiles against its own pinned car.capnp: laneOffsetUnavailable EventName @115 (preap-1.0, preapBrakeNow @116), @106 (preap), @107 (ap1, ap1-1.0); ControlsState field present at @67. `import openpilot.cereal` works on preap-1.0 9bda65212.
- **Panda commit 7e6a2e3 matches the audit patch exactly** [Certain]: `git diff` of opendbc_repo/opendbc/safety between the patch and 7e6a2e3 is empty, and nothing under safety or car changed after it up to 9bda65212. Gaps 1a, 1c (panda side) and 1e are closed. Tests at 9bda65212: tesla + tesla_preap safety 134 passed, 53 skipped; pre-AP Python 112 passed; diag_state 8 passed.
- **Still open** (Python side, not in any commit): 1b (cancel tap inside the 300 ms window is dropped by Python), 1c Python half (driver maximum after a held down stalk), 1d (single-pull engage has no driver maximum), 1f (brake-now only at the floor), 1h (DI_cruiseSet byte 6 unproven on a car), 1i (echo unproven). Live preap still has none of the e66f765 fixes (600 ms cancel window, ratchet, no panda bound, no brake-now).
- **Install/boot commits after 7e6a2e3, skimmed** (67022f953, 37b21611f, be3069158, 9bda65212 and the mirrors):
  - lfs.py now skips only the three big_driving_* files on known devices and always pulls driving_supercombo.onnx. Correct: `chestnut_compiled()` returns False (modeld/helpers.py:41-42 on preap-1.0, ap1, ap1-1.0), so modeld always loads the small model compiled from supercombo, and the old comma 4 rule skipped the one file the build needs [Certain]. Mirrored to ap1 and ap1-1.0.
  - panda/SConscript creates board/obj before writing board/obj/version; same relative path as the existing write, so it's consistent [Likely]. Only preap-1.0 vendors panda; the other branches use a submodule.
  - The staged-update reboot now goes through reboot_once with a mark keyed to the staged update (closes the earlier nit). The >300 s manager crash path now shows a failed screen (closes the silent-hang nit).
  - modeld/SConscript prints a plain message for a placeholder model, but still runs the compile, so the build still fails in that case (with a clearer line). Fine.
  - Shell syntax (`bash -n`) of launch_chffrplus.sh and launch_boot_guard.sh and `py_compile` of the diagnostics screen pass on all four branches. Nothing found that would stop a fresh install or boot [Likely]. Not run on a device.
- **Verdict for a pre-AP car tonight** [Likely]:
  - preap-1.0 9bda65212 has the safer driving code (cancel, driver maximum, panda bound, brake-now). Its fresh install and panda firmware build/flash are new and not yet seen working on a device. Install it first and do the parked checks.
  - If it stops on a failed screen during install or build, photograph it and fall back to live preap dd706676b, which compiles and has the older, better-tested install path, with its three known warnings: cancel within 0.6 s of engage is ignored, following never speeds back up, no brake-now alert.
  - Either branch: following never brakes; the brake pedal alone may not stop steering; first drive in daylight, light traffic, foot covering the brake.
