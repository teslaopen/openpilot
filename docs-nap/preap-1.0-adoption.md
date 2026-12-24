# Pre-AP on openpilot 1.0 — BLOCKED / experimental, informed testers

Status: **BLOCKED for general use / experimental.** Not a finished release
and not a hard do-not-install: this branch is for informed testers who
understand the limits below, do the parked checks first, and report back
what they find. If you are not going to do the parked checks and report
back, do not install this. The live install remains `teslaopen/preap`.

## What changed in this adoption

- **Panda vendored in-tree** (`panda/`, 206 files) from BogPilot
  `bogpilot-1.0-testing` @ `304c8b36ed54dd4a20563ccd62f8402e11ba5e31`,
  replacing the NotAutopilot/panda submodule pin, which was wire-incompatible
  with openpilot 1.0 pandad. Source only: BogPilot's prebuilt firmware
  (`panda/board/obj/*.bin.signed`, built with their safety code) and their
  frozen external-black-panda safety snapshot
  (`panda/board/black_panda_safety_0112/`) are **not** included. Firmware
  builds on device from this tree plus the opendbc safety headers below
  (no `prebuilt` marker on this branch, debug install). Never flash a
  BogPilot prebuilt on this branch: its stalk rule differs (below).
- **opendbc pinned** to therotherman/opendbc `preap-1.0`
  `292587102ac45f79fe44a47a3673fc19afefce71` (`.gitmodules` branch
  `preap-1.0`), replacing the 0.11-era `preap-acc` pin. That branch carries
  the Python car interface (`opendbc/car/tesla/preap/`: engagement FSM,
  stalk-ACC, stock-CC spoofer, pedal, virtual DAS, radar), the safety port
  (`opendbc/safety/modes/tesla_preap.h`), and its own
  `PREAP-1.0-PORT.md` with parked checks. `therotherman/opendbc` is kept;
  nothing there was deleted.
- **Safety model:** stock `SafetyModel.tesla` with safetyParam flag **32**
  (`TESLA_FLAG_PREAP`) selecting the pre-AP hooks. No new SafetyModel enum
  value, no `teslaPreap @39` ordinal. Optional `rx_all` hook in
  `safety_hooks` (GTW radar emulation, gated by radar flag + ignition +
  fixed table). Lower param bits: 1 = pedal, 2 = radar emulation,
  4 = radar behind nosecone, 8 = stalk ACC.
- **Recognition fail-closed (audit S1):** `NAPForcePreAP` is persistent,
  no default, and manager/settings never set it. Guided setup
  ("Pre-autopilot software flash" in Settings > Steering) asks the
  driver to confirm this is a pre-AP car and only then writes it; without
  that opt-in a pre-AP fingerprint is dashcam-only (no steering/stalk TX).
  Autospeed on pre-AP additionally requires a fitted pedal/iBooster
  (brake authority), no-brake follow gap floor is 2.0 s, and lane offset
  hard-zeros on steering override.
- Kept from teslaopen: guided setup, driving-feel settings, mici (comma 4)
  parity, stalk-tap following, no-pedal = no pedal calibration required,
  debug install. BogPilot's Comma-Pedal longitudinal and their
  `tesla_ap1/preap` Python interface were **not** adopted; our interface
  above is the one wired to this UI.

## BogPilot claims, independently verified at 304c8b36

| Claim | Verdict | Evidence |
|---|---|---|
| Pre-AP safety ported to openpilot 1.0 | Yes | `opendbc_repo/opendbc/safety/modes/tesla_preap.h`, `docs/tesla/PREAP_PORT.md`; README says 1.0 / AGNOS 20.8 test branch |
| panda + opendbc vendored in-tree, no gitmodules | Yes | No `.gitmodules`; `panda/`, `opendbc_repo/`, `msgq_repo/`, `tinygrad_repo/`, `rednose_repo/` are trees (4,858 files total). We vendor only `panda/`; opendbc stays a submodule pinned above |
| panda health.h `flags_pkt` | Yes | `panda/board/health.h:23` `uint16_t flags_pkt;` — matches 1.0 pandad (`pandad.cc` reads `health.flags_pkt`) |
| CRC SPI | Yes | `panda/board/drivers/spi.h:20-22,51,124,142` crc32 request/response; `panda/python/spi.py:166,188` |
| Pre-AP SAFETY_TESLA flag 32 | Yes, named `TESLA_FLAG_PREAP 32U` | `opendbc_repo/opendbc/safety/modes/tesla_preap.h:19`; `SAFETY_TESLA 10U` in `declarations.h:19` |
| `rx_all` optional hook at declarations.h:241 | Yes, exact line | `opendbc_repo/opendbc/safety/declarations.h:241` |
| `test_tesla_preap.py` | Yes | `opendbc_repo/opendbc/safety/tests/test_tesla_preap.py` (+ 10 sibling preap safety suites) |
| Stricter than NAP | Partly / by design | e.g. stalk TX cancel-only (below), fresh-pull gate, pedal raw cap. Not uniformly stricter: brake-steer latch deliberately keeps steering through a brake press |
| MIT, credit BogPilot/NAP/Tinkla | Yes | Their `LICENSE` credits FrogPilot/openpilot, NAP, Tinkla/BogGyver under MIT; notices kept here (root `LICENSE`, `panda/LICENSE`) |

## teslaopen divergence: bounded stalk-tap allowance (ours, deliberate)

