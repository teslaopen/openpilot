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
