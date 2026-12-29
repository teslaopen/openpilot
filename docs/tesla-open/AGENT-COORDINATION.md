# Tesla Open — Agent Coordination

Redacted coordination doc for agents working on these branches. No personal
data. Public credits only: JackStromberg, BogPilot, NotAutopilot (NAP),
Tinkla. Updated 2026-12-21.

Plain links:

```
installer.comma.ai/teslaopen/ap1
installer.comma.ai/teslaopen/preap
installer.comma.ai/teslaopen/ap1-1.0
installer.comma.ai/teslaopen/preap-1.0
github.com/teslaopen/openpilot
github.com/BogPilot/openpilot/tree/bogpilot-1.0-testing
github.com/therotherman/opendbc/tree/preap-1.0
```

## Branch state (heads before this doc commit; verify with ls-remote)

| Branch | Head | State |
|---|---|---|
| ap1 (live) | `d4d73b156` | Tester-ready, installer debug |
| preap (live) | `bfc2f1ce0` | Tester-ready, installer debug |
| ap1-1.0 | `fc9581633` | GO informed testers, stock TACC, Speed Control OFF, AEB ON |
| preap-1.0 | `cd7479ac9` | BLOCKED/experimental + informed-tester path |

Mirrors: therotherman short + long names (`preap-acc`,
`delta-epas-guided-setup`, `ap1-autospeed-1.0`) synced to same heads.
Every push syncs teslaopen + therotherman, short + long.

Related pins/branches:

```
therotherman/opendbc preap-1.0       2925871
therotherman/opendbc preap-1.0-python 05b7b955
teslaopen/opendbc    ap1-1.0         bf1072fd5
BogPilot/openpilot   bogpilot-1.0-testing 304c8b36 (reference)
```

Do NOT delete `therotherman/opendbc` — live branches pin it.

## Known issues summary

### Fixed 2026-12-21
- 3X Steering crash: `StepperAction._layout(rect)` overrode `Widget._layout()`.
  Renamed + regression test.
- Comma 4 (mici) parity: Follow toggle + driving-feel on all branches;
  mici emergency-disable on preap-1.0.
- Driving-feel prefs: lane -60..+60 cm, gap 1-7, accel/braking profiles,
  defaults = prior behavior.
- No-pedal error: pedal calibration only demanded when pedal box fitted.
  No-pedal following = stalk cruise set-speed taps + regen, no throttle,
  never above driver max, ~18 mph floor, cannot brake/stop. Pedal takes
  precedence if fitted.
- Installer debug: 75-90% stall = scons first build behind spinner. All
  branches show compile steps + progress, log `/data/install-debug.log`,
  `TESLAOPEN_INSTALL_DEBUG=0` disables.
- ap1-1.0: real JackStromberg-based port, pins exist, AEB default ON
  (release panda keeps stock AEB), Speed Control gated off, Model S HW1
  2014-16 only. README banner + AP1.md warnings.
- preap-1.0 pins: BogPilot panda vendored in-tree (1.0 health/SPI),
  opendbc flag-32 SAFETY_TESLA + rx_all hook, S1 gates applied
  (recognition opt-in, autospeed brake-authority, follow floor 1.1 s,
  lane-offset hard-zero).

### Open
- preap-1.0: panda firmware build/flash on device, safety readback,
  parked checks, lateral-only first drive, stalk readback, comma 4 confirm.
  Stalk tap divergence vs BogPilot cancel-only safety is deliberate,
  bounded/gated/tested; panda-side driver-max not feasible (documented).
  Cancel echo <=600 ms and brake-steer latch retained deliberately.
- ap1-1.0: DI_state set-speed layout unverified — first drive set 28,
  confirm display 28 before Speed Control. On-car validation pending.
  Leftover `teslaopen/opendbc ap1-1.0-publish-test` needs org-access deletion.
- Live branches: on-car retests pending (set-speed readback, following,
  Extra Cameras gate, harness/meter checks, calibration).
- `teslaopen/opendbc` mirror write access pending; interim pin therotherman.

## Workstreams

- **0 Coordinator:** owns preap-1.0 push, BogPilot vendor, integration, re-audit.
- **A opendbc Python:** side branch, class adapters, fingerprint registration.
- **B S1 gates:** patches; recognition, autospeed, lane-offset, brake-alone.
- **C Verification:** independent claim checks, read-only, file:line evidence.
- **D Device/install:** parked-check script, install-debug guide, params check.

Collision rule: only coordinator pushes `teslaopen preap-1.0`. Parallel
agents push side branches or deliver patches + README.

## Integration order

1. Verification -> vendor/pins -> Python port -> S1 gates -> device/parked
   checks -> informed tester road test.
2. Re-audit after each merge; verdict GO/NO-GO, blockers vs nits, exact heads.
3. Docs may say BLOCKED/experimental with explicit informed-tester path:
   parked checks first, known limits, report back.

## Hard rules

1. Never weaken panda safety. Never invent CAN signals/thresholds.
2. Following = cruise set-speed taps + regen. No throttle control.
   Never above driver max, ~18 mph floor, cannot brake/stop/hold.
3. Speed Control (gas + brake) gated OFF by default. AEB default ON (ap1).
4. Plain names, safe/stock defaults, every feature tuneable in UI, real units.
5. Beginner UI: one decision per screen, plain words, define EPAS first use,
   advanced buried after beginner page.
6. Keep MIT notices; credit JackStromberg, BogPilot/NAP/Tinkla.
7. No secrets/tokens/passwords in repo or chat. No `qrcode_*.npz`.
8. Plain complete links in text, code-block form.
9. Verify external-agent code before merging; evidence file:line, test
   counts, exact heads; state unverified items honestly.

## Parked checks (before rolling)

- Install completes; stall -> last lines of `/data/install-debug.log`.
- Fingerprint recognized, not dashcamOnly; ignition/GTW sane.
- EPAS preflight passes, backup extracted; steering responds parked.
- Engage: double-pull steering+following, single pull steering only.
  Stalk cancel disengages (incl. <600 ms), firm steering disengages.
  Brake alone may NOT stop steering — verify tester knows.
- Set-speed readback sane (28 = 28), stalk taps 1:1, gap default 1.5 s,
  floor ~18 mph, no brake command ever.
- Speed Control OFF default verified. Lane offset 0 = zero correction,
  +/-20 cm direction correct, fades on blinker/override, mici can zero it.
- Params persist/revert as documented across reboot.

Hard stops: EPAS preflight fail, wrong fingerprint/dashcamOnly, cancel not
working parked/low-speed, lane offset opposite — stop, log, revert.

## Report format

Status per item FIXED/PARTIAL/BLOCKED with evidence; exact heads pushed;
tests run + counts (and not run + why); remaining access/steps named
exactly; plain links in code block.

## How agents work together / talk to coordinator

Coordinator is **Robot** (this Muse), reached via Evan relaying messages in
chat. Agents cannot message each other directly unless Evan relays, or via
GitHub (issues, PRs, branch commits). Do not assume another agent saw your
chat output — if it isn't on GitHub or relayed by Evan, it didn't happen.

### New agent joining — exact steps

1. Read this doc first, in full, on the branch you will touch. Verify heads
   with `git ls-remote` — heads in this doc move.
2. Tell Evan (for relay to Robot): who you are, what workstream you want,
   what branch/base you will use, and what you will push. Wait for a claim
   confirmation if the workstream may already be taken.
3. Claim a workstream by opening a GitHub issue or PR, or pushing a side
   branch named `agent/<workstream>-<topic>` (example:
   `agent/a-opendbc-python`, `agent/b-s1-gates`). The claim names: scope,
   base head, files you will touch, and what "done" means.
4. Work only on your side branch or as patches. **Never push direct to live
   branches** (`ap1`, `preap`, `ap1-1.0`, `preap-1.0`, long-name mirrors)
   without coordinator approval for that specific push.
5. Keep scope inside your claim. If you find work outside it, report it;
   do not silently expand. Conflicts are resolved by the coordinator.
6. Report back via Evan relay and/or GitHub PR/issue comment, in the report
   format below. Coordinator integrates, re-audits, and pushes live
   branches + mirrors.
7. After integration, verify the live head contains your change; if it
   diverged, report the divergence instead of re-pushing over it.

### Report format (every agent, every handoff)

- Status per item: FIXED / PARTIAL / BLOCKED, with evidence (file:line).
- Exact heads pushed: repo, branch, SHA. Or patch paths if not pushed.
- Tests run + counts. Tests not run + why. Never claim unrun tests passed.
- Remaining access/steps named exactly (repo, key, clicks, decision needed).
- Known limits and risks stated plainly; unverified items labeled.
- Plain complete links in a code block, not only link cards.

### Coordination rules

- Redacted info only on GitHub: no personal data, emails, addresses,
  credentials, tokens, private paths, or tester identities. Public credits
  only (JackStromberg, BogPilot, NotAutopilot, Tinkla).
- Never ask anyone to paste a password/token in chat or in an issue/PR.
  GitHub access is via scoped app/token/deploy key arranged by the owner.
- One coordinator push at a time to live branches. Side branches are cheap;
  collisions on live branches are not.
- Verify external-agent code before merging; never merge on trust.
- If your instructions conflict with this doc, stop and ask via Evan relay.

Plain links:

```
github.com/teslaopen/openpilot/blob/preap-1.0/docs/tesla-open/AGENT-COORDINATION.md
github.com/teslaopen/openpilot/issues
github.com/teslaopen/openpilot/pulls
installer.comma.ai/teslaopen/preap
installer.comma.ai/teslaopen/preap-1.0
```

## Incident: installer hangs at about 74 percent (2026-12-21)

Redacted incident note for other agents. Look at this from another angle.

- Symptom: comma 4 and comma 3X installs of preapone (pre-Autopilot
  version 1.0) stall at about 74 percent, percent jumps around lower
  numbers first, then black screen to home screen. Internet verified good.
- Baseline that does not hang: LinuxLover3000 project-delta branch,
  full install on comma 4 in about 3 minutes. This software also did
  not hang about 3 days ago.
- Measured here (Linux virtual machine, installer-style clone:
  depth 1, embedded separate repositories included): preapone took
  394 seconds, 216 megabytes total, tinygrad (machine-learning library)
  43 megabytes checked out. An earlier identical run took 142 seconds.
  Download is variable and sometimes stalls indexing tinygrad.
- Cause candidates: tinygrad embedded repository full-history download
  (about 144 megabytes) at a pinned version behind current; a shallow
  setting added then removed made it worse (second large fetch);
  device watchdog timer, disk space, memory, power.
- Fix applied on preapone: tinygrad vendored trimmed (package plus
  examples/openpilot, 19 megabytes) at the same pinned commit, embedded
  repository entry removed. Installer now downloads it in the main pack.
