# AP1 audit findings handoff for other agents

Date: 2026-12-16 America/Los_Angeles
Code under audit: openpilot 6ccc6aba431291c8fdf0b4fdb8a6206f34cc6d56, opendbc 164418b54e244fea50ef9773f31c5dd5cd65b951, branch ap1-autospeed-1.0 in therotherman/openpilot and therotherman/opendbc.

Purpose: pick up from these findings. Verify or refute them in code; do not trust summaries. Any proposed code must be on a separate branch with tests and will be independently verified before it is added to ap1-autospeed-1.0. Default must remain stock TACC speed + openpilot steering only. Longitudinal/Autospeed, cardboard AEB, Autopark/Summon are NO-GO. Do not invent CAN signals, thresholds, tunes, firmware IDs, or car behavior.

No device, parked, fingerprint, calibration, factory-capture, or driving validation had been reported when these audits were written.

---

# Audit 1 — adversarial static audit

# AP1 adversarial audit — 2026-12-16 (fresh-eyes, pre-test)

Scope: AP1 only, read-only, code-first. Prior reports/comments/checklist claims were treated as claims to challenge. Three parallel auditors (panda safety/CAN, Python controls/radar, install/UI/docs); coordinator reconciled conflicts by reopening code and the pinned panda source.

Trees: openpilot `6ccc6aba431291c8fdf0b4fdb8a6206f34cc6d56`, opendbc `164418b54e244fea50ef9773f31c5dd5cd65b951`, branch `ap1-autospeed-1.0`. Coordinator verified public `git ls-remote`: both therotherman branches are exactly those HEADs; openpilot gitlink `opendbc_repo` = `164418b5`.

## Go / no-go for the test in ~2 hours

- **Disconnected install: GO.** Public branches current; LFS pointer size matches checklist (69,699,274 B) but actual download/build on device still to prove.
- **Parked checks: GO and mandatory.** Several blockers only resolve parked. Confirm a route is actually recording and keep full rlogs (qlog CAN is decimated to near-nothing).
- **Steering-only drive: conditional NO-GO until all of:** (1) `AlphaLongitudinalEnabled` off and CarParams `openpilotLongitudinalControl=False` on the device; (2) fingerprint + canValid + seatbelt/brake/gear/EAC sane parked; (3) panda firmware flashed from this build, safety mode 39 accepted, no relay/rx-check faults; (4) low-speed single-pull capture shows EPAS does not fault on the 1.5 s 0x488 source switch; (5) calibration finished / openpilot actually engageable before any double-down; (6) dry/daylight/empty-road gates met today, not borrowed from tomorrow's checklist (2026-12-16 checklist says rain indoors, sunset ~4:31 PM).
- **Longitudinal/Autospeed: NO-GO. No cardboard AEB test. No Autopark/Summon this session.**

Dominant failure mode found is not unintended actuation in default config; it is **stock TACC running with no steering, possibly no clear alert, or cruise being cancelled ~1.5 s after engagement**. Brief: if it doesn't steer, brake/cancel cruise immediately — do not wait for it to sort itself out.

## Reconciled correction: panda firmware provenance

Two auditors flagged provenance as unverifiable because submodules are empty locally. Coordinator fetched the pinned public panda `a797998a582bf61aecfd551851039944c87f0973` (xnor-tech) into /tmp: `board/main.c:13` includes `opendbc/safety/safety.h`; `SConscript:98` puts `opendbc.INCLUDE_PATH` on CPPPATH; openpilot `SConstruct:137` includes `#opendbc_repo`. `opendbc/safety/safety.h:17,359` includes/registers tesla_legacy, mode 39 (`declarations.h:36`). So a firmware **built from this tree does contain the new safety code**. Still unproven: that the 3X build/flash succeeds and the flashed signature matches. Also `SConscript:20`: non-RELEASE builds define `ALLOW_DEBUG`, so the panda longitudinal gate (`tesla_legacy.h:355`) is likely open on a device build — making finding 1 real, not theoretical. Heartbeat check + safety_tick run in panda's 1 Hz main loop (`board/main.c:208,267`).

## Findings ranked by risk to next test

### 1. HIGH, code-proven — Stale AlphaLongitudinal param silently enables HW1 longitudinal
`opendbc/car/tesla/interface.py:90-99`: alpha available for all legacy; `alpha_long and not is_release` → `openpilotLongitudinalControl` + panda `LONG_CONTROL`. Custom branch is not release; param is PERSISTENT|DEVELOPMENT_ONLY (`openpilot/common/params_keys.h:42`), read unconditionally (`card.py:93`), not cleared because alpha is "available". A 3X used with alpha long on another car/fork boots into HW1 longitudinal with no HW1 consent. Repro: alpha=True → long=True, safetyParam=9. Blocks steering drive until verified off on device. Note fresh disconnected install cannot verify via UI: toggle hidden without car params (`developer.py:114-140`); verify param/CP after recognition, before engagement. Toggle also not parked-only (`developer.py:78-84`, only not-engaged).

