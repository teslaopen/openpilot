# teslaopen/openpilot — recent commits by branch

As of 2026-12-24. Commits since Dec 15 2026, newest first, one line each.
master sits at openpilot 1.0 (5df3948, Dec 15); every branch below is ahead of
it. Many branches share one integration base, listed once at the end as the
shared base, so each branch section shows only what is unique to it.

## preapone (release head)

The current pre-AP build you install. Tip 49783ab, Dec 24. It also contains every commit listed under claude/project-thread-enzjqf below; these 12 came after them.

| Commit | Date | Summary |
| --- | --- | --- |
| 49783ab | Dec 24 | Remove the diagnostic brake-bleed sniff test from the Developer tab. |
| 83949af | Dec 24 | Add four ABS pressure-event tests to the Developer tab. |
| 5c0d664 | Dec 24 | Staged ABS sniff test 1-5 mph, with passive disc-wipe logging, in Developer tab. |
| b9b04a1 | Dec 24 | Show phone-navigation directions on the 3X too. |
| 5544623 | Dec 24 | Show motor torque in the open road speed tests. |
| 6bc3c75 | Dec 24 | Directions without comma prime, sent from a phone. |
| f76f381 | Dec 24 | Rename guided setup to pre-autopilot software flash. |
| a6d1fca | Dec 23 | Lane changes stay off until a crash warning is accepted. |
| 1cb126a | Dec 23 | Smoother cruise steps; cruise comes back after a stop. |
| 4408429 | Dec 23 | Change lanes 1.5 s after the turn signal, no push on the wheel. |
| 74e79f4 | Dec 23 | Open road speed tests and a diagnostics page. |
| 834370a | Dec 23 | Wider floating gap, 1 mph steps, and a MAX that matches the car. |

## claude/project-thread-enzjqf (active pre-AP dev)

Where the recent pre-AP feature and crash-fix work happened, Dec 22-23, on top of the release line. These 25 are also on preapone; below b5046cc come the preap-1.0 commits and the shared base.

| Commit | Date | Summary |
| --- | --- | --- |
| bae781c | Dec 23 | Lane-position arrows on the 3X driving screen. |
| 9e5977b | Dec 23 | Steering stays on in P, R, N and D; doors never block. |
| 60fa218 | Dec 23 | Stalk following settles instead of surging on the highway. |
| 247be32 | Dec 23 | Driver monitoring: testing an off switch with warning, default on. |
| 97ad0c5 | Dec 23 | Allow engaging with the hood or trunk open; optional door-sensor ignore. |
| 9a7ee68 | Dec 23 | Keep the first Brake Now beep audible after cruise is dropped. |
| 166b665 | Dec 23 | Docs: stalk following at stoplights, hard slowdowns, top speed. |
| 425ed86 | Dec 23 | Top-speed setting for stalk following, 25 to 75 mph. |
| 37c6dcb | Dec 23 | Stalk following slows for stoplights and stop signs. |
| 980c21c | Dec 23 | Cancel stock cruise for full regen in hard slowdowns. |
| 95d8340 | Dec 22 | Loud BRAKE NOW when following cannot slow the car enough. |
| 885c2fd | Dec 22 | Smoother stalk following. |
| 2e22158 | Dec 22 | Following on, 4.0 s gap, by default. |
| 636589d | Dec 22 | Fix stalk-frame checksum start 0xFF; every sent frame had a wrong CRC. |
| f9b753e | Dec 22 | Warn when stock cruise is off while following. |
| 1189916 | Dec 22 | Fix: stock cruise power read as the driver's foot, so following never slowed the car. |
| 89f2a04 | Dec 22 | Fix Driving-feel arrows crashing on press (raylib_nb needs a Vector2). |
| 3733fbd | Dec 22 | Fix following and pedal modes crashing at startup (deprecated kpBP/kpV). |
| e94d7c7 | Dec 22 | Driving-feel controls use Params.put; put_nonblocking was gone and crashed the screen. |
| 1b7c476 | Dec 22 | Safety: pre-AP stalk counter is the high nibble; panda missed every pull and cancel. |
| 9479a28 | Dec 22 | Manager restarts the UI if it crashes. |
| 389e5be | Dec 22 | Fix plannerd crashing every drive (lead.present rename). |
| f1236b7 | Dec 22 | Port the remaining pyray screens to raylib_nb. |
| 1f43ea4 | Dec 22 | Fix lane position crashing every loop (int() on a capnp enum). |
| b5046cc | Dec 22 | Remove pasted process_buttons blocks; car code could not start. |

