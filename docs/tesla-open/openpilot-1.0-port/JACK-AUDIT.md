# JackStromberg AP1 opendbc audit vs teslaopen issues 001–029 + unmerged fixes

Date: 2026-12-19. Read-only audit, no code changed, nothing pushed.
Scope per Joe: adapt Jack's port, credit Jack, Model S only, Speed Control gated off.

## Sources and method

- Jack: `JackStromberg/opendbc` `tesla-ap1` **995ab77**, Tesla commits
  **449dca2** (car port), **b2ef4ef** (safety), **1ebaab4** (Bosch radar).
  Line citations below are at 995ab77 unless named otherwise. This is the same
  work teslaopen issues 008/016/017/020/024/025/026 cite as upstream opendbc
  PR #4130 — i.e. several teslaopen "fixes" were derived from Jack, not vice versa.
- teslaopen: `teslaopen/openpilot` branch `docs/ap1-handoff`,
  `issues-being-corrected/INDEX.md` + issues 001–029 (fetched as raw text).
- Unmerged: `therotherman/opendbc` `fix/ap1-safety` **99a3be5** (compare vs
  95420ad) and `fix/ap1-rx-integrity` **5bfd651** (commit diff read in full).
- KB: `~/workspace/ap1-kb/` (AEB/forwarding audits) — used only where cited;
  KB claims are not treated as code verification.
- **Security-gate note:** a system execution-risk check flagged the local Jack
  clone tool result. Per that notice no git/build/test/import was run inside
  the Jack trees and no new clones were made; code was read as plain text and
  remote docs fetched as text. Test pass/fail for Jack's suites is therefore
  **not** independently verified here. Resuming clone/build/test processing
  needs Joe's explicit go-ahead naming that step.

## Verdict taxonomy

- **verified-integrate** — teslaopen fix/change still needed on top of Jack,
  verified applicable to his architecture; integrate (adapted where noted).
- **already-covered-by-Jack** — Jack's code already implements it.
- **rejected-or-held** — do not integrate now; held pending capture/decision,
  or the claim does not transfer as-is.
- **not-applicable** — xnor/stalk-latch architecture absent in Jack's port.

## Summary counts (issues 001–029)

| Verdict | Count | Issues |
|---|---|---|
| verified-integrate | 5 | 001, 002, 010, 011, 014 |
| already-covered-by-Jack | 8 | 008, 016, 017, 019, 020, 024, 025, 026 |
| rejected-or-held | 9 | 005, 007, 009, 015, 018, 021, 022, 027, 029 |
| not-applicable | 7 | 003, 004, 006, 012, 013, 023, 028 |

Headline: Jack's port structurally deletes the stalk-latch issue class
(003/004/006/012/013/028) and already contains the whole RX-integrity branch
(008/016/024/025/026) plus 017/020. Two teslaopen safety fixes are **not** in
Jack and must be ported: **radar A/B mismatch stale point** and **refused
0x488 angle baseline** (narrower trigger than legacy). The biggest
teslaopen-layer obligations are 001 (stale Speed Control — Jack does not gate
it), honest copy (002/010/011), and the AEB toggle design below.

## Issue-by-issue table