### 2. HIGH, code-proven; car effect capture-needed — Every cruise engagement replaces camera 0x488 for 1.5 s
`opendbc/safety/modes/tesla_legacy.h:41-48,116-126` PENDING on cruise rising, camera 0x488 blocked; `carcontroller.py:58-68` Python sends inactive 0x488 50 Hz, counter `(frame//2)%16` with frame incrementing in OFF, so counter phase vs camera arbitrary; assumed additive checksum (`teslacan_legacy.py:17-20`). FACTORY then switches back. Plain single pull = counter jump + source switch twice in 1.5 s; plausible EAC fault/Autosteer unavailable. "Regular commands stay factory" is false at frame level. Test first at low speed, hands on, capture eacStatus/error.

### 3. HIGH, code-proven + libsafety repro — controls_allowed loss permanent per engagement, camera stays blocked
`opendbc/safety/safety.h:523-533` controls enter only on cruise rising; heartbeat 3 mismatches (`:294-304`), rx lag >1 s (`:284-289`), brake/steering override (`:312-317`) exit controls without changing HW1 mode. Repro: COMMA + 3 unengaged heartbeat checks → controls=False, mode=COMMA, camera 0x488 blocked, TX angle refused, no recovery until cruise cycle. Built-in risk: controls enter at cruise rising but Python reports cruise enabled only after 1.5 s PENDING (`carstate.py:253`), eating 1–2 of 3 one-second heartbeat checks; any engagement refusal/delay can exhaust the rest = TACC, zero steering, UI possibly engaged.

### 4. HIGH, code-proven — NO_ENTRY at comma latch cancels stock TACC at 100 Hz, no retry
`carstate.py:253` cruise enabled rises only at latch; `car_events.py:184-188` pcmEnable only on that edge. Calibration/canError/seatbelt/DM/stock LKAS/steer unavailable at that instant = no engagement that cycle. Then `controlsd.py:162` cancel = cruise enabled and not enabled; `carcontroller.py:86-88` no rate limit. Repro: 10 loops → 10 identical ACC_CANCEL frames, same stock-counter+1, competing with forwarded stock DAS_control; 0x209 DAS_longControl never blocked/sent. Same on soft-disable/steering disengage: openpilot off also cancels TACC entirely if DI accepts. DI acceptance capture-needed. Gate: calibrated and engageable before double-down; expect "double-down killed cruise 1.5 s later" on any NO_ENTRY.

### 5. HIGH, code-proven — "Light wheel hold pauses steering" is false
`controlsd.py:100-102` latActive ignores steering-pressed; `carcontroller.py:49` steering stops only hands-on ≥3; overriding is an active state (`state.py:8-9,80-90`). Light hold: openpilot keeps sending angle control and may fight driver until EPS inhibits or hands-on 3. Checklist/AP1.md/setup guide instructions wrong; tests assert the wrong strings. Do not test wheel-hold pause. Brake or cancel cruise only.

### 6. HIGH, code-proven — Stalk traps: pending downs count, 10 s arm, no armed indicator
`carstate.py:78-97`: single pull then two ordinary speed-downs within 1 s during pending → comma (repro). Double-down disengaged, pull 9 s later → comma (10 s arm, `values.py:217`). DN_1ST/DN_2ND one level, but IDLE between detents could double-count a hard press (capture-needed). Protocol: no stalk speed adjustments within ~2 s of engaging; any double-down = armed 10 s.

### 7. MEDIUM-HIGH, code-proven — Python/panda divergence, no mode readback
Panda frame-level µs; Python latest-value 100 Hz loop frames, lag stretches windows. Brief type-1 or stalk release seen by one only → Python FACTORY/panda BLOCKED (no alert, alert keys off Python) or Python COMMA/panda FACTORY (TX silently dropped). ~10 ms cliff repro at 150/151 frames. Expect occasional no-steer cycles; cancel and retry.

### 8. MEDIUM-HIGH, code-proven — Emergency lane keep / LKAS blocked while cruise on
Only type 2 latched while !controls_allowed forwarded (`tesla_legacy.h:149-152`); type 3 ELK (`tesla_can.dbc:928`) never special-cased. Repro COMMA: type2/type3 blocked. PENDING too, even factory-intent single pull. Do not claim stock safety steering intact under cruise. Default AEB longitudinal paths 0x2b9+0x209 are forwarded (sound below).

### 9. MEDIUM, capture-needed — Fingerprint / rx-checks / encodings may stop the test, mostly fail-safe
Only two S HW1 EPS firmwares (`fingerprints.py:95-100`), EPS only ECU, no CAN fingerprint; unseen/zero → MOCK/dashcam, not wrong-car. All 8 panda rx checks must arrive ≥1 Hz (`tesla_legacy.h:408-415`); 0x045 rate/bus/length unproven — event-driven stalk = controls never stay allowed. Python: seatbelt !=1 unlatched with no DBC values; EAC_INHIBITED → steer fault temp; brake only ==2; many messages required for canValid. Parked check catches static cases.