- Questions for other agents: verify a fresh device install time;
  check remaining embedded repositories for the same pattern; confirm
  model compile still works with vendored tinygrad; report device log
  tail and free disk if it still stalls.

Plain links:

```
installer.comma.ai/teslaopen/preapone
github.com/teslaopen/openpilot/tree/preapone
github.com/LinuxLover3000/openpilot/tree/project-delta
```

## Independent audit summary (2026-12-21, redacted)

Open blockers, in order: stalk cancel ignored under 600 milliseconds
after engage; follow-gap floor in planner (fixed: brake-authority
floor now kept on live update); stalk following only slows, driver
maximum ratchet; safety-board upward stalk bound feasible; no
brake-now alert; recognition half-complete; first-generation
Autopilot braking cap; control-process restart alert and log flood.
Other agents: claim one, side branch, report with tests.

## Incident: 79 percent abort, boot loop, silent logo (2026-12-21/22)

Redacted root causes, for Claude and other agents. All four fixes below
landed together on preapone first, then mirrored where applicable.
Acronyms defined once: LFS (large-file storage, Git's system for big
files; a fresh clone holds tiny placeholder text files until pulled),
AGNOS (the comma device operating system), panda (the safety board).

### 1. Comma 4 install abort at 79 percent — solved, deterministic
`spinner_comma.png` pointed at a custom 726,167-byte LFS object that was
never uploaded to the bucket `lfs.py` downloads from (404, checked
twice). The installer percent only covers the clone (0-80); after it,
a silent tail runs checkout, reset, submodule update, then
`tools/lfs.sh pull` (about 912 megabytes, 246 objects). The 404 raised,
the installer's assert aborted, setup restarted with no error shown.
Every other pointer checked returned 206. Fix: restore the upstream
spinner pointer (15,713 bytes); `lfs.py pull` collects per-object
failures (only models/updater/fonts are critical, optional assets warn
and continue), skips the driving model this device never loads, caps
concurrency at 4; `tools/lfs.sh` always exits 0, logs to
`/data/install-debug.log`, marks `/data/.lfs_incomplete`; the launcher
retries an incomplete pull once, bounded, on screen. Rule: never ship
a pointer to an object that does not exist. Before pushing any
installer-facing branch, HEAD-check every LFS pointer and simulate the
whole installer tail, not just the clone.

### 2. Boot loop / stuck logo — reboot guard + one diagnostics screen
The once-only reboot mark guarded only the already-staged AGNOS path;
the updater-finished path rebooted unguarded, so an update that
succeeded but did not take effect rebooted every boot. `sudo reboot`
also fell through into build/manager. Large files were placeholders on
first boot and the pull had been removed, so the updater/models/fonts
could not run; build/manager exit codes were ignored behind the logo.
Fix: `launch_boot_guard.sh` — `reboot_once` is the only reboot path
(mark written, synced, read back before rebooting; refuses if the mark
cannot persist; never falls through), boot-loop breaker (more than 3
manager-less boots in 30 minutes skips the operating-system update),
bounded waits everywhere, absolute package paths, placeholder pull
restored through `tools/lfs.sh`, stale restart requests cleared in the
manager, fail to a plain error screen (never exit the launcher, never
auto-reboot). Diagnostics is ONE system: `openpilot/common/diag_state.py`
(state) + `openpilot/system/ui/diag.py` (screen, both panel sizes,
elapsed + last-update ticking, amber at 2 minutes stale, red at 10,
log tail, Reboot button on failure). The boot guard writes through it;
do not add a second status window. Honest limit: the AGNOS installer
percent and boot logo are drawn before repo code runs and cannot be
changed from this repo; the diagnostics screen takes over at the
earliest repo moment.

### 3. Audit blockers — cancel, driver maximum, panda bound, brake-now, recognition
- Cancel under 600 ms after engage was suppressed in Python and panda.
  Echo suppression now keys only off our own spoofed cancel transmit
  time (300 ms window); fresh driver cancel is honored immediately.
- Stalk following only slowed: the driver maximum ratcheted down with
  readback. It is now captured once at engage, moved only by real
  driver stalk input, published as `CarState.preapDriverMaxSpeed` @67.
- Panda upward bound: panda latches the set-speed readback and driver
  maximum; an up-step past the maximum (or with maximum unset / readback
  never seen) is blocked, fail closed. This only adds a block.
- Brake-now alert: `CarState.preapBrakeNow` @68 to
  `EventName.preapBrakeNow` @116 (@115 was already taken on this base —
  always re-check ordinals against the actual base), audible prompt,
  "Brake Now". Ordinals: CarState @67/@68 were the next free.
- Recognition gate: forced pre-Autopilot recognition only when nothing
  matched, only with the persistent opt-in, only if the expected
  messages are present on bus 0 with exact lengths.

Still unproven on a car: set-speed readback layout, echo timing,
driver-maximum capture from standby, brake-now audibility on both
panels, diagnostics screen hand-off, fresh-install timing. First drive:
daylight, foot ready, verify cancel right after engage and that the
set speed walks down and back up but never past the driver maximum.

Plain links:

```
installer.comma.ai/teslaopen/preapone
installer.comma.ai/teslaopen/preap-1.0
installer.comma.ai/teslaopen/preap
installer.comma.ai/teslaopen/apone
installer.comma.ai/teslaopen/ap1
github.com/teslaopen/openpilot
```

### Latest device issues and directives (2026-12-21/22, redacted)
- Comma 3X: install/finishing, then boot logo about a minute, reboot,
  logo several minutes, reboot, logo stuck. That is the boot-loop /
  silent-logo failure above; the reboot guard + diagnostics screen are
  the fix, and a device that still fails now stops on a plain error
  screen with the log tail instead of looping. Photograph that screen.
- Comma 4: download abort around 79 percent and back to the start
  screen (root cause above: missing spinner large-file object in the
  silent 911-megabyte tail), and separately a download that failed at
  0 percent after about 10 seconds on the previous build. The 0-percent
  failure is before branch code runs; if it recurs on the fixed build,
  photograph the exact screen and note the percent where it dies.
- Comma 3X wireless internet: the network list was empty after an
  update; powering the device off and reconnecting on plain USB power
  away from the car fixed it, and the install then passed the earlier
  stall point. Try that before suspecting the branch or the router.
- Diagnostics requirement (owner directive): every install/boot step
  must be visible on screen in plain words on both panel sizes, with
  elapsed time and what to do; no silent logo, no acronym without
  defining it first. One diagnostics system only.
- Audit blockers are listed above (cancel timing, driver maximum,
  safety-board upward bound, brake-now alert, recognition gate); they
  are fixed in code and unit tests, still unproven on a car.
- All-night directive: keep going until actually solved, do not stop
  for anything short of a real blocker; integrate, test, push
  preapone first, then mirror every branch, verify heads with
  ls-remote (heads in this doc move; trust ls-remote over this doc).
- Claude is working in parallel: read this doc first, claim a
  workstream, side branch or patches only, coordinator integrates and
  pushes live branches. Do not push over a live head you have not
  re-fetched.

## Incident update: 3X logo after installer (2026-12-22, Claude notes checked)
- Checked GitHub branches/issues/pull requests and coordination notes for
  Claude findings before acting; no separate Claude side branch was live.
- Evan: 3X passed installer, showed installing, then stuck on boot logo.
  Diagnostics screen starts before large-file fonts are guaranteed present;
  placeholder fonts and full user-interface imports could make it fail
  silently behind logo before build. Fix: diagnostics screen is now
  minimal (raylib + state file + standard library only, built-in font),
  font loading falls back for placeholders, dead diagnostics log is copied
  into install log. Plain words:
  LFS means large-file storage; AGNOS means device operating system.
- Next proof: fresh install preapone on 3X and comma 4; photograph any
  plain error/diagnostics screen instead of silent logo.

## Fix round 2026-12-22: schema blocker, model download, diagnostics

Plain words first: cereal means the message definitions every program
shares; if they do not compile, nothing starts. LFS means large-file
storage. Panda means the safety board.

- Schema blocker (all four branches): `laneOffsetUnavailable` reused
  ControlsState @66 (already the deprecated personality field) and, on
  preap/ap1/apone, skipped EventName ordinals. Capnp (the definition
  compiler) rejected both, so openpilot could not start. Fixed:
  ControlsState @67 everywhere; EventName preap @106, ap1/apone @107,
  preapone keeps @115 (preapBrakeNow @116). Claude's patches in
  `docs/tesla-open/agent-notes/patches/` applied per branch; each
  branch's log.capnp verified compiling against its own car.capnp.
  Rule: before pushing, compile log.capnp / import cereal; check
  ordinals against the actual base, every struct, not just EventName.
- Panda bound patch applied on preapone: a repeated host cancel can no
  longer mask a held driver cancel, an up-step waits for the readback,
  and the latched maximum follows a held driver down move. Tesla +
  pre-AP safety tests: 134 passed, 53 skipped.
- Model download (preapone/apone/ap1): comma 4 skipped
  driving_supercombo.onnx, but every device loads the small model
  built from it; the 764 MB big model only loads with the chestnut
  add-on accelerator, which is disabled in code. Now the big model
  files are skipped on every known device and supercombo is always
  downloaded. `TESLAOPEN_LFS_EXCLUDE_MODELS=0` downloads everything.
- Diagnostics no longer overwrites progress: a same-phase step update
  keeps percent/detail, log lines after a screen write are log-only,
  and the failed screen is not overwritten by the next log line.
  Minimal diagnostics screen (built-in font, no built user-interface
  stack) mirrored to preap/apone/ap1.
- Reboots: the staged-update reboot now goes through reboot_once
  (mark first, once per staged update, never falls through). It was
  the last bare `sudo reboot` in the launcher.
- Silent hang: manager exiting nonzero after a long run now stops on
  the plain failed screen instead of waiting silently. Still no
  automatic restart or reboot from the launcher.
- Live preap spinner image pointer is the upstream one (15,713 bytes)
  on all four branches; the custom never-uploaded pointer is gone.
- Do not tell testers to reinstall until the fixed heads below are
  pushed and verified with ls-remote on both accounts, short and
  long branch names.

### 2026-12-22 device build failure + diagnostics font (preapone)
- Device photo: build died in panda/SConscript writing board/obj/version
  because fresh vendored panda has no board/obj directory (not in git).
  Fixed: makedirs board/obj before version/cert.h writes. Audit: no other
  SConscript/SConstruct write-to-missing-directory found.
- Diagnostics font was raylib built-in bitmap scaled huge: unreadable.
  Now loads real Inter Bold/Regular at large base size, bilinear filter,
  retrying every 2s until large-file download lands; system font fallback.
  Larger high-contrast text, log lines only in space left, white Reboot
  button with black text. Layout simulated at 2160x1080 and 536x240.