| # | Issue (short) | Verdict | Evidence in Jack @995ab77 | Conf. |
|---|---|---|---|---|
| 001 | Stale `AlphaLongitudinalEnabled` turns on speed control | **verified-integrate** | `interface.py:69-73`: alpha_long alone sets `openpilotLongitudinalControl` + LONG_CONTROL; `is_release` is not consulted in the HW1 path at all. Teslaopen layer must force Speed Control off by default / require explicit consent, per Joe's gate-off decision. | Certain |
| 002 | "Light wheel hold pauses steering" is false | **verified-integrate** (copy) | `carcontroller.py:36`: `lat_active = CC.latActive and CS.hands_on_level < 3` — same behaviour as legacy. AP1.md/guide copy must say light hold does not pause; firm takeover / brake / cancel stops it. | Certain |
| 003 | 1.5 s 0x488 source swap per cruise pull | **not-applicable** | No PENDING mode. Camera 0x488 is blocked whenever not Autopark and stock LKAS not latched (`tesla.h:395-415` fwd hook); openpilot sends 0x488 continuously at 50 Hz (`carcontroller.py:38-43`). No per-engagement source swap exists to capture. Residual: EPAS reaction to openpilot counter phase from relay-close is a parked/rolling check, not this issue. | Certain (mechanism) |
| 004 | Heartbeat squeeze in PENDING loses controls | **not-applicable** | No latch delay: safety `pcm_cruise_check` runs on DI_state cruise rising edge in HW1 rx hook (`tesla.h` ~185) and Python `cruiseState.enabled` derives from the same DI_state (`carstate.py` ~158-167). No 1.5 s Python/panda disagreement window. | Certain |
| 005 | No cancel in PENDING; cancel spam after failed engage | **rejected-or-held** | PENDING half is N/A. Spam half transfers: non-longitudinal cancel is appended every controller update while `CC.cruiseControl.cancel`, counter = camera counter+1 (`carcontroller.py:59-64`); safety allows cancel-only frames when not longitudinal (`tesla.h` ~375-386), refuses during stock AEB/Autopark. DI acceptance of repeated same-counter cancels is unproven — capture first, then throttle to DAS_control rate in our layer if needed. | Likely |
| 006 | Python/panda mode mismatch, no readback | **not-applicable** | Single architecture, no duplicated stalk state machine in Python vs panda. | Certain |
| 007 | Python accepts any CAN length, panda exact | **rejected-or-held** | Panda HW1 rx checks carry exact lengths (`tesla.h:467-476`: 0x488=4, DI_torque2=6, rest 8). Generic upstream parser behaviour unchanged. Parked census of length/bus/rate on the teslaopen car still required before trusting. | Likely |
| 008 | GTW_status ignition, no checksum, bus 0/1 | **already-covered-by-Jack** | `ignition.h:77` bus 0 only, `:85` checksum (addr bytes + bytes 0–6 vs byte 7), `:88` counter step, bad-checksum frame does not move counter (`:87-94`). **Regression risk:** legacy accepted bus 0 *or* 1 (harness-dependent); Jack assumes GTW on party bus 0. Verify harness bus map on the teslaopen car parked — if GTW arrives on bus 1, ignition never turns on. | Certain (code) / Likely (car) |
| 009 | Emergency lane keep (type 3) blocked under cruise | **rejected-or-held** | Same gap, wider: camera 0x488 forwarded only if stock LKAS (type 2) latched before controls allowed (`tesla.h:395-415`, latch in rx hook ~283-289); type 3 is never forwarded and openpilot TX of type ≠0/1 is a violation (`tesla.h` ~336-340). Held: needs capture whether the AP1 camera ever sends type 3, and a design that does not fight openpilot steering. Driver copy must not claim stock ELK intact. | Certain |
| 010 | Calibration >15 mph; stale calibration | **verified-integrate** (docs) | Upstream-generic, not Jack code. AP1 guide must state the 15 mph straight-driving floor. 1.0 `calibrationd` was not read in this audit (security gate) — re-verify floor/stale path in the 1.0 tree before publishing copy. | Likely |
| 011 | Setup screen says speed control "is off" when on | **verified-integrate** (UI) | Jack has no AP1 setup UI; teslaopen layer owns this. Screen must render live Speed Control state (ties to 001). | Certain |
| 012 | Double stalk-down arms comma 10 s, no disarm | **not-applicable** | No stalk arming in Jack; engagement is stock cruise state. | Certain |
| 013 | Lone stalk-down wraparound arm after 71.6 min | **not-applicable** | No `down_seen` state exists. | Certain |
| 014 | Refused steering frame updates angle baseline | **verified-integrate** (adapted) | Mechanism present, narrower trigger: `steer_angle_cmd_checks_vm` runs at `tesla.h:331` before invalid-type (`~336-340`) and stock-LKAS (`~342-345`) violations, and Autopark violation (`~318-320`) does not stop the check. `lateral.h:218` stores `desired_angle_last`; reset at `lateral.h:229` only fires for the common-check's own violations / controls-not-allowed. So a frame refused only for Autopark/stock-LKAS/invalid-type while controls allowed can move the baseline. Port the fix/ap1-safety ordering (known violations first / reset baseline), with a libsafety test. | Certain (mechanism) / Likely (trigger rate) |
| 015 | Autopark states 8/9/10 not treated as Autopark | **rejected-or-held** | Identical gap: safety latch knows DAS_accState 5/6/7/11 only (`tesla.h` HW1 rx ~190-197), Python same set (`carstate.py:166`). Autopark/Summon stays no-go; capture an Autopark run before widening the set (widening changes forwarding). | Certain |
| 016 | All HW1 rx checksum/counter checks off | **already-covered-by-Jack** | `tesla.h:467-476`: checksum+counter on every HW1 rx msg except BrakeMessage (neither exists); per-message offsets DI_torque1/2 +0xFE, DI_state +0xED, ESP_B speed-group-only checksum (`tesla.h` ~90-115; Python mirror `teslacan.py` offsets incl. MCU_chassisControl 0x218 +0x36). Partial: ESP_B quality flag ignored with comment "values are unknown" (`tesla.h:472-473`) — do not invent QF values; capture to close. | Certain |
| 017 | Panda steer ratio 15 vs Model S 14 | **already-covered-by-Jack** | Safety HW1 params steer_ratio 14.0 / wheelbase 2.96 (`tesla.h` ~303-308), matching `values.py:90-92`. Model S only per Joe, so no per-model flag needed. | Certain |
| 018 | Safety tests thinner than they look | **rejected-or-held** | Better than legacy (HW1 runs stock + longitudinal suites, `safety/tests/test_tesla.py` HW1 classes; checksum/ignition/brake-quality tests exist) but gaps remain: boot Autopark latch (`tesla.h:453`) vs test init, no closed-loop Python+panda heartbeat test, radar A/B stale-point case untested (see fix table), AEB first-frame ordering untested. Held as test-plan items, not blockers to adopting the port. | Likely |
| 019 | CANBUS process-wide mutable global | **already-covered-by-Jack** | `values.py` CANBUS is static (party 0, vehicle 1, autopilot_party 2); no assignment to CANBUS fields anywhere in `car/tesla/` (grep, plain text). | Likely |
| 020 | `vehicle_moving` from cruise state | **already-covered-by-Jack** | `tesla.h:156`: `vehicle_moving = raw_speed != 500` (DI_torque2 0 MPH). | Certain |
| 021 | Panda rx rates unproven on this car | **rejected-or-held** | Jack rates (`tesla.h:467-476`): DAS_control 25, DAS_steeringControl 50, DI_torque2 100, BrakeMessage 50, ESP_B 50, EPAS_sysStatus 25, DI_torque1 100, DI_state 10 Hz. Commit message claims verification against real drives — **unverified claim** for the teslaopen car. Parked census still required; adjust only from capture. | Likely |
| 022 | Panda firmware built from tree, ALLOW_DEBUG | **rejected-or-held** | Transfers in new form: `tesla_longitudinal` safety flag is only honoured under `#ifdef ALLOW_DEBUG` (`tesla.h:446-450`). On a release panda, Python alpha-long ON would set LONG_CONTROL in CarParams while panda ignores it — Python/panda longitudinal mismatch. Panda pin (upstream vs xnor a797998) + debug-build decision is Joe/Evan's; never weaken safety to pass. Speed Control gated off makes this dormant, not solved. | Certain |
| 023 | Branch CI failures (xnor branch) | **not-applicable** | xnor-branch-specific. | Certain |
| 024 | Brake status 0/3 read as released | **already-covered-by-Jack** | `tesla.h:117-130` quality hook: 0x20a valid only for driverBrakeStatus 1/2; BrakeMessage rx check has no `.ignore_quality_flag` (`tesla.h:471`). Note Python `carstate.py:138` still reads `==2` only — panda rx-invalid is the guard; Python copy/alerts should not claim otherwise. | Certain |
| 025 | No dashcam mode without camera | **already-covered-by-Jack** (capture gate) | `interface.py:76`: `dashcamOnly = 0x488 not in fingerprint[autopilot_party] and not docs`; HW1 fingerprint is EPS part number only (`fingerprints.py:71`, single entry `1016704-00-HAA`), no 3-byte protocol-header match. Remaining gate from the issue itself: cold-start capture proving 0x488 is present inside the fingerprint window on a healthy car, else healthy cars land in dashcam (safe, annoying). | Certain (code) / Guessing (cold start) |
| 026 | Single unchecked speed source | **already-covered-by-Jack** | DI_torque2 primary (`tesla.h` ~150-157), ESP_B cross-check via `speed_mismatch_check` (`tesla.h:165-170`). Note direction is reversed vs fix/ap1-rx-integrity (legacy: ESP_B primary + DI check) — Jack's is the upstream form; equivalent defence, do not port the legacy direction. | Certain |
| 027 | NO_OUTPUT strand after ignition/onroad blink | **rejected-or-held** | Pandad-layer mechanism, not in Jack's opendbc; 1.0 pandad behaviour not verified in this audit. Jack's ignition checksum (008) reduces false-ignition triggers but does not fix the strand. Held pending 1.0 pandad read + ignition-blink capture/test. | Likely |
| 028 | Downs in window choose openpilot | **not-applicable** | No stalk-down choice mechanism. | Certain |
| 029 | Stale steer-limited-by-safety flag (upstream) | **rejected-or-held** | Upstream controlsd issue; presence in 1.0 not verified here. Wait for upstream / verify in 1.0 tree. | Guessing |