### 10. MEDIUM — SNA/quality fail-open; cruise speed probably current not set; radar stale points
No checksum/counter validation on tesla_can; door SNA→closed, EAC SNA→no fault, ESP speed QF ignored (repros). `carstate.py:256-259` uses DI_digitalSpeed, distinct DI_cruiseSet never read — steering-only UI target wrong, longitudinal NO-GO reinforced (also bang-bang setSpeed 0/145, ACC_ON even when longActive false, ~20 s jerk recovery). Radar Index mismatch retains stale points, HWFail points still published (`radar_interface.py:148-149`); radar errors should not block steering-only (`selfdrived.py:377-383`).

### 11. MEDIUM-LOW — Autopark states incomplete; parked gate limits; logs; docs/UI
APC_ABORT/PAUSE/UNPARK_COMPLETE (8/9/10) not in autopark set (`tesla_legacy.h:137-142`); repro APC_PAUSE+cruise → PENDING, camera blocked. No Autopark/Summon this session. Parked logging proves raw stalk, likely not rolling TACC/type-1/timing if Tesla refuses cruise in Park — separate rolling factory capture needed. Full CAN only in rlog; loggerd only when started. Guide mount "high middle" vs AP1.md 4–5 fingers down; stale last-seen car snapshot. Rollback branch/download size not independently verified. Safety tests default LONGITUDINAL=True+ALLOW_DEBUG, thinner default-config coverage than it looks; no test joins selfdrived+controlsd+carcontroller+panda.

## Checked and sound

OFF/FACTORY: Python returns [] incl. cancels/alpha (`carcontroller.py:53-58`), panda refuses all TX, camera forwarded; HW2/HW3 not silenced. Pending/blocked inactive steering only. Default AEB: 0x2b9+0x209 forwarded, aebEvent≠0 refused, TX refused under stock AEB. Bit extraction vs DBC (stalk, EPAS, ESP BE speed, brake, cruise, DAS fields, GTW ignition), steering sign chain, angle VM limits, uint32 wraparound, bus map 0 car/1 radar/2 camera, TX allowlist only 0x488/0x2b9 bus 0. No KeyError/None/div0 on missing frames found. Default longitudinal off in code absent stale param. Blocked alert persists in Python mode.

## Tests run

- `unittest opendbc.safety.tests.test_tesla_hw1` — 61 OK, 4 skipped (isolated copy)
- `unittest opendbc.car.tesla.tests.test_tesla` — 26 OK (two auditors)
- `test_fw_fingerprint` OK; `test_lateral_limits + test_platform_configs` — 453 OK, 37 skipped
- Custom libsafety + Python repros cited above. Openpilot UI/alert tests not run (heavy env); one auditor read-only text only after execution-risk notice, coordinator verified remotes/panda source publicly. No device/car/build validation.

## Capture order today

1. Device: build/flash signature, safety mode 39, AlphaLongitudinal off + CP long False, no relay/rx faults, route recording, full rlogs.
2. Parked bus inventory: 0x045/0x488/0x2b9/0x209/0x368/0x370 presence/bus/length/rate; stalk detents; fingerprint, canValid, seatbelt/brake/gear/EAC; passive AEB availability unplugged vs OFF.
3. Rolling manual/factory: single pull PENDING→FACTORY EPAS eac/error; double pull type-1 latency; no stalk adjustments near engagement.
4. Only if clean + calibrated + dry/daylight: steering-only double-down, hands on, cancel immediately if no steering. No wheel-hold test, no Autopark, no longitudinal, no cardboard.


---

# Audit 2 — final fault-injection / invariants audit

# AP1 final audit — executable safety case, fault injection, FMEA (2026-12-16)

Last audit before driving, deliberately a different method from the earlier fresh-eyes static audit (`ap1-adversarial-audit-2026-12-16.md`): (1) explicit invariants + property/event-sequence simulation against compiled libsafety and actual Python, (2) fault injection into real CarState/CarController/RadarInterface/libsafety, (3) AP1 variant + human-factors FMEA with executed platform/fingerprint/UI checks. Read-only; isolated /tmp copies. Trees clean: openpilot `6ccc6aba431291c8fdf0b4fdb8a6206f34cc6d56`, opendbc `164418b54e244fea50ef9773f31c5dd5cd65b951`. Coordinator reopened code for the load-bearing claims (HW1 mode/TX gates, rx checks, calibration mock chain and 15 mph floor, UI text, CANParser length, mismatch counters).

**Interpretation limit:** "TX allowed" = panda `safety_tx_hook` passes the frame. It does not prove EPAS steers or DI accepts an injected cancel. Openpilot cancel is not a proven exit. Planned escape remains driver brake / stalk cancel.

## Go / no-go for a drive about 6:39 PM