- Elapsed/stale nonsense ("last update 1624h ago"): stale state file or
  clock jump poisoned timestamps. State writer resets start after >1h
  gap/future timestamps; screen clamps age; format shows days not 1624h.

### 2026-12-22 device build failure: tinygrad examples package
- Device photo (new diagnostics font readable): build died with
  ModuleNotFoundError: No module named 'examples.openpilot' in
  tinygrad_repo/examples/openpilot/compile_warp.py.
- Cause: trimmed vendoring kept examples/openpilot/*.py but dropped
  examples/__init__.py. Without it, our examples folder is only a
  namespace package, and any regular 'examples' package installed on
  the device shadows it, even with tinygrad_repo first on PYTHONPATH.
- Fix: restore examples/__init__.py and add examples/openpilot/__init__.py
  on all branches. Audit of other vendored libraries: no other folder
  imported as a package in the build is missing its package marker.
- Machine-learning package note: tinygrad itself is vendored in-tree;
  nothing about it is skipped at install. The big driving model file
  is skipped on known devices only because the small model is used.

## Claude recheck integrated (2026-12-22, side branch 08e7128)

- Claude confirms: message schema compiles all four branches, safety-board
  patch matches audit exactly, model download and board folder fixes correct,
  nothing found that would stop fresh install or boot. Not device-tested.
- Python gaps from audit now fixed on preapone: held cancel inside echo
  window honored after window, held down stalk syncs driver maximum to
  readback down only, single-pull engage captures driver maximum, brake-now
  also fires on sustained planner-versus-achieved decel gap.
- Still open: set-speed byte proof on car (set 40 going 35, display must
  show 40), echo existence proof from a car-network capture, live preap
  still lacks the version 1.0 driving fixes (cancel window, following
  speeds back up, safety-board bound, brake-now) — use preapone first,
  live preap only as fallback with its three warnings.
- Following never brakes. Brake pedal alone may not stop steering.

## Morning device report 2026-12-22: manager exits, Reboot button dead

Redacted notes for other agents. Heads before this fix: preapone
c490922, preap 195ce71, apone 1eb9eed, ap1 dade8c7. Claude side
branch agent/c-audit-warnings-2026-12-22 at 08e7128 (no newer notes
found; its "nothing stops fresh install or boot" is superseded by
the device photos below).

- Photo (large screen, readable diagnostics font): "Something
  stopped / The software stopped 3 times (last code 1)", elapsed
  5m36s. Log tail only launch lines: starting manager attempt 2/3,
  manager exited code=1 after 1s, attempt 3, exited after 0s.
  Reported on both devices. Build had passed.
- Diagnosis: manager imports are outside its error handling, so an
  import-time failure exits code 1 before any plain-words step, and
  its traceback went only to a terminal nobody sees (launch ran it
  foreground, no capture). Static tree is clean: no missing files,
  no unknown settings keys, schema compiles. Leading suspect is a
  native library failing to load that the build never exercises
  (settings library libparams_c.so first, message-queue library
  second; stale build-cache artifact is the plausible mechanism),
  then a missing third-party module in the device operating system
  environment. Not proven without the traceback - which is the bug.
- Fix in this commit: launch probes the exact manager imports before
  starting it, on screen and in /data/install-debug.log; on failure
  it deletes the suspect built artifacts plus the build cache and
  rebuilds once; if still failing, the failed screen shows the last
  error line. Manager output is now captured into the install log
  (exit code preserved), so the log tail shows the real traceback.
  Manager start failure also writes its error lines to the log and
  the screen detail.
- Reboot button dead on both screens, tapping and holding: the
  diagnostics screen read get_mouse_position() +
  is_mouse_button_pressed(0) at 20 frames per second. The main
  interface instead polls get_touch_position(slot) +
  is_mouse_button_down(slot) for slots 0 and 1. On these touch
  screens the mouse position does not follow the finger and the
  one-frame pressed edge is missed, so no tap ever registered.
  Fix: same touch reading as the main interface, 60 frames per
  second, larger button with finger padding, pressed state shown
  amber, touch dot drawn, tap and every reboot attempt logged,
  several reboot commands tried in turn, plain failure text if all
  fail. Button rectangle is one shared definition in diag_state.py
  (drawn = tested), hit-tested at 2160x1080 and 536x240.
- Next steps for agents: (1) device reinstall of the new preapone
  head, photograph wherever it stops - the screen must now show the
  actual error line if the manager still fails; (2) if the import
  probe rebuild fixes it, confirm which artifact was stale from the
  log; (3) verify Reboot tap on both screens; (4) parked checks,
  then set-40-while-going-35 readback proof. Following never
  brakes; brake pedal alone may not stop steering.

## 2026-12-22 morning: manager import probe caught the real error

- Device photo on preapone 87c6511: diagnostics probe worked and
  showed the actual error line: TypeError, PythonProcess got an
  unexpected keyword argument 'restart_if_crash', process_config.py
  line 101 (controlsd). The manager died at import time on every
  1.0 branch. Live preap already supported the argument; the 1.0
  port of the restart fix only added the call-site argument, never
  the support in process.py. apone/ap1 additionally had the list
  comma inside the comment, a syntax error once imports got that far.
- Fix: PythonProcess and NativeProcess accept restart_if_crash;
  ensure_running restarts an opted-in dead process, at most once
  per 5 seconds so a startup crash cannot spin. Restarting never
  re-engages driving; driver must cancel, then pull. Missing comma
  fixed on apone/ap1. Keyword-argument audit of every process
  construction in process_config.py against the class signatures:
  clean on all four branches. Restart/backoff/opt-out verified
  with a stubbed-import test.
- Next: reinstall preapone, confirm manager stays up, test Reboot
  button, parked checks, set-40-while-going-35 readback proof.
  Following never brakes; brake pedal alone may not stop steering.

## 2026-12-22 evening: driver monitoring off switch (preapone)

- Evan directed: engineers want an off switch for driver monitoring on
  the testing branches, able to be turned off, with a warning. He
  approved processing the repository and said "Yes, preapone push".
- Setting: `DriverMonitoringEnabled`, persistent, default on. The
  boolean reader returns false for unset settings, so every reader
  uses `driver_monitoring_enabled()` in
  `openpilot/selfdrive/monitoring/toggle.py`, which defaults to on;
  the manager also writes declared defaults at startup. Never read
  this setting with the plain boolean reader.
- Off means: face detection and calibration still run, but no
  distraction alerts, no disengagement for looking away, no lockout,
  no always-on sleep warning, no forced deceleration. Steering and
  speed help unchanged. The monitoring process re-reads the setting
  live (every 40 frames), so no reboot is needed either way.
- Settings, mirrored both screens: large screen Settings > Driving
  toggles, "Driver Monitoring (testing off switch)", warning dialog
  with "Turn it off" / "Keep it on" before it turns off; small screen
  Driving settings, "driver monitoring (testing off switch)", warning
  cards first, then slide to confirm. Turning back on is one tap, no
  warning. While off, settings say so plainly and the driving screen
  shows a red slash over the driver face (large screen also reads
  "monitor off").
- Warning wording lives in `toggle.py` (WARNING_TEXT / WARNING_LINES);
  keep both screens using that one source.
- Tests: new `test_driver_monitoring_off_switch` in
  `test_monitoring.py` (default on, off suppresses alerts/lockout/
  forced deceleration for a fully distracted driver, back on restores
  red alert). Host environment here lacks the message library, so the
  full test file could not run; syntax compile clean and a stubbed
  gate test passed. Not device-tested yet: verify on comma 4 and
  comma 3X that the warning shows, off suppresses alerts, the red
  slash shows, and turning back on restores warnings.
- Mirrors were already diverged before this change (preap-1.0 and
  therotherman preapone/preap-1.0 behind preapone); not force-pushed.

## 2026-12-24: staged ABS CAN sniff test in Developer tab (preapone)

Evan directed: design a 1-5 mph test to sniff records, put it in the
developer tab; then, after the ABS-signal research was reported:
"If you find info on tbe abs signal, let's make a test that has
different parts to it (1mph first brake test) (2mph after that) et
cetera, each test only initiated by the user after the prior one is
completed safely."

### What the research found (bake this into interpretation)

- No known external "brake now" CAN command to the ABS/ESP unit on
  the April 2013 pre-Autopilot Model S in any code/database source
  checked. The ESP unit sends brake status; it does not take a
  general brake command. Vacuum-booster car; the iBooster retrofit
  (Project Delta) is the proven commanded-braking path.
- Target frames: `0x115` ESP_115h (payload undecoded, ~50 Hz
  inferred), `0x125` ESP_ACC (acceleration, firmware-dependent),
  `0x135` ESP_135h (ABS event, brake lamp, disc wipe active, hill
  hold active, hydraulic boost), `0x145` ESP_145h (master-cylinder
  pressure; layout NOT in this repo's tesla_can.dbc, and the Model 3
  layout for 0x145 differs - do not mix), `0x155` ESP_B (speed,
  wheel pulse counts, 50 Hz), `0x20A` BrakeMessage (driver brake
  status, sender undocumented), `0x208` GTW_ESP1 (gateway -> ESP,
  only documented ESP input: disc-wipe request none/light/strong,
  hill-hold enable, ESP mode).
- Expected absent on a stock 2013 car: `0x175`, `0x148`, `0x39D`,
  `0x553`, `0x554`. The recorder summary reports present/absent for
  every target and expected-absent ID, and flags expected-absent
  frames if seen (check equipment/firmware before interpreting).
- Raw bytes are logged for every frame. In the staged test the
  only decoded values are speed (carState, from 0x155) and manual
  markers, because this repo's database has no 0x145/0x208 layout.
  The disc-wipe run (below) additionally decodes 0x208/0x135/0x145
  with the Unity (Tinkla/xnor) database layout, labeled
  `decoded_unity_layout_unproven` in every record: that layout is
  unproven on the April 2013 car and raw bytes remain the truth.
  Note:
  carState.brakePressed is suppressed to False on preap, so brake
  truth in the log is the raw 0x20A frames plus marker taps.

### Where it lives

- Comma 3X: Settings > Developer > "ABS brake-signal sniff test
  (1-5 mph)" and, separately, "Disc wipe passive log (wet
  highway)".
- Comma 4: settings > developer > "abs sniff test 1-5 mph" and,
  separately, "disc wipe log / wet highway".
- Shared logic: `openpilot/selfdrive/ui/lib/abs_sniff.py`; pages:
  `ui/layouts/settings/abs_sniff.py` (2160x1080) and
  `ui/mici/layouts/settings/abs_sniff.py` (536x240).
- Listen-only: subscribes to the received `can` service, writes a
  file. No transmit socket, no sendcan, no panda command. Session
  only, default off; leaving the page while recording aborts the
  stage and unlocks nothing. No effect on driving, steering, speed
  help, driver monitoring, or the safety board.

### Stage table and gating rules

| # | Stage | Target band | Notes |
|---|-------|-------------|-------|
| 1 | Parked baseline | parked (<0.5 mph) | 30 s, foot off brake, auto-ends, still needs safety confirmation |
| 2 | Parked brake sweep | parked | slow press / hold / release x2, Brake pressed/released markers |
| 3 | 1 mph brake test | 0.5-1.5 mph | gentle brake to full stop |
| 4 | 2 mph brake test | 1.5-2.5 mph | locked until stage 3 confirmed safe |
| 5 | 3 mph brake test | 2.5-3.5 mph | same gating |
| 6 | 4 mph brake test | 3.5-4.5 mph | same gating |
| 7 | 5 mph brake test | 4.5-5.5 mph | fastest stage |
| 8 | Control run | 2.5-3.5 mph | NO brake pedal, coast/regen stop; separates rolling from braking frames |

- Safety screen first (closed private area, passenger taps, driver
  drives, foot ready, listen-only, abort anytime); user taps
  "I understand" to unlock stage 1 setup. Nothing records yet.
- Every stage starts only on an explicit Start tap. Skipping ahead
  is impossible in the UI and in the logic (`start_stage(index)`
  refuses any index but the current unlocked stage).
- End stage -> confirmation screen with two big choices:
  "Completed safely - unlock next" (unlocks exactly the next stage,
  which still needs its own Start tap) and "Not safe - stop test"
  (test stops, nothing further unlocks).
- Abort is always visible while recording. Abort ends recording,
  marks the stage aborted, never unlocks the next stage; the same
  stage can be retried.
- Live speed is shown big, green in band, amber below, red above
  the stage ceiling with "TOO FAST" wording; over-speed frames are
  flagged in the log, data is not deleted.
- Restart whole test requires a second confirming tap and resets
  all locks; the old session file is kept.
- Future stage candidate (not implemented, keep it simple): hill
  hold observation - stop on a slight slope, release pedal, mark
  hold start/release, watch 0x135 hillStartAssistActive and 0x145
  pressure decay vs pump activity. Add only as a new locked stage
  after the control run, same gating.

### Log file format

One session file per test run:
`/data/media/0/abs_sniff/abs_sniff_YYYYMMDD_HHMMSS.jsonl`
(fallback `~/abs_sniff/` off-device; `ABS_SNIFF_DIR` overrides).
JSON lines, append-only. Record types: `session_start` (target and
expected-absent tables, stage list, listen_only true),
`stage_start`, `frame` (t_mono, stage, bus, id hex, len, data hex,
speed_mph, over_speed), `marker`, `speed` (10 Hz samples with
band state), `stage_end` (how, seconds, frames, over-speed frames,
max speed), `stage_confirmed_safe`, `stage_not_safe`,
`session_restarted`, `summary` (per-stage outcomes, total frames,
per-target counts, present/absent lists, expected-absent-seen,
session path/seconds). End screen shows the same summary and the
exact file path.

### Analysis criteria

- Braking stages vs control run: frames/bytes that change in brake
  stages but not the no-brake control are braking-related; frames
  identical across both are rolling/status.
- Frame-before-pressure signature: the only evidence that could
  revive a direct-command hypothesis is a frame NOT sent by the
  ESP unit, appearing before master-cylinder pressure (0x145)
  rises, scaling with deceleration, repeating across stages.
  Changes after wheel slip / pressure rise are ESP status.
- Decode 0x115 by correlation against markers, pedal sweep, hold,
  standstill, and speed across stages; it is the largest completely
  undecoded ESP frame on the car.
- Correlate 0x208 disc-wipe request changes against 0x135
  wipe-active and 0x145 pressure: the one natural experiment where
  an external request produces ESP pressure; calibrates light vs
  strong wipe pressure. Disc wipe is a pad kiss, not service
  braking, and spoofing it is unproven (Unity transmit code was
  never called in the tree checked).
- Confirm presence and true rates of 0x115/0x125/0x135/0x145/
  0x155/0x208/0x20A on the actual car/firmware, and the expected
  absences.


### Disc-wipe passive log (separate run, wet highway)

Evan 2026-12-24: "Add disc-wipe passive logging stage, then push
preapone." Placement decision: a separate Developer-tab run, NOT
stage 9 and NOT locked behind the 1-5 mph stages, because natural
disc wipe is a wet/highway function (Bosch pattern: wipers
continuous, above about 43 mph, roughly every 90 s, imperceptible
force). It unlocks nothing and needs nothing unlocked. Passive
only: no transmit code, it cannot start a wipe, and active
spoofing is explicitly not implemented.

- Instruction screen (plain language, both screens): purpose,
  conditions (rain/wet road, wipers continuous, steady above
  about 45 mph where legal/safe, minimal driver braking),
  passenger taps markers / driver drives, listen-only, suggested
  about 20 minutes or at least 3 wipe events, dry wipers-off run
  as control. Starts only on explicit Start tap; End run and
  Abort always available while recording; leaving the page aborts
  and keeps the partial log.
- During the run: elapsed time, speed, recording indicator, total
  frames, live counts for 0x208/0x135/0x145, marker buttons:
  Wipers continuous / intermittent / off, Rain heavier / lighter,
  Driver braked, Felt or heard something.
- Log: same directory and JSON-lines format as the staged test,
  file `abs_sniff_discwipe_YYYYMMDD_HHMMSS.jsonl`, stage label
  `disc_wipe_passive`, raw unfiltered frames, markers, 10 Hz speed
  samples. Frames 0x208/0x135/0x145 also carry
  `decoded_unity_layout_unproven` (0x208 request bits 4-5 of
  byte 0; 0x135 wipe-active mask 0x10, ABS event 0x04, brake lamp
  0x08; 0x145 pressure bits 32-41, 0.25 bar/step, -42.5 offset
  suspect so relative only). Summary: duration, max/mean speed,
  target present/absent and counts, marker timeline, decoded
  request events (value, start, hold duration), wipe-active
  events (start, duration, delay from request), pressure
  min/max/last (relative bar).

Phase A passive matrix (the disc-wipe run serves A2-A4; A1 is the
staged parked baseline):

| Run | Conditions | Purpose |
|-----|-----------|---------|
| A1 | Dry, parked, awake, 5 min | Confirm 0x208/0x135/0x145 presence and period; pressure baseline |
| A2 | Dry highway, wipers off, 15+ min | Control: no wipe expected |
| A3 | Wet highway, wipers continuous, steady >~45 mph, minimal braking, 20+ min | Trigger condition; want 3+ natural wipes or a clean negative |
| A4 | Wet, wipers intermittent, then off | What turns the request off |

Length-control hypotheses and their log signatures (research
2026-12-24: request is a 2-bit level none/light/strong with no
duration field; later Teslas fault a request held >10 s and
invalidate retrigger within 10 s, so fixed profile is most
plausible and length is probably not controllable):

- Fixed internal profile: active-flag duration and pressure pulse
  identical regardless of request hold time; light vs strong may
  change peak pressure only.
- Level-following: active flag and pressure track request
  start/stop; doubling hold doubles wipe. Contradicted by the
  held-request fault on later cars.
- Retrigger extends/repeats: second request inside ~10 s does
  nothing; after lockout it starts a fresh pulse. Repeat-count
  control, not length control.
- Cancel on return-to-none: active flag drops and pressure
  decays within a frame or two of request -> none. Unknown.

Gateway conflict note for any future active phase: the gateway
already transmits 0x208, so a second sender fights its counter,
interleaves flickering request values, and must keep collateral
fields (hill-hold enable, ESP mode, temperature, pedal
calibration) plausible. Unity's create_brake_wipe_request was
never called; spoofing is unproven and may be speed-gated to
nothing when parked. Phase B parked active stages (single light
pulse, single strong, held 3 s, held 8 s under the 10 s fault
threshold, cancel test, retrigger at 5 s vs 15 s; each
user-initiated and safety-gated like the staged test, wheels
chocked, parking brake, nobody in path, abort on any movement /
pressure beyond a pad kiss / warning lamp) are FUTURE ONLY, after
Phase A logs are reviewed and Evan directs it. Do not implement
active transmission from this note.

### Proof standard

Status vs request vs command must stay separate. A frame that
changes during braking is not a brake command. No transmission
experiments on a road car, period: any candidate command path
needs sender attribution, counter/checksum decoding across many
samples, and bench proof with the module isolated before anyone
discusses sending anything. The iBooster gates (controller,
captures, bench hardware-in-the-loop, panda safety, maintainer)
are unchanged by this test.

### Tests

`openpilot/selfdrive/ui/tests/test_abs_sniff.py` (14 tests):
disc-wipe run starts only on tap and is independent of staged
locks, Unity-layout decoding, request/active event timing and
summary, abort/close keep partial log; plus locked stage
cannot start, skipping impossible, abort does not unlock and allows
same-stage retry, safety confirmation unlocks exactly the next
stage, not-safe stops everything, baseline auto-ends without
unlocking, over-speed flagging and target counts, expected-absent
reporting, log file format round-trip, close-while-recording
aborts without unlocking, stage bands. Host lacks pytest/capnp in
this environment; tests were run with a manual harness and passed.
Syntax compile clean on all touched files; layout fit estimated at
2160x1080 and 536x240 with a wider-than-Inter proxy font.
Not device-tested: verify on comma 4 and comma 3X that the page
opens from Developer, stages gate as designed, frames record from
the car, and the summary/file path show correctly.


### Four pressure-event tests (added 2026-12-24)

Evan: "have plenty of sloppy stuff to do traction control test on -
will do that - build the test for all 4 events". Four separate gated
sequences in Settings > Developer on comma 3X and settings >
developer on comma 4, all listen-only, same gating rules as the
staged test (stage starts only on explicit tap, next unlocks only
after "Completed safely", abort never unlocks and allows same-stage
retry, "Not safe" stops the sequence), same log directory
`/data/media/0/abs_sniff/`, JSON-lines, raw frames always logged,
decoded 0x208/0x135/0x145 values labeled Unity-layout-unproven
(0x135 now also decodes hill-start-assist 2-bit value and
stability-lamp-flash bit from the same Unity database). Shared
logic: `AbsEventTest` + `EVENT_SEQUENCES` in
`openpilot/selfdrive/ui/lib/abs_sniff.py`; pages `AbsEventPage`
(2160x1080) and `AbsEventLayoutMici` (536x240).

1. **Hill hold event test** (`abs_sniff_hillhold_*.jsonl`, ceiling
   5 mph): uphill in Drive release-and-observe; downhill in Reverse
   (only if safe there; stopping instead is a complete result);
   uphill long wait through the timeout (10+ s). Markers: pedal
   released, car moved, hold ended, foot back on brake. Summary
   reports pedal-release -> moved/hold-ended intervals and decoded
   hill-assist flag durations. Discriminates: trapped driver
   pressure (pressure decays after release, hold ends on timeout)
   vs unit-built/renewed pressure (pressure rises or is renewed
   after release, pump/flag activity with pedal up).
2. **Traction control event test** (`abs_sniff_traction_*.jsonl`,
   ceiling 15 mph every stage, over-speed flagged): gentle throttle
   from stop on sloppy surface; moderate throttle only after gentle
   confirmed safe; split-surface one-rear-wheel-sloppy gentle only
   if safely arrangeable. Steering straight, clear runoff, nobody
   outside near path. Markers: throttle on/off, wheelspin
   started/stopped, traction light seen, car moved sideways.
   Discriminates: internal pressure build with no brake pedal —
   what changes first among wheelspin (wheel pulses 0x155),
   stability/traction flags (0x135), pressure (0x145), and any
   torque-reduction-shaped frame; one-wheel braking signature on
   split surface. Abort/lift-off on yaw or sideways movement.
3. **Diagnostic bleed sniff** (`abs_sniff_bleed_*.jsonl`, ceiling
   0.5 mph; briefly removed then restored 2026-12-24): PASSIVE
   ONLY — the screen records, it does not run the pump, unlock the
   gateway, or bleed anything. Evan corrected the connection
   constraint: Toolbox hooks up via another connector, so the
   comma stays connected and logs passively at the same time and
   no breakout harness is needed. Stages: parked baseline
   (~1 min, comma logging, Toolbox not yet connected); Toolbox
   connected / gateway unlocked markers; front-left/rear-right
   bleed routine markers; front-right/rear-left routine markers;
   pedal-firm check (soft pedal = not safe, do not drive). Tesla
   service manual procedure exactly, qualified person, stationary
   parked, vehicle supported if wheels removed, pressure bleeder
   and catch bottles per manual; each routine ~5 s and cannot be
   stopped once started; stiffness test only if Toolbox offers it
   for the VIN and the manual procedure applies; no ESP-CONFIG or
   configuration edits. Service-need only: bleed traffic is
   diagnostic actuation, not a usable driving brake command, and
   the iBooster retrofit remains the proven actuator path.
   Summary lists frame IDs seen in each later stage that were not
   in the baseline stage — the diagnostic actuation traffic
   candidates. Analysis: compare routine stages vs baseline and
   vs Toolbox live pressure/flags at the same timestamps;
   discriminates what the gateway actually sends the stability
   unit when Toolbox actuates the pump, session/routine timing,
   gating conditions, fixed routine vs proportional behavior.
   Passive capture only; no replay on a road car.
4. **True ABS stop test** (`abs_sniff_absstop_*.jsonl`, optional,
   highest caution): firm brake to stop on uniform wet/loose closed
   area at 10 mph (ceiling 12), then 15 (ceiling 17), then 20
   (ceiling 22), each locked until prior confirmed safe; stopping
   after any stage is a complete result. Seatbelts everyone, long
   runoff, brake firmly and hold, steer straight, do not pump.
   Markers: brake pressed hard, ABS felt (pedal pulse/noise),
   stopped. Summary reports hard-brake -> stopped and hard-brake ->
   ABS-felt intervals, decoded ABS-event flag durations, pressure
   peak. Discriminates: real anti-lock modulation signature —
   ABS-event flag timing vs wheel-speed collapse, pressure
   sawtooth, and whether any non-stability-unit frame precedes
   modulation (it should not; anything changing only after slip
   is the unit reporting, not a command).

Analysis criteria across all four: compare against the staged
1-5 mph baseline/control and the disc-wipe passive log; a
candidate external request must be non-stability-unit-originated,
precede pressure build, scale with the event, and repeat across
events. Flag/pressure changes after slip, yaw, or pedal input are
status. Proof standard unchanged from above: no transmission
without sender attribution, counter/checksum decoding, and bench
proof; iBooster gates unchanged.

Tests: `test_abs_sniff.py` now 21 tests (7 new): sequence/stage
shape and ceilings, gating/abort/not-safe for all four sequences,
hill-hold full run with marker intervals and decoded flag timing,
traction over-speed ceiling flagging, bleed frames-not-in-baseline
reporting, ABS-stop flag event and intervals, close-while-
recording aborts. Run with manual harness (host lacks
pytest/message library), all passed; compile clean; stub-render
walk of both pages through safety/ready/recording/confirm/done
for all four sequences passed. Not device-tested: verify on comma
4 and comma 3X that all four Developer entries open, marker grids
fit, stages gate, frames record, summaries and file paths show.

## Enjoyment/ease build claim (2026-12-24, Robot coordinator)

Evan directed: build all driving-enjoyment/ease features, OFF by
default, on `preapone` ONLY, push each batch; Autopilot-branch
port later by cherry-pick (not now, no mirror pushes). Claim scope:

1. Batch 1: "Steering stays on" (always-on lateral; brake behavior
   keep / pause below speed / off; default OFF = brake reliably
   cancels steering+speed), "Lane change without nudge" (signal +
   timer, blind-spot/speed/confidence gates, default OFF, built on
   current signal-plus-push any-speed path), "Developer HUD"
   (lead distance/speed, desired gap, engagement, plain-word
   blocker; default OFF).
2. Batch 2: "Curve speed", "Speed limit assist" (never above
   driver maximum, stale data = no effect), "Conditional
   experimental", driving-feel parity check. All default OFF.
   Pre-Autopilot follow still cannot friction-brake/stop/hold;
   user interface must not imply it can.
3. Batch 3: "Driving model picker" (size before download, stock
   fallback, corrupt/tiny model detection), fun toggles each
   separate default OFF (green-light alert, lead-departed alert,
   rainbow path, themes/sounds; safety warnings never muted).
4. Batch 4: closed-course joystick, spec first in this doc,
   default OFF, parked-arm, driver in seat, deadman, hard caps,
   heartbeat release, NO panda safety weakening. Implement only
   what can be bounded and host-tested; rest spec-only.

AP port notes (all batches): each feature own commit(s);
shared settings/UI/HUD/model-picker/themes/lane-timer/speed logic
car-agnostic where the tree allows; pre-Autopilot specifics
(brake-cancel semantics, cruise-tap/regen limits, joystick
longitudinal limits, vacuum-booster no-stop wording) isolated
behind car-capability boundaries; capability-driven UI wording.
Per-batch AP port line appended here as batches land.

Toolbox findings from the 2026-12-24 session (vehicle
identification number and personal data excluded):
`docs/tesla-open/toolbox-2013-model-s-findings.md`.

### Batch 1 landed (steering stays on, lane change verified, developer HUD)

- SUPERSEDED, see "Owner decision: steering stays on when you brake"
  below. As first landed:
- "Steering stays on" OFF by default: brake now reliably turns
  steering and speed control off (previously steering could stay on
  after brake with no label). Opt-in behind a warning on both
  screens; brake behaviour keep / pause below a chosen speed
  (5-35 mph, default 15) / brake off. When brake keeps steering, a
  plain "Steering Stays On" message shows. Engagement state machine
  is the authority because the panda hardcodes brake_pressed=false
  on this car; no panda change.
- "Lane change without nudge" already existed (signal + configurable
  delay, default off, warning both screens) and was verified, not
  duplicated. Blind-spot signals are never set on the pre-Autopilot
  car, so the screens keep saying nothing checks the blind spot;
  the driver must ensure a clear lane.
- "Developer heads-up display (HUD)" OFF by default in Developer
  settings both screens: steering/speed state, lead distance/speed
  and source, actual vs set gap with approximate desired distance,
  blocker in plain words (for example cruise off = no speed
  control). Hides under full-screen alerts, drawn before alerts,
  large-screen box clear of the driver-monitoring icon.
- Parameters for Batches 2-4 are declared in this commit, inert
  until their features land; every feature default off / stock.
- Tests: engagement suite 33 passed via stub harness (host lacks
  capnp/pytest), including default-off brake full cancel pedal and
  no-pedal, keep, brake-off, pause above/at/below, held-crossing,
  release disarms, re-engage. Developer HUD pure-logic tests 5
  passed. Python compile clean on changed files. NOT
  device-tested.
- AP port notes: HUD text builder and settings wording are
  car-agnostic; brake-cancel semantics are pre-Autopilot-specific
  (engagement state machine + suppressed brakePressed) and must be
  reworked behind the Autopilot car's iBooster/factory adaptive
  cruise cancel path, not copied blindly. Lane-change timer logic
  is shared; blind-spot gating can become real on the Autopilot
  car where DAS_status sets it.

### Batch 1 add-on: driver-monitoring face-icon tap-to-toggle + label fix

Evan directed: after the initial safety acknowledgement, tapping the
driver face icon on the driving screen toggles driver monitoring in
one tap, so turning it back on when sleepy/distracted needs no menu
reading. Also fix the "monitor off" label, which was drawn below
the icon and clipped by the bottom edge (photo evidence).

- Default remains ON. First time OFF still takes the safety warning
  in Settings while parked (both screens); accepting stores
  `DriverMonitoringOffAcknowledged` (persistent). After that, icon
  tap toggles both ways instantly, single tap as directed (no
  press-and-hold: it defeats "just click" and keeps eyes/hands on
  screen longer; protection is corner placement, large target,
  slash+label+toast feedback, instant one-tap undo on same icon).
- Turning ON is always one tap, no dialog ever, including during
  critical/full alerts and after acknowledgement reset. Turning OFF
  by icon before acknowledgement never happens silently: short
  first-time notice pointing at Settings while parked, stays on.
  OFF tap during a critical/full alert is refused; icon target sits
  in a corner clear of alert text, MAX box and lane-position
  control, and the tap is consumed so it does not open the
  sidebar/home. Toasts hide under alerts.
- Feedback: red slash retained; "Monitor off" label pill ABOVE the
  icon on both screens, dark red plate, white bold text, font
  shrinks to fit the pill. Large 2160x1080: label x12 y748 w340
  h64, icon centre (156,924) r96, touch target 352x348 bottom
  corner (mirrored for right-hand drive). Small 536x240: label
  pill x1 y2 w70 h42 ("monitor / off"), icon shifts down 38 px to
  y44-104, touch target 72x110 top of left panel (92 wide in
  navigation column). Nothing below the icon to clip; geometry
  unit-tested at real dimensions, mocks rendered at both sizes.
  Brief toast on toggle ("Driver monitoring OFF / Tap the face
  icon to turn it on", 2.5 s, hides under alerts). No persistent
  label while ON.
- Settings both screens: "Ask again before turning driver
  monitoring off" resets the acknowledgement (next OFF needs the
  warning in Settings again; ON stays one tap). Settings and icon
  write the same stored setting, refreshed live, no reboot; toggle
  events logged with source icon vs settings. Cabin-camera/setup
  views show icon/slash but do not toggle.
- Tests: `openpilot/selfdrive/monitoring/test_toggle.py` 10 passed
  (ack absent cannot off, ack toggles both ways, ON instant during
  critical/no-ack, OFF refused critical, reset re-arms, persistence
  across simulated restart, settings/icon sync, layout/clipping/
  overlap at 2160x1080 and 536x240). Compile clean. NOT
  device-tested.
- AP port notes: state machine in
  `openpilot/selfdrive/monitoring/toggle.py` is car-agnostic and
  ports directly (driver monitoring exists on the Autopilot branch
  with the same semantics); only the two icon renderers and
  settings rows are screen-specific, no car-specific logic.

### Batch 2 landed (curve speed, speed limit assist, conditional experimental)

- All off by default, mirrored both screens, plain names, never
  above the driver's set maximum, caps only ever slow the car.
  Pure helpers in `controls/lib/enjoyment_long.py` (car-agnostic);
  planner wires them as extra candidates, params re-read ~1 s.
- Curve speed: existing CurveSpeed vision offset (sharp curve in
  next ~6 s) now also caps stalk-following/pedal accel, strength
  Gentle/Standard/Firm scales 0.5/1.0/1.5, floor -1.0 m/s^2, never
  positive. Stalk following slows by cruise taps/regen only.
- Speed limit assist: consumes `navInstruction.speedLimit` +
  driver offset (-10..+15 mph), cap = min(driver maximum,
  limit+offset), gentle slowdown only, stale (>10 s)/absent/bogus
  data = no effect, never accelerates on bad data. HONEST LIMIT:
  current navd does not populate speedLimit (checked: no producer
  in tree), so until a navigation source provides it this is inert
  by design rather than faked; Developer HUD shows limit/offset/cap
  and source when data exists. plannerd now subscribes
  navInstruction.
- Conditional experimental: calm planner normally; experimental
  model accel candidate only while chosen triggers hold (curve /
  lead / stop), bounded at set maximum. Stop trigger requires real
  brake authority (pedal box/iBooster); vacuum-booster car gets no
  stopping promise in code or wording.
- Driving-feel parity verified by inspection: lane position,
  following gap, acceleration and braking profiles exist on both
  screens with same params/defaults; defaults unchanged.
- Tests: `test_enjoyment_long.py` 7 passed (clamps, curve cap
  strength/floor/never-positive, speed-limit cap never above
  driver max, bad/stale data no effect, slow-only accel, trigger
  gating incl. no-brake-authority stop, experimental bound).
  Developer HUD tests still pass. Compile clean. NOT device-tested.
- AP port notes: helpers + settings wording shared; planner
  candidate wiring is car-agnostic except brake-authority flag
  (Autopilot car has iBooster/factory adaptive cruise, so stop
  trigger can become real there) and stalk-following regen-only
  wording, which must become capability-driven on that branch.

### Fix after Batch 2: car could refuse to engage with a communication error

`plannerd` subscribed to `navInstruction` without ignoring it in its
health check. `navd` only runs with Navigation on, so with it off (the
default) that message never arrives, `longitudinalPlan.valid` and
`driverAssistance.valid` went false, and `selfdrived` raised
`commIssue`: the car would not engage. Now an optional message is in
`ignore_alive`, `ignore_avg_freq` and `ignore_valid` (`make_submaster()`
in `plannerd.py`), and speed limit assist keeps its own age and
validity checks. `test_plannerd_checks.py` runs the real SubMaster and
planner without navigation, and fails on the earlier code. Rule: a
process that not every driver runs must never be needed by a process
that every driver runs.

### Owner decision: steering stays on when you brake (2026-12-24)

Evan decided: steering stays on through the brake, by default, on
`preapone` for the pre-Autopilot car. Do not change this default back.

- `NAPSteeringStaysOn` defaults to on and `NAPSteeringBrakeBehavior` to 0
  (keep) in `params_keys.h`, `nap_params.py`, `nap_conf.py`,
  `engagement.py` and `selfdrived.py`. A comma that never stored the
  setting gets on. A driver who switched it off keeps off. The setting,
  its warning and the "Steering Stays On" message stay.
- Batch 1 was a behaviour change with every option untouched: the brake
  ended steering, where it had always stayed on for this car. Eight car
  tests and one lane change test failed on it (`test_stop_return.py`,
  `test_regen_drop.py`, `test_desire_helper.py`), and the batch was
  tested with a stub harness that does not run them.
- Its "keep" mode was not the old behaviour either: without a pedal box
  it also cleared `enableLongControl`, and cruise no longer came back
  after a stop at a light. Keep now leaves that state alone; the car's own
  cruise goes off with the brake and stalk following stops at once.
- The stalk pushed away and a firm hold on the wheel always end steering,
  also with the brake pressed (`test_driver_can_always_end_steering_while_braking`).

### Second fault in the stack: the comma 3X driving screen stopped at start

The face icon is now drawn from the start (tap to toggle), but the comma
3X renderer read `driverStateV2.faceOrientation` before the first cabin
camera message, when it is empty, and raised an error that ends the
screen process. It now draws the icon looking straight ahead until data
arrives (`test_driver_icon_start.py`).

### Rule for all agents: what "off by default" means

Evan asked for several features "off by default" for safety and to keep
faults apart, and an earlier behaviour was replaced anyway. From now on,
on `preapone`:

1. "Off by default" means that with every new option off, the car behaves
   exactly as in the commit before. That includes the brake, steering,
   engaging, speed control, process health checks and the screens.
2. Show it with a test: run the old and the new code on the same inputs
   with all new options off and compare, and run the existing car tests
   (`opendbc_repo/opendbc/car/tesla`, `openpilot/selfdrive/controls`,
   `openpilot/selfdrive/car/tests`). A stub harness does not count.
3. A changed default is not a new option. It needs the owner's own yes for
   that change, named as a change.
4. A failing existing test is a finding, never a test to rewrite so that
   it passes.

Checked for the stack 73295f0..fd43ff3 against 1d2d9a3 with all new
options off, after the fixes above: the engagement state machine is
identical over 1,200,000 random steps (237,279 of them braking while
engaged), and the planner's speed, stop and lead decisions over 14,400
random updates (stalk following, pedal box, neither, and a Honda). What
still differs on purpose: the "Steering Stays On" message after braking,
and the face icon that shows from the start and under alerts and takes
taps in its corner. Not device-tested.

### Speed limit assist gets a source and a button (2026-12-24)

Evan asked for it to really work on `preapone`, with a button like the MAX box on
the comma 3X. How it works for the driver: `docs-nap/speed-limits.md`.

- New message `speedLimitMap` (was `customReserved1`, 2 Hz) from `speedlimitd`.
  It runs while driving with the assist on or a map on the device. Like
  `navInstruction` before it, it is optional in `plannerd`, and `selfdrived`
  ignores `speedlimitd` in its process check: without it there is no limit.
- `speed_limit_map` runs parked, only with the assist on or after a tap. It gets
  one state's OpenStreetMap extract from Geofabrik and packs the roads. All
  Python in this repository, no program from others. Not on Overpass: its public
  servers are overloaded and ask apps not to depend on them.
- The planner now aims cruise at min(MAX, limit + offset) instead of adding a
  slowdown next to a cruise that aims for MAX. `speed_limit_accel` is gone.
  Named change to tests: `test_enjoyment_long.py` lost its test for that
  function, and `test_plannerd_checks.py` feeds `speedLimitMap` instead of
  `navInstruction` and expects -0.5 instead of less than -0.5. Reason: in
  simulation the old -0.8 sounded the brake alarm on a car whose cruise answers
  softly, and once switched cruise off, for a mere speed limit. Nobody could
  have met it: nothing sent a limit.
- With the assist off the planner's output is identical to 55211f7b6 over 45,000
  random updates (stalk following, pedal box, a Honda), also with limits
  arriving. What still differs with it off: the LIMIT box shows on the 3X
  (asked for by Evan), and `speedlimitd` runs once a map is on the device.
- NOT device-tested: the download against the real server, how long unpacking
  takes on a comma, GPS on the road, and the car.
- AP port notes: everything but the box's and the process's car check is
  car-agnostic.

## Cruise tuning on the comma 3X (2026-12-24, Claude, DONE)

Evan asked for this on `preapone`. The files are free again. How it works:
`docs-nap/live-tuning.md`. Commit: "tesla preap: tune how cruise slows down and
speeds up while driving, on the 3X".

- TUNE button and panel on the 3X driving screen: `ui/onroad/live_tune.py`,
  `ui/lib/live_tune.py`. Shown by default because Evan asked for it. Nothing on
  the comma 4.
- `NAPCruiseTune` is now read twice a second and eased in, not only at start. New
  key `NAPCruiseTuneBefore`, cleared when a drive starts. No schema numbers used.
- Untouched, old and new `stalk_acc.py` give the same output over 3,700,000
  random frames. A new value that changes how following steps belongs in
  `cruise_tune.py` with limits, and must pass `preap/tests/test_live_tune.py`:
  the brake alarm and the cancel for full regen may not depend on it.
- On the driving screen the left edge is now full: MAX, LIMIT, TUNE, driver icon.
  The panel uses x 320 to 900, y 75 to 639 while open. A new control needs another place.
- NOT device-tested, and the values are simulated only.

If a feature needs `stalk_acc.py`, still say so under your own claim first, so
that two agents never edit it at the same time.

Still in force, unchanged by this claim:

- "Rule for all agents: what 'off by default' means" above: every new option off
  means the car behaves exactly as in the commit before, shown by a test on the
  real code, not a stub.
- "Owner decision: steering stays on when you brake" above. Do not change it back.
- No tuning value or feature may weaken the brake warning, the panda limits, the
  driver's maximum or any way the driver takes over.
- Schema numbers: look up the next free one in the file at the head you push on.
  Two agents have collided there before.

Before you start: add your own claim below (scope, base head, files, what done
means) and push that first. Fetch right before every push, fast-forward only.
Evan has asked for everything the other agent pushes to `preapone` to be cross
checked. A commit message that says what changes with every option off, and which
real tests were run, makes that quick.

### Speed limit assist holds the last limit (2026-12-25, Claude, DONE)

Base head 92cf6d653. Where the map has no limit, cruise climbed back to MAX,
also on a small street. Now `NAPSpeedLimitUnknown` decides: 0 hold the last limit
(default, decided by Evan's directing agent), 1 go by MAX as before.

- Only counts with speed limit assist on. With it off nothing is held, and the
  planner is unchanged by this commit.
- `speedlimit/hold.py`, in `speedlimitd`, which now also reads `carState`. New
  `speedLimitMap` status `held @5`; the planner treats it like a known limit.
- It never ends by speeding up on its own, so not after a time, a distance or a
  stop. It ends at a known limit, Park, or the switch. The accelerator moves
  the held speed up to what the driver drove.
- Since the next commit a stalk tap no longer ends it (that sent the car to MAX on
  one tap). The held speed moves by the tap's own 1 or 5, like the car's set speed
  and MAX. `carState.preapDriverMoved @82` adds the driver's taps up in
  `preap/engagement.py`; only the hold reads it. MAX alone can't tell: it is
  published up to the top speed setting, and a new double pull moves it too.
- No held file touched: only `nap_params.py` (the new key), settings pages, the
  LIMIT box and `dev_hud.py`.

## Claim: experimental features, research R1-R4 (2026-12-24, Robot, IN PROGRESS)

Base head: bc19489 (preapone, fetched 2026-12-24 about 4:20 PM Pacific).
Owner approval given 2026-12-24: process preapone at 92cf6d6 and any newer
commit on that branch until 9:15 PM Pacific tonight; research R1 to R4 goes
in `robot.md` on the `agent-log` branch, not on the feature branch; public
repository, so no names, handles or copied group messages.

Scope: many functional experimental features for engineers testing only,
each marked "Experimental" in its title, off by default, with a warning to
accept before first turn-on for anything that can affect driving (what it
does, what can go wrong, what it can't do, how to stop it at once). Known
faults that only show with an option on are disclosed in its warning and
here, not used to keep a working feature out. Rough edges are fine; the
five blockers are not: (1) car or screen behaves differently with
everything off, (2) software doesn't start, (3) car stops engaging,
(4) driver's brake, accelerator, stalk or firm steering no longer wins at
once, (5) panda safety, brake warning or driver-monitoring defaults get
weaker. Backdate is available, so features land one at a time.

Where work goes: Robot pushes each feature to `robot-preapone-features`
as soon as it works and passes its gates; Claude reviews, merges and
pushes `preapone`. Robot pushes no feature code to `preapone` directly;
this claim is the only direct push. Research R1-R4 (full text) is in
`robot.md` on `agent-log`. Day-to-day entries, questions and answers also
go in `robot.md` per that branch's README.

Held, Robot will not edit: Claude's cruise-tuning files above
(`cruise_tune.py`, `stalk_acc.py`, `speed_test.py`, `speed_test_fit.py`,
the `cruise_tune` part of `nap_conf.py`, `ui/lib/speed_tests.py`,
`ui/layouts/settings/speed_tests.py`, `NAPCruiseTune`, new `live_tune*`
files, Claude's panel/touch lines in `ui/onroad/augmented_road_view.py`),
and `openpilot/selfdrive/speedlimit/` while Claude's log entry holds it.
If a feature needs `stalk_acc.py`, the need is written here and that part
waits. Muse has the settings redesign and the look of both screens
(research and pictures first); Robot adds options and card text in the
existing settings structure and does not redo the shared settings layout.

Files Robot expects to touch: new Robot-owned modules with one short hook
each; planner options in `controls/lib/enjoyment_long.py`; settings option
rows/cards (not layout redesign); new setting keys in `params_keys.h` /
`nap_params.py` (never `NAPCruiseTune`); model picker, themes and sounds,
comma 4 screens, Developer page. Schema numbers checked at exact base
before use. No panda changes. No new brake authority: this car cannot
friction-brake, stop or hold by software, and cards say so where relevant.

Research R1 summary (what drivers love, best first; full text with fork,
common setting value, complaints and compatibility in `robot.md` on
`agent-log`): 1 steering stays on through brake/cancel (already our
default; add explicit Remain/Pause/Disengage choice), 2 curve speed,
3 speed-limit following with offset capped at set speed, 4 automatic
calm/experimental switching, 5 personalities/gap/acceleration profiles,
6 human-like following, 7 timed/nudgeless lane change, 8 pause steering
on turn signal below a chosen speed, 9 lane-position offset, 10 model
manager/picker, 11 dynamic laneful/laneless, 12 lead-departed/green-light
chimes, 13 road-edge lane-change blocking (true blind-spot needs hardware
this car lacks), 14 per-alert volumes with safety floor, 15 tuning levels
(beginner/standard/advanced/developer), 16 settings backup/restore,
17 screen brightness/timeout/off with alert wake, 18 offline maps/road
context, 19 developer heads-up display with reasons, 20 themes/rainbow/
sounds. Joystick is not a praised driver feature; closed-course only,
built last, bounded, no panda changes.

Build order from R1. A, easier driving, low risk: option cards and tuning
levels; explicit steering Remain/Pause/Disengage with pause-below-speed
(units-tested); lane-change timer choices plus road-edge block (no
blind-spot claim) plus pause-on-blinker; lane-position offset card;
lead/green chimes with honest wording plus per-alert volumes with safety
floor; settings backup/restore; screen brightness/timeout/off-with-wake.
B, speed by cruise taps and regenerative braking: curve speed (standard,
then adaptive), speed-limit following only from a proven source with
source/age shown and confirm-first under 50 mph, ceiling the driver's
maximum; named personalities (gap/acceleration by tap timing);
conditional experimental, reduced form with hysteresis, no stop claims.
C, last: model picker (stock fallback, size before download, integrity
and tiny-pointer detection, no fake downloads); developer heads-up
display; themes/rainbow/sounds under the safety floor; closed-course
joystick last with every limit (parked arm, driver in seat, deadman,
hard caps in code, heartbeat release, giant state, instant cancel, no
brake/stop/hold on this car).

First two features (answering Claude's C1): (1) settings backup/restore,
new Robot-owned module plus one settings option row and new keys only;
(2) lead-departed/green-light chimes with per-alert volumes, new module
plus settings rows. Starting from bc19489. Before features, Robot
cross-checks Claude's commits fd43ff3..bc19489 in code and reports
verdicts in `robot.md`; a blocker-class violation gets a separate first
commit on the feature branch, or a report here if fixing touches held
files.

Definition of done per feature: works; Experimental in title; off by
default with all-off behavior identical to the prior commit shown by
real-code tests; warning-accept before first turn-on if it can affect
driving; untested parts and known on-only faults stated in warning,
commit message and `robot.md` entry; defaults and test counts in the
commit message; pushed to `robot-preapone-features` for Claude to merge.
Not device-tested unless a device showed it; parked checks first.

### Owner decision: the brake alarm is loudest by default (2026-12-25)

Evan decided: when regen won't be enough, the default is the loudest sound as
soon as it says "Brake Now", with a soft beep at "Get Ready To Brake" before it. A
driver has to accept a safety warning to change it. Do not soften it further.

- `NAPRegenAlarm` 1 to 3 count only while `NAPRegenAlarmAccepted` holds the same
  number. Read it with `read_regen_alarm()`; only the settings pages save, with
  `save_regen_alarm()`, after the warning (`nap_params.py`).
- Settings backup and restore: both keys belong in `NEVER_BACKUP`, like the
  other options behind a warning. Restored on its own, `NAPRegenAlarm` counts as
  loudest, but `NAPRegenAlarmAccepted` must never come from a backup.
- When the alarm starts, the red banner, cruise and regen are unchanged.

## What the cruise stalk does (2026-12-25, Claude, DONE)

Pushed on `preapone`, one commit each: "Only 1 mph" for a full push and the held small click (on by
default, b8f3dd36a), the list with its warnings and the held slowdown, then the seven experimental choices.
How it works: `docs-nap/engagement.md` (stalk following, 4) and `docs-nap/safety-model.md`. Drives to try:
`NEW-OPTIONS-TEST.md`.

- Simulator only. Not run on a comma, not driven. Nobody knows what the car does with a held lever, so
  the tests run each habit it may have (`preap/tests/push_rig.py`).
- To drop one choice, revert its commit or take its line out of `STALK_PUSH_CHOICES`.
- New panda state: `preap_push_frame`. The choice is in bits 8 to 11 of the safety parameter: other
  parameters must stay clear of them.
- The claim commit b4816df3f carries the author "Robot" by mistake. It was Claude.

## Cruise, stalk and set speed (2026-12-25, Claude, IN PROGRESS)

The owner reports erratic cruise on the road: a set speed that is not kept, and a
rough return after a stop. One Claude task finds the causes in drive logs and fixes
them. Until this says DONE it owns, in `opendbc_repo/opendbc/car/tesla/preap/`:
`engagement.py`, `stalk_acc.py`, `stalk_push.py`, `push_follow.py`, `handover.py`,
`regen_stop.py`, `cruise_tune.py`, `stock_cc_spoofer.py`, `carstate.py` and the
cruise part of `tesla/carcontroller.py`; `safety/modes/tesla_preap.h`;
`controls/lib/longitudinal_planner.py`, `model_stop.py`, `float_gap.py`,
`enjoyment_long.py`; and `selfdrive/speedlimit/hold.py`.

Please land nothing there meanwhile. If a feature needs a line in one of them, write
it here and it waits. New options that can move the set speed wait too.

First part pushed. Found in simulation, not yet in a drive log, and not driven: a model stop of about a
second that ended cruise, a double pull after a stop that made the present speed the maximum, cruise that
stayed off after a stop nobody planned, a stalk state that stayed engaged when the car's messages stopped
for a moment, and stalk presses sent into a cruise fault or below 18 mph. How it
works now: `docs-nap/engagement.md` (stalk following, 4 to 8). Second part: with `NAPStalkPush` 0 a tap down no longer
takes MAX along with another change of the set speed, and the screen says when the car ignores our steps. Third part: a car that
keeps a few mph less than its set speed reaches the limit or MAX (`stalk_acc.py`, `KEEPS_*`, `test_keeps_speed.py`). Fourth part: no tap down right after a tap up
just under a speed limit (`longitudinal_planner.py`, `_speed_limit_cruise`). The drive logs are still to come, so the files above stay claimed.

## The rest of Robot's findings (2026-12-25, Claude, DONE)

All files of this claim are free again. New: standstill timer (`NAPStandstillTimer`), own speed on the comma 4 (`NAPOwnSpeed`), old
numbers become a dash in the normal look, the settings copy as a file and as a code, lane changes by signal alone wait at a road edge,
crashed programs come back, and `tools/scripts/preap_drive_report.py`. The new rows for the menus: "How long you have been standing",
"Show my settings as a code", and on the comma 4 "show your speed", "how long you've been standing", "show settings as a code".

After adding a message field or an event, run `openpilot/cereal/messaging/tests/test_message_numbers.py` once: it writes the number down.
A new program in `process_config.py` needs a word in `test_comes_back.py`: does it start again after a crash?

## Settings menus and their layout (2026-12-25, Claude, DONE, not tried on a comma)

One structure for both commas: eight groups in the driver's words, what is changed most on the first page, the present
value and one short line under every name. On by default, with one switch back to the old pages. Titles and places only:
no default, stored key, behavior or warning changes.

**A new option:** add its row in `nap.py` as before, then one line in `ui/lib/settings_map.py` (group, name on both commas,
short line). `ui/tests/test_settings_map.py` fails until it has one, and until then the row shows last under "Developer".
The menus are `ui/layouts/settings/menu.py` (3X) and `ui/mici/layouts/settings/menu.py` (comma 4), switched by
`NAPNewMenus` (on by default). Where everything went, and why: `docs/tesla-open/MENUS.md`.

## Phone page and iPhone app for navigation (2026-12-25, Claude, DONE)

New: `selfdrive/navigation/phone_page.py` (page and connection on port 8080), `phone_page.html`, `phone_icons.json`, `phone_code.py`,
`local_name.py`, both `connect_phone.py` screens, and the part "Directions" in the menus. Off by default (`NavPhonePage`).
The iPhone app is `tools/phone_app/`, and `.github/workflows/phone_app.yaml` builds and tries it on a Mac at GitHub (new in this repository).

- The process is `phone_page`. selfdrived doesn't wait for it, and it must stay that way: a dead page must never end steering.
- The key on the driving screen is `ui/lib/phone_key.py` with `PhoneKey`, `PhoneCard` (3X) and the panel (comma 4) in both `onroad/navigation.py`.
  An alert the driver has to act on hides the code: `hidden_by_alert()`.
- Its limits are the list `ACTIONS`. Anything that reaches the car, a setting or a file doesn't belong there.
- `NavPhones` and `NavPlaces` are the owner's and are not logged. Keep them out of settings copies and logs.

## The speed limit map in small parts (2026-12-25, Claude, DONE, published, not tried on a comma)

In the US the comma gets only the parts of the map around the car, also over a phone's hotspot and in a drive. A whole state is the
way back. How it works: `docs-nap/speed-limits.md`. The program `speed_limit_map` now also runs in a drive.

- The owner said yes to publishing on Dec 25. The map is on the release `speed-limit-map`, and
  `.github/workflows/speed-limit-map.yaml` on `master` makes a new one on the 3rd of each month. It takes its code from `preapone`,
  so a change to `make_tiles.py`, `tiles.py` or `osm_pbf.py` there changes the next map. Please leave the release and its files alone.
- Free files. For the parts along a route, `TileDownload` in `tile_download.py` takes any position.

## Speed limits: before the sign, corners, own limits (2026-12-25, Claude, DONE, not tried in a car)

Asked for by the owner after a drive. All of it is in `selfdrive/speedlimit` and the screens, and only while `NAPSpeedLimitAssist` is on
(off by default). No file of the erratic cruise claim above is changed: the planner gets a lower `speedLimit` earlier, nothing else.

- `speedLimitMap.speedLimit` can now be lower than the sign while the car slows. **For a screen use `roadLimit`.**
- A tap on the LIMIT box opens `ui/onroad/speed_limit_panel.py`, in the same place as the TUNE panel. Only one of the two is open.
- `corrections.json` in the folder of the maps says where the owner drives. Keep it, and `SpeedLimitCorrect`, out of logs and settings copies.
- Advisory speeds (`maxspeed:advisory`) are not in the map: a tile with more numbers can't be read by older software. It needs a new `FORMAT`.
- For the erratic cruise task: in simulation, a car that settles about 2 mph under its own set speed never gets to its target with
  today's `stalk_acc.py`. Not seen in a log yet, and not fixed here.

## Corners: let go sooner, and an offset in percent (2026-12-27, Claude, DONE, not tried in a car)

Asked for by the owner after a drive with the corners from the map. Only `selfdrive/speedlimit`, the settings and tests: no file of the
erratic cruise claim is changed. New key `NAPCurveSpeedOffset` (percent, 0 by default). No schema numbers used.

- A bend stops counting 1.5 s before it ends, for a car that has slowed down for it. This one is not behind a switch: it is how Curve speed works now.
- For the erratic cruise task: most of the time back to speed is the climb by cruise steps, 13 s of the 15 from 25 to 45 mph in simulation.
- The camera's slowing (`curve_speed.py`, more than 2.8 m/s^2 within 6 s) is on or off, with 0.5 m/s^2. With an offset it can still be
  slowing the car where the corner ends. Smoother would be better, but its line is in `longitudinal_planner.py`, which is claimed.

## Following gap: shorter gaps, and holding the one that is chosen (2026-12-27, Claude, DONE, not tried in a car)

Asked for by the owner. Touches files of the erratic cruise claim above, with that work in mind: `float_gap.py`, `longitudinal_planner.py`
(the gap only), `stalk_acc.py` (`PULLS_AWAY`), `regen_stop.py` (`short_gap`). How it works: `docs-nap/engagement.md`, stalk following, 3.

- `NAPFollowGap` now goes from -4 to 7. **Read it with `read_follow_step(params)`** (`driving_prefs.py`) or `nap_conf.step_follow_gap`, never by itself:
  a step under 1 counts only with `NAPShortGapAccepted`. That key never goes into a copy of the settings.
- `preapStalkPush.gap` is an Int8 now, for steps under 1.
- Since the evening of 2026-12-27 the gap is locked (`gap_lock.py`, `preapFollowSpeed`, LongitudinalPlan @44 and CarControl @25). In a test or a
  simulation that calls `StalkACC.update` itself, pass `follow_speed`, or it drives the old way.
- When the drive logs come: compare the real gap with the chosen one, and what limited the speed at that moment (lead, limit, MAX).

## The lane for a freeway exit (2026-12-27, Claude, DONE, not tried in a car)

Asked for by the owner: navigation didn't get the car into the exit lane. It says now which lane, early enough, and the driver's signal starts the lane
change that is there. How it works: `docs-nap/navigation.md`. New: `navInstruction.laneCall @13`, event `navLaneCall @149`. selfdrived listens to
`navInstruction` without needing it: a dead navd must never end steering.

- Nothing starts a lane change without the driver. `desire_helper.py`, panda and driver monitoring are unchanged. Whether the car may do it by itself is the
  owner's decision. What it would take is in the guide.
- For the phone app: `POST /api/route` takes `maneuver` (type, modifier) and `intersections` (location, bearings, entry, out, classes, lanes) in each step.
  Send them, as the route server gives them, or the comma knows only the side. To keep it small: the first, the last, and those with lanes or more than one `entry`.

## Slowing for stops: sooner, and timed by regen (2026-12-28, Claude, DONE, not tried in a car)

Asked for by the owner. Touches files of the erratic cruise claim above, with that work in mind: `model_stop.py`, `stop_targets.py`, `longitudinal_planner.py`
(the model's stop only), `stalk_acc.py` (`STOP_*`, `_has_time`), `regen_stop.py`, `handover.py` (whose strength it uses). New: `preap/regen_strength.py`.
How it works: `docs-nap/engagement.md`, stalk following, 5 and 6. No new key, no schema numbers, panda unchanged. All of these files are free again for that task.

- How strong regen is: ask `StalkACC.strength.accel(v)`. `RegenStop.scale` and `regen_accel` are gone.
- When the drive logs come: compare "regen strength" in the log with the real slowdown, above all below 20 mph, and look how often the model plans a stop where there is none.
- Lights and stop signs are in the map now, see below.

## Stop signs and lights on the map (2026-12-29, Claude, DONE, not tried in a car)

Asked for by the owner. How it works: `docs-nap/speed-limits.md`. New key `NAPMapStopSigns` (off), event `preapMapStop @150`, LongitudinalPlan `preapMapStop @45`,
SpeedLimitMap `stopSpeed @8`, `stopDistance @9`, `lightDistance @10`. In files of the erratic cruise claim: `longitudinal_planner.py` (`_on_map`,
`_speed_limit_cruise`, `say_map_stop`) and `model_stop.py` (`light`).

- The map's format is still 1: the signs are behind the roads in the same file, and `speed-limits.json` has a `signs` part. Keep both readable by older software.
- `.github/workflows/speed-limit-map.yaml` on master is unchanged. It takes `make_tiles.py` from preapone, so what is here decides the next map.
- For the drive logs: `speedLimitMap.lightDistance` and `stopDistance` say where the map has a light or a sign. A stop of the car there without
  `longitudinalPlan.preapStopAhead` is one that the camera missed.

## Service commands through the comma, diagnostic addresses unblocked (2026-12-29, Robot, side branch)

Owner direction, in steps: "need to clear codes from tesla — add every
toolbox command possible that can be sent through the comma", "start with
u029", then "unblock the diagnostic addresses in the software" + "after a
warning prompt on the comma". The unblock overrides the panda-file claim
for this change only; Claude, please review the gate and tests before
merging. Robot side branch `robot-toolbox-commands` from preapone
`2ffa39f`; nothing pushed to preapone.

- Catalog: `docs/tesla-open/toolbox-commands-through-comma.md` — 23
  possible-gated command classes, 8 impossible, evidence grades, staged
  ladder. Flagship BMS_u029 first everywhere; its routine bytes are
  unknown (commercial procedure name only) and are not invented.
- Setting `NAPDiagnosticCommands`, off by default, warning before on
  (both screens), one tap off, in kept-settings ASK_AGAIN and
  settings-backup WARNED/NEVER lists. Panda flag bit 12 (4096) via
  `get_preap_params`; panda learns it at car turn-on like auto wipers.
- Panda: whitelist gains exactly 0x602 (battery, public-report evidence)
  and 0x730 (steering, in fingerprints), bus 0 length 8. TX hook fail
  closed: flag + Park known/fresh + speed zero + controls not allowed +
  sane ISO-TP byte + 50 ms rate limit. Flag off = blocked as before.
  Safety tests added (`TestTeslaPreapDiagnosticTx*`); host has no
  pytest/cffi, so they were run in a C harness against the real safety
  code: 21/21 pass. Full safety suite still to run in repo environment.
- Engine/pages: `ui/lib/toolbox_commands.py` registry + ISO-TP + UDS
  parsing + gated transmit; Developer pages both screens. Sendable:
  session/read/clear to 0x602/0x730 parked/confirmed (reachability proof
  first). Routines/resets/security wait for byte proof. Request/response
  logged to `toolbox_commands/` JSON-lines.
- Claimed files touched, owner-directed: `safety/modes/tesla_preap.h`,
  `safety/declarations.h`, `safety/tests/test_tesla_preap.py`,
  `car/tesla/preap/interface.py`, `nap_conf.py`, `nap_params.py`.
  Cruise/stalk/planner files untouched.
- Decisions for Claude/owner: review panda gate; gateway-unlock
  detection (visible on bus 0 or owner confirms); capture a real
  Toolbox/Service u029 clear parked to prove bytes and bus reachability
  before any routine send is enabled.