## Unmerged-fix branches vs Jack

### `fix/ap1-safety` 99a3be5 (4 fixes)

| Fix | Verdict | Evidence |
|---|---|---|
| Refused 0x488 keeps angle baseline | **verified-integrate** (adapted) | Issue 014 above. Legacy trigger was PENDING/BLOCKED; Jack trigger is Autopark / stock-LKAS / invalid-type refusal after `tesla.h:331`. Same ordering fix + test. |
| Lone stalk-down expiry | **not-applicable** | No stalk state in Jack (013). |
| Radar A/B half mismatch dropped | **verified-integrate** | **Bug present in Jack:** `radar_interface.py:70-72` `continue` on Index/Index2 mismatch without deleting `self.pts[i]`; untracked points are deleted (`:74-76`) but mismatched points keep republishing their last position. Jack's own test (`car/tesla/tests/test_tesla.py` `test_hw1_radar_points`) only covers a mismatch on a point that was never tracked, so it cannot catch this. Port the drop + add tracked-then-mismatch test. Affects alpha-long lead selection; steering-only unaffected. |
| Heartbeat count restarts at COMMA latch | **not-applicable** | No PENDING/COMMA latch (004). |

### `fix/ap1-rx-integrity` 5bfd651 (024/026/008; 016/025 were still to-do)