No device/parked results have been reported: install, harness, fingerprint, calibration, and factory capture are all unproven. Salem sunset was 4:31 PM, so about 6:39 PM is dark and fails the daylight first-steering gate unless Evan's actual conditions differ.

- **Parked, in Park, logging: GO** if harness continuity is proven. Record exact DLC + rate + bus for every RX check, relay/rxInvalid, live fingerprint after reboot, AlphaLongitudinal off + CarParams longitudinal False, calibration status (already-calibrated = suspicious, see N5), passive/accelerator settings, canValid/seatbelt/brake/EAC, route recording, full rlogs.
- **Rolling factory capture tonight: NO-GO in the dark without parked evidence**; in daylight only if DLCs exact, ESP tracks cluster, no relay fault. Capture type-1 latency and DI cruise-off on brake/stalk.
- **Steering-only: NO-GO tonight.** Dark, calibration needs >15 mph straight daylight work, and prior + new gates unpassed. Future daylight only with all prior gates plus: comma fully booted/recognized before any cruise; any restart/blank/no-steer = brake/cancel immediately; double-down cannot be disarmed for 10 s; no stalk adjustments within ~2 s of engaging; engageability proven before double-down (heartbeat grace can be ~0.5 s).
- **Longitudinal/Autospeed, cardboard AEB, Autopark/Summon, standstill engagement: NO-GO.**

Dominant failure remains liveness/exit, not unintended actuation in default config with sane CAN: stock TACC running, camera blocked, nobody steering, sometimes no alert, and in PENDING/BLOCKED openpilot cannot even inject a cancel through panda.

## Coverage actually achieved

- Property: 4,000 unbiased × 40 events (160,000 checks) + 3,000 biased armed/PENDING/COMMA × 40 (120,000); stalk/cruise/camera type/DAS/brake/hands/speed/gas/tick/heartbeat, deltas 0–10 s, uint32 wraparound starts. Biased mode visits OFF 47,193 / PENDING 14,689 / COMMA 13,613 / FACTORY 33,769 / BLOCKED 10,736. Exact ±1 µs / ±1 frame boundaries; 1,000 heartbeat phases; angle bounds 0–40 m/s; all 16 accState. Random TX probes normalised rate history in disposable copy; rate/RT tested separately un-normalised. Counts are existence proof, not road probabilities.
- Fault injection: >500 cases — Python ~340 (cruise16 gear8 EAC 8×16 stalk64 acc16 QF/SNA/checksum/short/empty/wrong-bus/stale/restart/lag), panda 132 scenario lines, controller 17, radar ~25 with real Bosch parser.
- FMEA: S/X × alpha × SDM1 get_params, fingerprint known/unknown/empty/both/VIN-mismatch, HW1 mode machine, UI text extraction; UI tests 12 passed (including wrong wheel-hold assertion).
- Existing: `test_tesla_hw1 + test_tesla` 87 OK, 4 skipped (two workers).

## Invariants

| Invariant | Result |
|---|---|
| Never TX OFF/FACTORY | PASS panda gate, 0/280k |
| Never both steering sources | PASS panda gate; EPAS unknown |
| No active steering without COMMA+controls_allowed | PASS |
| No longitudinal actuation default | PASS in tested default (only accState 13 cancel passes COMMA); stale Alpha on device UNKNOWN |
| Stock 0x2b9 forwarded default | PASS except relay malfunction blocks everything |
| Brake/cancel always exits | FAIL: pre-held brake/hands, cancel refused PENDING/BLOCKED, DI acceptance unknown |
| Someone steers or driver told | FAIL: 15,696 biased checks COMMA/BLOCKED camera blocked + TX refused; silent restart/latch-gap cases |
| Bounded angle/rate | PASS vs panda state; FAIL vs measured under refused-frame poisoning / ESP speed 0 |
| Stale fails passive | FAIL/delayed: latch before tick, PENDING can freeze |
| Alerts match mode | FAIL: panda BLOCKED + Python FACTORY executable |
| Wraparound | PASS exact |
| Regular pulls factory at frame level | FAIL confirmed |
| ELK/LKAS intact under cruise | FAIL confirmed |

## NEW findings first

### N1. HIGH, executed — Restart with cruise on = silent no-steer, both directions
Fresh Python, cruise ENABLED, unarmed → pending → `factory, enabled=False, canValid=True`, controller `[]` even cancel=True (`opendbc/car/tesla/carstate.py:42,87-97`, `carcontroller.py:53-58`). If panda stayed COMMA, camera 0x488 blocked, Python factory, mismatch counter reset while not enabled (`selfdrived.py:514-520`): TACC, neither steers, no alert until cruise cycled. Mirror: panda reset mid-cruise → PENDING → FACTORY, Python comma, TX/cancel refused; TACC can remain after openpilot disables. Confidence high state machines, manager timing untested. **Gate: no cruise before comma ready; any reboot/crash/blank while cruise on = brake/cancel now.**