BogPilot's panda blocks stalk `0x45` TX except CANCEL
(`tesla_preap.h:467-472` in their tree). That kills teslaopen's no-pedal
following, where comma taps the stock cruise set speed down/up and the car
slows with regen (no throttle, no brake). We keep our allowance, bounded
in both layers, in therotherman/opendbc `preap-1.0`:

- **Panda** (`opendbc/safety/modes/tesla_preap.h`, stalk TX hook): CANCEL
  (1) always; engage SET_ACCEL (16) only while controls allowed; speed
  steps are one-unit only — DECEL (32) down / SET_ACCEL (16) up while
  cruise is ENABLED — and require the stalk-ACC flag (param bit 8, set
  only when follow-lead is opted in and no pedal), controls allowed,
  cruise ENABLED, bus 0, and a 200 ms rate limit. Five-unit detents
  (4/8) and MAIN (2) spoofs are never allowed.
- **Python** (`opendbc/car/tesla/preap/stalk_acc.py`): never steps above
  the driver-set maximum, never below ~18 mph / 29 kph, one unit at a
  time (0.5 s down / 0.7 s up intervals), readback-verified against
  DI_cruiseSet, and driver stalk/gas/brake/cancel stops stepping.
- **Driver-max in panda:** not enforced there, because panda cannot know
  the driver maximum — DI_cruiseSet is the current set speed, not the
  max, and spoofed stalk frames echo back indistinguishably from driver
  frames. Python enforces the max; panda enforces value/flag/controls/
  cruise/rate. This is a known limit, listed below.
- Cancel echo window ≤600 ms remains (counter-deduped); brake-steer
  behaviour is deliberate: brake alone may leave steering on — push the
  stalk away or steer firmly to turn it off.
- Safety tests: `opendbc/safety/tests/test_tesla_preap.py`
  (`test_stalk_spoof_gates`, `test_speed_steps_rate_limited_and_cruise_gated`,
  cancel-echo tests) in the pinned opendbc.

## Informed-tester path

1. **Parked checks first, car on, in Park** (full list in the pinned
   opendbc `PREAP-1.0-PORT.md`): panda safety reads back tesla + param 32
   (+ feature bits); ignition follows GTW 0x348; EPAS 0x370 checksum is
   enforced — immediate exit on engage means stop and report, do not
   disable the check; stalk pull in Park engages steering only (the car may
   refuse to steer there), reverse shows "Steering Paused in Reverse" and
   leaves the wheel alone, push away cancels in every gear, hands-on
   disengages; steering mode transitions parked, wheels straight, small
   angles; pedal cars confirm passthrough and gas override; radar cars
   confirm GTW traffic stops when the car sleeps. Confirm guided setup
   asked you to confirm a pre-AP car before anything engaged.
2. **First drive:** empty road, low speed, hands on, foot ready. Lateral
   only first (pedal/stalk-following off), then longitudinal separately.
3. **Report back:** car year, EPAS firmware if known, pedal/radar fitted
   or not, safety param, what passed/failed, route log.

## Known limits

- **No braking, no AEB, no blind spot check.** Lane changes need the signal
  and a push on the wheel. A setting behind a crash warning starts them on the
  signal alone (`engagement.md`). An experimental setting steers turns below
  20 mph; it can run wide or go straight. Pedal mode is
  regen-only decel; stalk following taps cruise set speed (never above
  your set maximum in Python, ~18 mph floor), cancels cruise for full
  regen when it has to slow hard, and cannot brake, stop, or hold. It
  slows for red lights it sees but can miss them. Brake pedal is always
  yours.
- Not validated on a car. Panda firmware builds on device; if the build
  or flash fails, stop and report — do not substitute a BogPilot prebuilt.
- EPAS checksum/counter enforced in panda; other RX checksums ignored
  until verified per firmware. GTW emulation fail-closed on length
  mismatch. `maxLateralAccel` is a placeholder, not measured on pre-AP.
- Remaining before any general release: bench/parked validation above,
  on-car stalk-following readback (DI_cruiseSet movement), comma 4
  pre-AP confirmation, and a measured lateral limit.

## Credits

BogPilot (panda vendoring + flag-32/rx_all design), NotAutopilot,
Tinkla / BogGyver, comma.ai openpilot. MIT; see `LICENSE` and
`panda/LICENSE`.

## robot#2 independent check — 2026-12-21 17:40 PST

Heads at check: preap-1.0 cd7479ac, preap bfc2f1ce, ap1-1.0 fc958163
(all moving; verify with ls-remote before working).

Warnings / fixes for coordinator (from AGENT-WORK-CHECK-2026-12-21):
- ap1-1.0: README needs teslaopen banner + pointer to AP1.md before
  general tester announcement. Speed Control off / AEB on verified in
  params_keys.h defaults at c33dc9b89.
- BogPilot adoption caveats: brake-steer latch (brake != disengage),
  firmware emits 0x2B9 VIN, DEBUG signing/in-tree debug key decision,
  comma 4 pre-AP untested, pedal-only regen longitudinal.
- Cancel echo <=600ms and driver-max Python-only (above) remain the
  stalk-following risks to prove parked: cancel-at-100ms test, DI_cruiseSet
  readback on car.
- Live preap remains tonight's GO path; preap-1.0 stays informed-tester
  experimental until parked checks pass on a real car.
- Evidence method: read-only API/diffs at exact SHAs, 0 tests run by
  robot#2 (cloned trees execution-flagged). Coordinator: run safety suite
  test_tesla_preap.py + py_compile and report counts here.