| Item | Verdict | Evidence |
|---|---|---|
| 024 brake status quality | **already-covered-by-Jack** | `tesla.h:117-130`, `:471`. The branch's hook is a copy of Jack's mechanism (its own comments cite PR #4130). |
| 026 DI vs ESP_B cross-check | **already-covered-by-Jack** | `tesla.h:150-170`; direction reversed vs branch, see 026. |
| 008 GTW checksum | **already-covered-by-Jack** | `ignition.h:77-94`; Jack is stricter (bus 0 only vs branch bus 0/1) — see bus-map regression risk in 008. |
| 016 checksum/counter other HW1 rx | **already-covered-by-Jack** | `tesla.h:467-476` + offsets; beyond what the branch attempted. ESP_B QF still ignored (unknown values). |
| 025 dashcam without camera | **already-covered-by-Jack** | `interface.py:76`; cold-start capture gate remains. |

Conclusion: neither unmerged branch should be merged into the Jack-based tree
as-is. Exactly two adapted changes carry over (radar A/B drop, refused-frame
baseline); everything else is either already in Jack or stalk-latch-specific.

## Jack commit-by-commit notes, regressions, unverified claims

### 449dca2 — car port
- Integrate. Model S HW1 only (`values.py:90-96`), angle steering, stock TACC
  default, alpha available. Matches Joe's Model-S-only scope.
- **Fingerprint narrowness [Certain]:** one EPS part number
  (`fingerprints.py:71`). Other HW1 EPS part numbers will be unrecognised
  until added from real FW queries — do not invent entries.
- **001 regression carried [Certain]:** alpha gate ignores `is_release`
  (`interface.py:69-73`); teslaopen layer must gate Speed Control off.
- Unverified on teslaopen car: steerRatio 14.0 "learned", ANGLE_LIMITS
  360° / MAX_ANGLE_RATE 5°/frame (`values.py:135-140`), ACCEL 2.0/−3.48 and
  jerk ±4.9 (`values.py:143-146`) — commit-message claims ("EPS faults at
  12", "ACC faults at 5.0"), no route data in tree. Treat as starting points,
  validate parked/rolling; do not loosen.
- `invalidLkasSetting` from MCU_latControlEnable (`carstate.py:204`),
  seatbelt SDM1/RCM fallback (`interface.py:62-64`), Autopark exclusion via
  DAS_accState (`carstate.py:164-167`) — all coherent with legacy knowledge.

### b2ef4ef — safety
- Integrate. HW1 flag on upstream Tesla mode; Model 3/Y handlers skip HW1
  (0x145 collision handled); 2-bit DAS_steeringControlType.
- Flags: refused-frame baseline (014), ELK type 3 (009), Autopark 8/9/10
  (015), ESP_B QF ignored (016 partial), ignition bus-0-only (008),
  ALLOW_DEBUG longitudinal gate (022).
- **Unverified assumption [Likely]:** HW1 EPAS_sysStatus (0x370) is parsed
  with the EPAS3S layout (angle/handsOn/eacStatus/eacErrorCode bit positions,
  `tesla.h` rx hook ~203-216) at 25 Hz rx rate. Plausible (same message
  family) but not capture-verified on the teslaopen car in this audit.
- Boot state assumes Autopark (`tesla.h:453`) until first DAS_control —
  fail-safe direction; parked check that it clears.

### 1ebaab4 — Bosch radar
- Integrate with the A/B-mismatch fix. Detection via camera-to-radar 0x199 on
  bus 1 (`interface.py:67`, `radar_interface.py` BOSCH_RADAR_CAN_ADDR),
  32 points A/B, 10 Hz.
- **Unverified claims:** "~5 s radar start", "98.7–98.9% vision leads
  radar-matched over two drives", TeslaRadarSguInfo 6 bytes — commit message
  only, no route in tree.
- Fault handling covers RADC_HWFail/SensorDirty only; no Valid/SGU-fail
  point gating seen in `radar_interface.py` _update. Held: capture/DBC check
  before alpha-long relies on radar leads.

## AEB: stock keep/disable mechanism and toggle design (Joe's item)

### Verified mechanism in Jack @995ab77

- State: `safety.tesla_stock_aeb = (DAS_aebEvent == 1)` from camera
  DAS_control (0x2b9) on bus 2 (`tesla.h:273-277`); Python mirrors it as
  `stockAeb` (`carstate.py:198`). Values 2/3 (fault/SNA per KB DBC cite) do
  **not** set the flag.
- Forwarding (`tesla.h:395-415` fwd hook, bus 2, not Autopark):
  - **Speed Control OFF** (not longitudinal): camera DAS_control is **never
    blocked** → stock TACC and stock AEB both reach the car untouched.
    [Certain]
  - **Speed Control ON** (longitudinal): camera DAS_control blocked
    **except while `tesla_stock_aeb`**, when it is forwarded; simultaneously
    openpilot TX of DAS_control is refused while stock AEB active
    (`tesla.h:353-358`) and any openpilot frame with `aebEvent != 0` is
    always refused (`tesla.h:347-351`). Net: stock AEB pre-empts openpilot
    longitudinal. This is the `interface.py:69` "Stock AEB is kept" claim,
    and the code does implement it. [Certain]
  - 0x209 (DAS_longControl, parallel AEB path per KB) is not special-cased
    in Jack's fwd hook, so it is forwarded by default in both modes.
    [Certain from fwd-hook code; 0x209's role is KB-sourced, Likely]
- Same structure as legacy/xnor (KB: legacy fwd hook blocks 0x2b9 only with
  longitudinal opt-in and never under stock AEB; 0x209 forwarded by
  default). Jack is not a regression here; he inherits the known caveats:
  - **First-frame ordering [Likely]:** forwarding decision uses state set by
    the rx hook; whether the first AEB_ACTIVE frame itself is forwarded
    depends on panda rx/fwd ordering, unproven in both trees (KB flags the
    identical limitation in legacy). At 25 Hz DAS_control, worst case is
    one frame (~40 ms) of AEB command delayed in Speed-Control-ON mode.
  - **AEB fault values suppressed in long mode [Certain]:** aebEvent 2/3
    frames are blocked like normal DAS_control when longitudinal is on, so
    the car may not see camera AEB-fault signalling. In Speed-Control-OFF
    (Joe's default) nothing is blocked, so this does not arise.
  - Relay malfunction blocks all forwarding including AEB (generic panda
    behaviour, KB-verified for legacy; assumed same upstream) — parked
    relay fault = stop, unplug.
- No issue in 001–029 is AEB-specific; AEB appears via 001 (stale alpha
  replaces DAS_control) and 009 (ELK, steering side). Honest UI copy:
  Speed Control ON = "Tesla AEB is kept and pre-empts openpilot braking
  (not guaranteed; first-frame ordering unproven)", **not** "AEB off"
  (supersedes earlier decided copy, per PORT-STATUS-AP1.md).

### Can a user toggle "Tesla AEB on/off" (default ON) be built without weakening panda safety?

Split by mode — the answer differs:

1. **Speed Control ON + AEB OFF: implementable in panda, but it is a
   deliberate safety-system disable.** Mechanism: a new safetyParam flag
   (default unset = AEB kept) that makes the fwd hook block camera
   DAS_control even during `tesla_stock_aeb`, and block 0x209. No limit is
   loosened and openpilot still cannot command AEB (`aebEvent != 0` TX
   refusal stays), so it does not weaken *panda's* enforcement envelope —
   but it removes the car's own emergency braking while openpilot controls
   speed. That needs Joe's explicit product decision, plain UI copy
   ("Tesla emergency braking: ON/OFF — OFF means only openpilot brakes"),
   default ON, offroad-only change, and it only matters in the already
   gated-off alpha mode. Recommend: do not ship until Speed Control itself
   ships; design the flag now, default kept.
2. **Speed Control OFF + AEB OFF: NOT implementable by forwarding alone.**
   Camera DAS_control carries stock TACC as well as AEB; blocking it kills
   Tesla cruise too. The panda fwd hook can only forward/block whole
   frames — it cannot rewrite `aebEvent` to 0 and fix counter/checksum.
   Options, all needing research/capture first:
   - A Tesla-side setting signal (touchscreen AEB on/off → some MCU/GTW
     message). **Unknown — do not invent.** Capture: toggle AEB in the
     car's UI parked, diff CAN (candidates to watch: MCU_chassisControl
     0x218, GTW_carState, DI_aebState if present).
   - Blocking only 0x209: insufficient if AEB also acts via DAS_control;
     0x209's exact role on HW1 is KB-asserted, not capture-proven here.
   - Frame synthesis in panda (intercept, modify, re-checksum): new TX
     authority in safety code, counter continuity risk — reject unless
     evidence forces it.
   Research needed before any promise: parked capture of AEB UI toggle
   (if the car exposes one), 0x209 presence/role census, DI_aebState
   passive A/B plugged vs unplugged (KB gate), DAS_aebEvent value census.
   Never provoke AEB to test; passive checks only.
3. **AEB ON (default) needs no toggle work** — it is Jack's behaviour in
   both modes today. The UI item to ship first is a *status* line
   ("Tesla emergency braking: kept") driven by mode, not a switch.

## UI-tuneable options (Joe's design principle)

Principle: every feature tuneable in UI, plain names, safe defaults, units,
live-apply where feasible, safety bounds in code. Applied to Jack's
hardcoded behaviours — teslaopen layer owns the UI; panda bounds stay in code.

### Should become UI options (our layer, safe defaults)

| Option (plain name) | Default | Units / range | Live-apply | Bounds in code |
|---|---|---|---|---|
| openpilot Speed Control (gas + brake) | OFF | on/off | Offroad / parked only (safetyParam change) | Alpha gate + 001 consent; panda accel/jerk limits unchanged |
| Tesla emergency braking (AEB) | ON (kept) | on/off | Offroad only; only meaningful with Speed Control ON (see AEB section) | Default kept; openpilot can never command AEB |
| Following distance / gap | Stock-like | seconds or car lengths | Live | Planner-level, within longitudinal safety limits |
| Acceleration / braking curves (driving feel) | Conservative | m/s², m/s³ shown | Live | Clamped to CarControllerParams ACCEL 2.0/−3.48, jerk ±4.9 (`values.py:143-146`) and panda LONG limits (`tesla.h` ~309-313) — UI can only narrow, never widen |
| Lane position preference (left/right) | Centre | cm offset | Live | Safe bounds in code, yields to obstacles/oncoming (existing driving-prefs work) |
| Steering smoothness / angle rate feel | Jack default | deg/s shown | Live | Clamped ≤ MAX_ANGLE_RATE 5°/frame (`values.py:139`) and panda VM angle limits |
| Radar use for lead following | On if detected | on/off | Parked | radarUnavailable detection stays automatic (`interface.py:67`) |
| Stock Autosteer setting reminder / invalid-LKAS alert | On | on/off (alert only) | Live | `invalidLkasSetting` detection itself not optional |
| Dashcam-only behaviour when camera not seen | On | on/off | Parked | Fingerprint/dashcam gate (`interface.py:76`) stays; UI explains, does not override recognition |

### Must NOT be user-tuneable (safety bounds, code-only)

- Panda angle/rate/lateral-accel/jerk limits, steer ratio 14.0 / wheelbase
  vehicle model (`tesla.h` HW1 params, `values.py:92`) — wrong values
  silently widen the envelope.
- Accel min/max and jerk hard caps in panda (`tesla.h` LONG limits);
  UI curves clamp inside them only.
- RX checksum/counter/quality checks, speed cross-check threshold,
  brake-status quality (016/024/026) — integrity checks are not preferences.
- GTW ignition checksum/counter (008); dashcam/fingerprint recognition (025).
- Stock-LKAS / Autopark TX refusal, ELK forwarding policy (009/015) —
  design decisions, not toggles, until capture-proven.
- `aebEvent != 0` TX refusal (openpilot commanding AEB) — never.
- ALLOW_DEBUG / longitudinal safety flag handling (022) — build decision.
- Angle limit 360° EPAS fault bound (`values.py:135-139`) as a *maximum*;
  UI may only choose a lower comfort limit.

## Open gates before this port drives

1. Joe's explicit go-ahead to process/build/test the upstream+Jack trees
   (security gate), then run opendbc safety + car tests; port the two
   verified-integrate safety fixes with tests.
2. Parked census on teslaopen car: bus map (GTW bus 0?), message
   length/rate table vs `tesla.h:467-476`, 0x488 cold-start presence,
   0x209 presence, EPAS 0x370 layout sanity, boot Autopark latch clears,
   passive AEB availability plugged vs unplugged.
3. Speed Control stays gated off (001) until alpha path + AEB copy +
   ALLOW_DEBUG/panda-pin decision (022) are settled.
4. Honest copy: wheel hold (002), calibration floor (010), live Speed
   Control state (011), ELK not intact (009), AEB kept-not-guaranteed.