### N2. HIGH, executed — PENDING/BLOCKED: no software cancel path; heartbeat grace 501–1,499 ms
Panda refuses DAS_control in PENDING/BLOCKED (`tesla_legacy.h:206-209`, coordinator-verified); Python suppresses too. COMMA cancel passes panda (DI acceptance unknown), refused under stock AEB. Heartbeat: 1,000 phases, grace after COMMA latch min 501 ms, max 1,499 ms, 501 phases ≤1,000 ms (`safety.h:294-304,523-530`; 1 Hz cadence from prior panda source, device phase unproven). Any NO_ENTRY/delay can permanently lose controls that cycle. Refinement: if selfdrived enabled, controlsMismatch disables after ~2 s (200 frames) or immediately on rxInvalid (`selfdrived.py:348`), but mode stays COMMA/camera blocked and failed cancel after 6 s adds empty `cruiseMismatch` (`events.py:481-483`) — if DI ignores cancel, no-steer TACC persists silently.

### N3. HIGH if lengths differ, executed — Python accepts any CAN length, panda exact
CANParser only rejects >64 bytes (`opendbc/can/parser.py:235`, verified); panda exact addr/bus/len (`safety.h:121,131,193-195`, rx checks `tesla_legacy.h:407-415`). Python: 2-byte DI cruise → pending canValid; empty DI accepted; 0x488 type-1 at 3/5 bytes → factory. Panda: 7-byte DI stays OFF; armed + bad-length type-1 → COMMA camera blocked, then rxInvalid. **Blocks rolling/steering until parked DLC proof: 0x045/0x108/0x155/0x20a/0x368/0x370/0x2b9 = 8, 0x488 = 4.** Wrong-length 0x488 can also freeze PENDING forever (non-whitelisted/tick do not expire it; +60 s still PENDING).

### N4. HIGH, exact — Type-1 latch gap and knife-edge
Type-1 at 1,499,999 µs → FACTORY/camera forwarded; exactly 1,500,000 µs → BLOCKED/camera blocked. Panda +5 ms type-1 with Python pending=149 → `panda=BLOCKED, cancel=False; python=factory`, no blocked alert (`tesla_legacy.h:41-48,157-166`, `carstate.py:91-99,313`). Slow double pull can leave TACC, nobody steering, no explanation. Capture type-1 latency in daylight factory capture.

### N5. HIGH, code-chain — Mock boot can preserve another car's calibration; slow drive never calibrates
`calibrationd.py:277-281` (verified): CalibrationParams removed only if fingerprint changes and neither brand is mock; card writes mock CP too. Other car → AP1 mock → AP1 recognized keeps calibration both times; same-fingerprint remount also not invalidated. Uninstall params wipe not proven in tree. If it shows calibrated before a straight calibration drive, treat as fault. Separately `MIN_SPEED_FILTER=15 mph` (`calibrationd.py:24,191-201`, verified); UI/checklist say slow, no speed floor. Cautious dark loops → uncalibrated → NO_ENTRY trap.

### N6. HIGH, executed UI — Speed screen contradicts itself; timing/arm facts omitted
UI unconditional "It is off" (`ap1_setup_state.py:54-55`, verified) plus dynamic "experimental speed control is ON... turn it off in Settings, then Developer" (`:139-143`); Developer toggle hidden without CP. Screen (`:99-108`) has no 10 s arm, within-a-second, neither-steers, or no-steer instruction; "screen on" is not an exact engaged indication; wheel-hold wording wrong (below). Guide closes on ignition, step 8 is 514 chars/7 sentences — fails one-decision-per-screen plain-language skill. Beginner relying on UI alone: blocks steering.

### N7. MEDIUM-HIGH — Nothing disarms 10 s arm; pre-held brake/hands; stale RX latch
Armed then stalk FWD/RWD/UP or brake, cruise at 1 s → COMMA every case; exact 9,999,999 µs COMMA / 10,000,000 FACTORY. Pre-held brake at STANDSTILL and pre-held hands-3 leave controls_allowed=True in libsafety (`safety.h:310-323`); car reachability unknown, blocks standstill experiments only. Only stalk/cruise/camera received → COMMA controls=True before tick; stale speed 0 gives panda 182.8° 1-frame bound vs 0.5° at 30 m/s (permission bound, not predicted command). ESP speed 0/bad QF executed: 50°/100° TX allowed at dropped speed, QF unproven in DBC; rolling gate ESP tracks cluster, abort on dropout.

### N8. MEDIUM-HIGH FMEA — Stale CP/cache, EPS-only identity, Model X path
Guide/Developer use CarParamsPersistent (last car, not plugged car); reboot can erase unrecognized flag while stale CP remains; within one manager session cached FW can override hot swap. Fingerprint EPS only (S two FW, X one), VIN not cross-checked: S FW + X-pattern VIN → S; unknown fails safe mock. Model X: UI says behind mirror, AP1.md glovebox; dual-CAN/dual-panda reports vs one-panda code; X steering NO-GO, parked logging only. Seatbelt source decided by short fingerprint capture (0x201 late → NO_SDM1). Stale passive/DisengageOnAccelerator/DM settings not checked by guide.

