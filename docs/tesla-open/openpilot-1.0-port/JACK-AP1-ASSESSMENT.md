# JackStromberg AP1-on-1.0 assessment (2026-12-19)

Commits inspected: jackstromberg/openpilot `tesla-ap1` 17d3d20; JackStromberg/opendbc
`tesla-ap1` 995ab77 (Tesla commits 449dca2, b2ef4ef, 1ebaab4, all Jack Stromberg,
2026-11-30). Compared vs teslaopen ap1 8e87337 (0.11.1 base) and briefing rules.

## Verdict: ADAPT (adopt his opendbc port as base, re-add our layer)

His openpilot tree is stock 1.0 + submodule pin only [Certain: diff vs 5df3948
"release: openpilot 1.0" is `.gitmodules` + `opendbc_repo`]. All AP1 work is in
opendbc, upstream style: 3 commits, ~800 lines + tests, written as if for upstream
PR (checksums/counters verified against real drives per commit message).

## 1. Completeness
- Platform: Model S HW1 2014-16 only (`values.py:90-96`), wheelbase 2.960,
  steerRatio 14.0 learned. **No Model X HW1** [Certain].
- Fingerprint: EPS part number via FW query (`values.py:99-118`); dashcamOnly if
  no 0x488 camera message (pre-AP cars sharing EPS fw) (`interface.py:76`).
- CarState: DI speed/gas/gear/cruise, BrakeMessage, SDM1/RCM seatbelt, Autopark/
  Summon exclusion via DAS_accState, invalidLkasSetting from MCU_latControlEnable.
- Lateral: angle control (`interface.py:24`), ANGLE_LIMITS 360 deg, MAX_ANGLE_RATE
  5 deg/frame (EPS faults 12 at standstill) (`values.py:136-140`).
- Longitudinal: alpha available, default stock TACC; alpha keeps stock AEB
  (safety forwards camera DAS_control during AEB) (`interface.py:70-74`).
  ACCEL 2.0/-3.48, jerk ±4.9 (ACC faults 5.0) (`values.py:143-146`).
- Radar: Bosch radar private CAN on bus 1, radarUnavailable if absent
  (`interface.py:65-66`); radar_interface + generated DBC.
- Safety: HW1 flag on upstream Tesla mode (`safety/modes/tesla.h`, +195 lines):
  DI speed cross-checked vs ESP_B, BrakeMessage, 2-bit DAS_steeringControlType,
  GTW_status ignition w/ checksum+counter (`safety/ignition.h`), angle limits.
  Tests run HW1 through stock + longitudinal suites (`test_tesla.py` +204).
  Notably this already includes several fixes our unmerged therotherman/opendbc
  branches carry (ESP_B cross-check, GTW checksum) [Likely, from commit msgs].
- Harness: camera intercept, party bus + radar bus 1. Defog/IGN are harness-box
  electrical, not software; ignition from CAN. Same mirror-intercept assumption
  as ours [Certain].

## 2. Autospeed interaction
Default: openpilotLongitudinalControl=False, so CC.longActive never true
(`controlsd.py:102` in his tree); autospeed planner output is not actuated,
stock TACC drives speed, openpilot steers. No stoplight stopping claim possible
in default config; UI is stock 1.0 (stop-line bar may display - cosmetic only,
must verify copy on device). Alpha-long ON: autospeed actuates incl. red-light
stops, bounded by ACCEL/jerk limits above + safety. That is the payoff path and
the risk path: alpha gating copy must say so plainly.

## 3. Gaps vs our ap1 (re-add list)
- Driving-feel prefs (lane offset/gap/accel/brake) - port to 1.0 planner/UI.
- Developer update history + maneuver description; update-dialog scroll fix
  (check if 1.0 fixed upstream first).
- AP1 guided setup UI + setup-state tests; extra-cameras check.
- Model X HW1 (ours untested too; his absent entirely).
- Our unmerged opendbc safety/RX fixes: diff against his safety mode item by
  item (issues 001-029) before assuming covered.
- AP1.md docs, honest UI copy (no stoplight claim on stock TACC).

## 4. Provenance/licensing
opendbc/openpilot MIT. His commits are original upstream-style work (not a
Tinkla/xnor copy-paste; message layouts necessarily overlap - same car).
Keep his authorship on cherry-picked commits; credit in RELEASES/AP1.md.
Consider upstreaming / coordinating with him rather than silent fork [decision].

## 5. Adoption plan
1. Branch `ap1-1.0` on teslaopen/openpilot from upstream v1.0 tag; .gitmodules
   opendbc -> teslaopen/opendbc (create it; therotherman/opendbc stays for
   live ap1/preap pins - do not delete).
2. teslaopen/opendbc branch `ap1-1.0`: upstream master + his 3 commits
   (cherry-pick, attribution intact) + our safety-fix deltas after audit.
3. Re-add our layer (section 3) in small commits; py_compile + opendbc safety
   tests (gcc libsafety compile per briefing; pytest needs venv setup).
4. On-car checklist: fingerprint on S HW1, dashcamOnly false, steering angle
   rate/no EPAS fault, stock TACC engage/disengage, brake override, Autopark
   exclusion, radar lead, alpha-long only after stock path validated, autospeed
   stop-line behavior observed not trusted, defog/12V meter checks unchanged.
Risks: single-author port, route data unknown; Model X absent; alpha-long +
autospeed braking authority new on HW1; panda pin (upstream vs xnor-tech/panda
a797998 in briefing) must be reconciled - never weaken safety to pass.