## Pre-AP release line (preap-1.0, preap)

The 1.0 port (preap-1.0, tip c79d532) and the live line (preap, tip 9701e70). preap-acc and delta-epas-guided-setup are older snapshots of preap with no unique recent commits. Below e8d9f9e they join the shared base.

| Commit | Date | Summary |
| --- | --- | --- |
| c79d532 | Dec 22 | UI steering panel uses raylib_nb; a pyray Font TypeError crashed the UI. |
| ff48f54 | Dec 22 | nap_setup uses ExtrinsicsCalibration.Status; LiveCalibrationData was missing and crashed import. |
| cd7479a | Dec 22 | Remove an upstream installer URL skimmer risk; mici emergency-disable parity. |
| 83991f5 | Dec 22 | Vendor BogPilot panda, pin opendbc preap-1.0, add S1 gates (BLOCKED, testers told). |
| 8946f5b | Dec 22 | Audit S0/S1 fixes (cereal, gitmodules, lane-offset gate, road-edge std); BLOCKED banner. |
| c3d1ffa | Dec 22 | Carry the Dec 21 fixes from live preap into 1.0. |
| 2ce3c9e | Dec 21 | Fix Driving-feel UI crash, comma 4 Steering parity, publish 1.0 port docs. |
| e190a40 | Dec 19 | Rename alpha longitudinal to openpilot Speed Control (gas + brake). |
| e8d9f9e | Dec 20 | Honest README banner and autospeed-bounding docs. |

## AP1 line (ap1, ap1-1.0, ap1-autospeed-1.0)

The AP1 build. ap1 is the live line (tip 193cbf5); ap1-1.0 and apone are identical (tip 3ad6781); ap1-autospeed-1.0 mirrors ap1-1.0. These are the AP1-specific commits above the shared base.

| Commit | Date | Summary |
| --- | --- | --- |
| ef4e4ee | Dec 22 | No comfort-braking cap in Standard/Firm; alert once, stop the log flood. |
| 2eb1a02 | Dec 22 | comma 4 driving-feel parity; DI set-speed first-drive check. |
| fc95816 | Dec 22 | Tesla Open README banner; AP1.md warnings pointer; installer-debug note. |
| d42a0b6 | Dec 21 | Driving feel on comma 4; publish 1.0 port docs. |
| 48bb803 | Dec 20 | Honest-limits copy (wheel hold, ELK, calibration, live Speed Control); opendbc pin. |
| 226e1da | Dec 20 | Speed Control rename; add Tesla Emergency Braking (AEB) option, default on. |
| b3e5638 | Dec 20 | Driving-feel settings UI and controls (lane offset, follow gap, accel/braking). |
| 90ce011 | Dec 19 | Rename alpha longitudinal to openpilot Speed Control (gas + brake). |
| 8e87337 | Dec 19 | Developer update history; maneuver-mode description. |
| 89e27f8 | Dec 17 | Say default cruise follows the lead up to the set speed. |
| f639e4b | Dec 17 | CI: fix lint, camerad panda import, MG replay assert. |
| 6ccc6ab | Dec 16 | Working-cruise setup step; honest AEB/Autopark docs; bump opendbc. |
| eca6d44 | Dec 16 | Forum-errors round 1 docs; bump opendbc. |
| c03c5e4 | Dec 16 | Plain blocked alert; exact-text troubleshooting; honest radar/override docs. |
| bad2ef1 | Dec 16 | Double stalk-down chooses comma; factory commands unchanged. |
| f0501f2 | Dec 16 | Bump opendbc (HW1 hardening, Model S steer ratio, radar timing). |
| 72b1579 | Dec 16 | Plain-language setup guide (offroad-only) and AP1.md install docs. |
| 3ccd260 | Dec 16 | Hardened opendbc (real speed-control opt-in, radar staleness, Autosteer conflict). |
| 5f9be98 | Dec 16 | 3X: plain-language openpilot speed-control toggle. |

## Independent audit (agent/c-audit-warnings-2026-12-22)

A separate agent reviewing the other branches. Tip 420521a, Dec 22.