### N9. MEDIUM — Radar stale-forever; enum fail-opens; relay fail-silent
Bosch Index mismatch: same 30 m point, canError=False at 0.1/1/10/60 s; Valid=0/SGUFail published. Longitudinal blocker absolute, steering-only ignored. EAC SNA/undefined, brake 0/3, stalk Inv, door SNA, digital speed SNA fail-open in places (DBC-unproven encodings noted). One 0x488 on bus 0 → relay malfunction, all forwarding blocked incl. 0x2b9 AEB even OFF: parked relay fault = stop, unplug. Refused PENDING active frames poison desired_angle_last (not triggered by current Python; fix before others drive). Autopark rising edge missed while cruise on never recovered. LKAS pre-active traps latch; AEB does not stop steering TX.

## CONFIRMED prior

Stale AlphaLongitudinal (alpha×release matrix, param 9); 1.5 s 0x488 source switch every cruise engagement; controls_allowed permanent loss (refined N2); NO_ENTRY cancel every loop same counter+1; light wheel-hold false (hands 0/1/2 active, 3 inactive; UI/AP1.md wrong); stalk pending-downs/10 s arm; Python lag 150 frames = 3.02 s at 20 ms loop, 7.55 s at 50 ms; ELK type3 blocked PENDING/COMMA; Autopark 8/9/10/15 + cruise → pending; mount conflict; disabled TACC correctly stopped in docs; rollback unverified.

## REFUTED / sound

- Prior "disconnected cannot verify alpha via UI" too broad: AP1 guide shows param, contradictorily (N6); CP longitudinal still needs recognition.
- Direct detent 32→8 does not double-count; held stalk does not arm. Any non-down between downs counts as release — capture real sequence.
- Door open case bug refuted; unknown EPS does not wrong-match; LiveParameters mismatch resets; OFF/FACTORY passivity, TX allowlist, wraparound, default 0x2b9 forwarding sound.

## What simulation cannot prove

Device build/flash/mode 39; actual Alpha/CarParams/calibration; harness/buses/DLC/rates/stalk timing on this 2014; EPAS source-switch/counter acceptance; DI cancel acceptance and brake/stalk cruise-off timing; type-1 latency; heartbeat cadence/phase; fingerprint/CAN validity; ESP fault encoding; DM in dark; road/weather/driver. Full selfdrived rendering and manager restart timing not executed.

## Exact next sequence

Tonight parked only. Daylight: parked clean → rolling factory single/double pull capture → calibration >15 mph straight → only then steering-only double-down, hands on, immediate manual cancel if no steering. No wheel-hold test, longitudinal, cardboard, Autopark/Summon.


---

# Current test checklist and gates

# AP1 openpilot 1.0 on the 3X — tomorrow checklist (2026-12-17)

## Adversarial audit override — 2026-12-16 13:42 PST

Read `ap1-adversarial-audit-2026-12-16.md` first; it supersedes conflicting text below. Disconnected install GO; parked GO and mandatory; steering-only conditional NO-GO until `AlphaLongitudinalEnabled` is verified off and CarParams longitudinal is False after car recognition, fingerprint/CAN/seatbelt/brake/EAC are sane, panda is flashed from this build in safety mode 39 with no relay/rx faults, a low-speed single pull shows EPAS does not fault on the 1.5 s 0x488 source switch, calibration/engageability are confirmed, and the road is actually dry, empty, and daylight. No longitudinal/Autospeed, cardboard AEB, Autopark, or Summon this session. Dominant risk is stock TACC with no steering or cruise cancelling about 1.5 s after engagement: if it does not steer, brake/cancel immediately. Do not test light wheel-hold pause — code does not pause that way. No stalk speed adjustments within about 2 s of engaging; any double-down arms comma for 10 s. Confirm route recording and keep full rlogs.

## Today Wed 2026-12-16, testing about 3:30 PM — timed plan

Salem sunset today is **4:31 PM**; forecast checked 1:45 PM: light rain / 78% at 2 PM, easing to 20% at 3 PM and 15% at 4 PM, but roads will still be wet. So today's realistic win is disconnected install/build + parked checks + rolling factory capture, in that order. A steering-only drive today needs every audit gate above **and** an actually dry, empty, daylight road — wet pavement or fading light means it waits for Thu daytime, no borrowing tomorrow's conditions.

