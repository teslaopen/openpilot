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