| Commit | Date | Summary |
| --- | --- | --- |
| 420521a | Dec 22 | Device findings summary. |
| 55b706b | Dec 22 | Device report: UI import crash (LiveCalibrationData) on preap-1.0. |
| ab1f9ac | Dec 22 | Device report: manager TypeError (restart_if_crash) on newer-tree branches. |
| 08e7128 | Dec 22 | Agent C recheck of the new branch heads. |
| 1c44c22 | Dec 22 | Audit code patches for coordinator review. |
| 1aa4bcd | Dec 22 | Audit of e66f765 and later preap-1.0 commits. |
| 8e332b9 | Dec 22 | Independent audit warnings for Dec 22. |
| 7e6a2e3 | Dec 22 | Pre-AP safety: tighten the upward bound and the cancel-echo window. |
| bf861bb | Dec 21 | Robot #2 independent-check warnings. |

## AP1 docs and UI side branches

| Branch | Commit | Date | Summary |
| --- | --- | --- | --- |
| docs/ap1-handoff | 74a6888 | Dec 18 | Record fix/ap1-rx-integrity and the teslaopen staging route. |
| docs/ap1-handoff | 128a200 | Dec 18 | Field-report sweep, Gemini UI check, issues 024-029, start-here guide. |
| ui/ap1-guide-honest | a8019f0 | Dec 18 | Say what the code does about the wheel, stalk timing, calibration and speed control. |

## Shared base (Dec 16-22, on the active branches)

Cherry-picked, so hashes differ per branch, and not every branch has every line. Related commits are grouped. Newest first.

| Date | Summary |
| --- | --- |
| Dec 22 | Manager supports restart_if_crash; fixes a device TypeError. |
| Dec 22 | Diagnostics Reboot polls touch every frame; manager instant-exit captures traceback and rebuilds once. |
| Dec 22 | Fix audit gaps in cancel, max speed and Brake Now handling. |
| Dec 22 | Tinygrad vendoring: restore the examples package markers. |
| Dec 22 | Fix fresh-install build failure and model download; try both diagnostics font folders. |
| Dec 22 | Diagnostics works before the build, with a built-in fallback font. |
| Dec 22 | Diagnostics screen: clean readable font, sane elapsed times. |
| Dec 22 | Fix diagnostics progress, guarded reboot, silent hang; minimal diag screen. |
| Dec 22 | cereal: fix laneOffsetUnavailable ordinals so log.capnp compiles. |
| Dec 22 | Fix install abort, boot loop, silent logo, audit blockers. |
| Dec 22 | Vendor all submodules for a one-download install; bound the AGNOS staged reboot. |
| Dec 22 | Never downgrade AGNOS; bound the updater loop. |
| Dec 22 | Alert once when steering or a lane setting fails; keep the follow-gap floor on live updates. |
| Dec 22 | Vendor trimmed tinygrad; fix the installer stalling at 74 percent. |
| Dec 22 | Software page: plain Check for updates on both screens, full branch name. |
| Dec 22 | fix(install): shallow submodules, LFS exclude, controlsd restart parity. |
| Dec 22 | comma 4: never flash older/tici AGNOS on mici; install-crash diagnosis and recovery. |
| Dec 22 | controlsd restarts on crash; lane-offset fail-safe; installer debug visible on mici. |
| Dec 22 | Docs: how the agents work together and talk to the coordinator; redacted coordination. |
| Dec 22 | Installer debug mode: show each build step, log to /data/install-debug.log. |
| Dec 22 | No pedal box means cruise-plus-regen following; never demand pedal calibration. |
| Dec 22 | Follow gap up to 4.0 s; stalk step latch pin, so cruise taps reach the bus. |
| Dec 19 | Driving-feel preferences: lane position, following gap, accel/braking profiles. |
| Dec 19 | EPAS preflight waits for the car to wake; Developer update history. |
| Dec 19 | Fix the update dialog clipping long release notes. |
| Dec 18 | Fix half set-speed display; plain limits for following, AEB, turn signal, curbs. |
| Dec 17 | Tesla Open banner; point opendbc at the therotherman stalk-ACC fork. |
| Dec 17 | Extra-cameras check in Advanced settings (read-only USB camera probe). |
| Dec 17 | Follow the car in front, stalk-emulated ACC. |
| Dec 16 | NAP: do-not-touch banner during EPAS backup/flash; fit progress text on mici and 3X. |
| Dec 16 | NAP: I-confirm-Park step and guardrails when the gear is unknown. |
| Dec 16 | NAP: plain-language guided setup and first-drive safety; startup-grace fixes. |
| Dec 16 | NAP: harden the EPAS service and guided setup after simulation. |
| Dec 16 | NAP: one-step guided setup for comma 3X and 4; parked-car interlocks replace the offroad gate. |

Source: git log on teslaopen/openpilot, branches as of Dec 24 2026.