- **Now–3:30 PM:** start/finish the disconnected install on steady power (911 MB + on-device build can eat the whole window; do not interrupt), harness continuity gate, mount check. If the build is not done and soaked by about 3:30, today is install-only.
- **About 3:30 PM, parked:** fingerprint/CAN/seatbelt/brake/EAC, route recording + full rlogs, passive AEB A/B unplugged vs plugged OFF, stalk/bus inventory. After car recognition, verify `AlphaLongitudinalEnabled` off and CarParams longitudinal False — the toggle is hidden before recognition, so "toggle looked off" disconnected proves nothing.
- **Rolling, only if parked is clean:** low-speed single pull first (watch EPAS eacStatus/error across the 1.5 s 0x488 source switch), then double pull. No stalk speed adjustments within about 2 s of engaging.
- **Hard stop about 4:15 PM** for any first steering attempt: if calibration/engageability, dry road, and daylight are not all clearly met by then, stop at factory capture and keep Thu for steering-only. If TACC runs with no steering at any point, brake/cancel immediately.
- No Autopark/Summon, longitudinal/Autospeed, or cardboard AEB today, whatever the clock says.

Branch: `ap1-autospeed-1.0` — xnor AP1 (63f31ee) + real upstream openpilot 1.0 merge (5df3948, zero conflicts) + plain-language speed toggle, beginner setup guide (Settings → Device → Tesla AP1 Setup, offroad only), `AP1.md` docs, hardened opendbc (Autopark/cruise masking, dirty-radar fault, Model S steer ratio 14.0, radar 10 Hz / 10 s startup grace), double stalk-down chooses comma while regular pulls stay factory Tesla, and the 2026-12-16 forum/Discord rounds: **HW1 OFF is now the stock car** (stock steering forwarded, comma transmits nothing in OFF), honest AEB/Autopark docs, and a working-cruise setup step. Openpilot HEAD `6ccc6aba`, opendbc HEAD `164418b5` — pushed and remote-verified 2026-12-16, so a fresh install of `therotherman/ap1-autospeed-1.0` includes all of it. Default is the safest mode: **Tesla cruise controls speed, openpilot only steers.** Openpilot speed control / Autospeed is off until you turn it on, and it is not proven on this car.

**No cardboard AEB test tomorrow.** Plain cardboard may not be classified as a vehicle (especially stationary), so a no-brake result proves nothing, and video cannot prove every AEB frame passed through. The informative test is passive: AEB availability plugged in vs unplugged (below), plus the comma logs. Never provoke AEB, and never in experimental longitudinal.

## Do today, Wed 2026-12-16 — save tomorrow's dry daylight for the car

Salem forecast checked Wed morning: today rain (100%), Thu 2026-12-17 daytime cloudy with 20% rain and sunset about 4:31 PM, then rain Thu night through the weekend. Thu daytime is the dry-ish window; do not spend it waiting on a download/build.

Today, indoors/disconnected:
1. Note current 3X software/settings, keep the comma 4 known-good, then install `therotherman/ap1-autospeed-1.0` on steady power + Wi-Fi (about 911 MB of model files, on-device build, possible AGNOS 20.8 reflash — long, do not interrupt).
2. After build, verify `driving_supercombo.onnx` is 69,699,274 bytes (not ~130), version 1.0, speed toggle off, then a disconnected soak watching for communication/CPU/thermal errors. Photograph any build error exactly.
3. Harness gate while it rains: confirm Molex cavities 1,4,6,7,8,9,10,11,12,16,17,18 populated, loop moved 13-15 → 3-5, continuity every path, no 12V-ground short. If cavities/connectors are not confirmed, tomorrow is parked logging only at most — no cutting to catch the weather.

Tomorrow then is only: mount check, parked fingerprint/CAN/stalk-capture gate, and — only if those pass — the steering-only first drive in daylight before ~4:31 PM.

## Before install

- Harness first: camera + radar intercept built, Molex cavities 1,4,6,7,8,9,10,11,12,16,17,18 confirmed, loop moved 13-15 → 3-5, continuity every path, no 12V-ground short, Tesla +12V/GND meter-verified (not wire colors). If the harness isn't done, tomorrow is install/build only, disconnected.
- Note current 3X software/settings. Uninstall wipes settings/calibration. Keep the comma 4 known-good.
- Wi-Fi + steady power. This install downloads about 911 MB of model files (including a big model the 3X never uses) and builds on device — expect it to take a long time and reboot.

## Install

1. Settings → Software → Uninstall, then Custom Software: `therotherman/ap1-autospeed-1.0`
2. First check after build: the driving model must be real, not a pointer. `driving_supercombo.onnx` should be 69,699,274 bytes. If it's about 130 bytes, the built-in installer was too old — run `./tools/lfs.sh pull` on device (SSH) and reboot. Photograph any build error exactly.
3. Confirm version shows 1.0 and the speed toggle reads "openpilot Speed Control (Experimental)" and is **off**. AGNOS 20.8 is pinned — first launch may reflash the OS; steady power, do not interrupt. Then a disconnected/parked soak: watch for communication/CPU/thermal errors before the car. Mount carefully: yaw limit is about ±3.96°, check from outside with a second person, 4–5 fingers down on Model S.

## Parked checks (do not skip)

- Car in Park, working AP1. Does it fingerprint as Tesla Model S HW1? Only two EPS firmwares are known for HW1 S — if dashcam/no car, stop and grab logs; do not guess a firmware string.
- CAN healthy: no CAN error, radar present, steering angle/speed/brake/gas/gear/doors sane on screen/logs.
- Stalk capture gate: log 0x045/0x488/0x2b9/0x368 for single pull, double pull, double down, cancel, brake. Confirm stalk down = 32/8, what first down does to cruise/set speed, factory steering type 1. Regular pulls must stay factory only.
- Capture/log: EPS firmware, bus inventory/rates, 0x389/0x399 (parking sensor), DI set speed vs displayed, vehicle hold, radar timing. Save the route/log IDs.
- **Passive AEB A/B (the AEB test):** note AEB availability/warnings on the cluster unplugged, then plugged in with comma OFF while parked. Check steering-only only later, if every first-drive gate passes. Log `DI_aebState` if visible, and inventory `0x209` (parallel AEB path), `0x399`/`0x389`/`0x218`, and the `0x488` type census. **Stop if plugging in faults AEB availability** — do not drive on to "see if it clears."
- Leave **Autosteer enabled** in Tesla settings (Autopark/Summon need it; TACC-only blocks them). Per the 2026-12-16 adversarial audit, **no Autopark/Summon this session** — its states are incomplete in code; a later A/B (unplugged vs plugged, empty lot, dislodged parking sensor noted) comes after the steering gates pass.
- Pedal rest check: confirm no "Pedal Pressed" at rest (1 count = pressed, no deadband) and EAC status across the OFF → engagement frame-source switch.

## First drive — steering only, speed toggle OFF

- Empty, straight road, clear lane lines, daylight, dry, slow. No kids/passengers, curves, intersections, or cars near you. You are still the driver; it can steer wrong the first time.
- Comma: cruise off, press stalk **down twice** within a second, pull once if cruise didn't start, wait ~1.5 s (neither steers in the window; second down may drop set speed 1 mph). Tesla: normal single/double pull, comma passive. Switch only by cancelling first.
- **Off: brake, or cancel cruise.** Do not test light wheel-hold pause: the adversarial audit found lateral stays active and may fight the driver until EPS inhibits or hands-on reaches 3. Gas alone only overrides speed unless "disengage on accelerator" is on.
- Verify in order: engages cleanly, steers centered, stock TACC still controls speed correctly, brake and cancel both disengage, no faults. If TACC runs but steering does not, brake/cancel immediately. Any fault = off, get logs, don't retry blindly.
- Captures that unlock the next round (note route IDs/times): engagement truth table (single/double pull, cancel, brake, stalk); **set-speed capture in stock TACC — engage well below and above set speed and note cluster set speed** (DI_state 0x368 layout conflicts between forks; mandatory before any openpilot speed control); stock TACC follow/stop/resume if it happens safely; radar time-to-first-frame; calibration pitch/yaw; EPS firmware, bus rates, 0x389/0x399. Upload routes same day (free retention is short).

## Openpilot speed control / Autospeed — later gate, not first drive

Only after parked + steering-only pass and logs reviewed: Developer → "openpilot Speed Control (Experimental)" on (parked, never while driving). Then in order, empty road: highway follow, slow for a lead, stop behind a lead, hold (creep/rollback? car may not hold — no ACC_HOLD is sent), resume (may need stalk/gas; unproven), lights/stop signs last. Known risks: jerk recovery about 20 s after gas override, radar false-fault possible, set-speed signal unverified, parking-sensor low-speed effects unknown.

## If you video anything (clap sync)

Video is supporting evidence; the comma route/logs are the proof. For any in-car + out-of-car pair:

1. Both cameras recording, car parked: one loud clap in view of both, then a hazard flash, then say the slate out loud — date/time, plugged or unplugged, mode (OFF / stock Tesla / comma steering-only), speed, and what you are about to do.
2. In-car camera fixed on cluster + comma screen; outside camera fixed side view, nobody in the path or runoff, seatbelt on, mounted cameras only.
3. Send both originals (not re-encoded clips) with: exact clock time, route/log ID, mode, speed, and target description/size if any. The clap syncs audio, the hazard flash syncs video, the slate ties it to the logs.
4. A later closed-course soft-target test, if ever, is stock/unplugged first, freestanding cardboard only (no wood, metal, stakes, or rigid frame), ready to brake yourself — and still only shows warn/brake behavior, not frame passthrough.

## Going back

Uninstall → Custom Software → `xnor-tech/xnor` (known community AP1). Settings/calibration redo each time.

---

## Gemini audit and Robot verification (2026-12-16)

- `AP1_GEMINI_AUDIT.md` — Gemini's findings (recovered, not byte-verified).
- `AP1_GEMINI_AUDIT_VERIFICATION.md` — Robot's claim-by-claim verification/rebuttal.

Claude / independent verifier: verify BOTH against exact openpilot `6ccc6aba431291c8fdf0b4fdb8a6206f34cc6d56` and opendbc `164418b54e244fea50ef9773f31c5dd5cd65b951`. Do not trust either. No code merged without independent verification.
