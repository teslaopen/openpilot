# Field reports: what owners and developers reported, checked against this code

Swept 2026-12-18 by Claude. Code checked: openpilot 7179e07 (teslaopen/openpilot `ap1`, same commit as therotherman `ap1` and `ap1-autospeed-1.0`), opendbc 95420ad (its submodule pin), preap a845de2 with opendbc aaa8953.

Each row: what was reported and where, whether it touches this code, and a confidence tag. [Certain] means read in the code or the source itself; [Likely] means strong inference; [Guessing] means a gap. Rows that apply have an issue file. Car-side items are at the end as checks to do on the car.

Sources were read on the page or through the GitHub API, not from search snippets. Discord was not searched (not public). Reddit returned nothing usable for AP1 + openpilot in this sweep.

## Count

27 reports. 12 touch this code (9 ap1 only, 1 preap only, 2 both). 8 are car-side or device-side checks. 7 are already handled or do not apply.

## Reports that touch the code

| # | Report and source | Applies to | Where in the code | Verdict | Issue |
|---|---|---|---|---|---|
| R1 | Upstream HW1 port checks checksum and counter on every rx message except BrakeMessage, with per-message offsets (DI_torque1/2 +0xFE, DI_state +0xED, ESP_B group checksum). Validated on one real route. [opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130), commit b2ef4ef | ap1 | `tesla_legacy.h:408-416` ignore every checksum and counter | Applies [Certain]. Gives a sourced fix path for 016 [Likely the formulas fit this car] | 016 |
| R2 | Same PR: GTW_status ignition (0x348) checks its checksum as well as the counter, "because 0x348 overlaps with PSA" | ap1 | `opendbc/safety/ignition.h:111-121` counter only, bus 0 or 1 | Applies [Certain]. Sourced fix path for 008 | 008 |
| R3 | Same PR: BrakeMessage valid only when driverBrakeStatus is 1 or 2 | ap1 | `tesla_legacy.h:96-99`, `:412`; `carstate.py:211` | Applies [Certain] | 024 |
| R4 | Same PR: dashcam mode when the camera's 0x488 is absent, since a Model S without Autopilot can share EPS firmware | ap1 | `interface.py` legacy path, no check | Applies [Certain]; needs a cold-start capture | 025 |
| R5 | Same PR: speed from DI_torque2 cross-checked against ESP_B; "moving" from DI_torque2 | ap1 | `tesla_legacy.h:84-88`, `:114` | Applies [Certain] | 026, 020 |
| R6 | Same PR: panda uses steer ratio 14 for HW1 S | ap1 | `tesla_legacy.h` steering params use 15 | Supports Claude's 017 position [Likely]; X shares the flag | 017 |
| R7 | HW1 owner log: panda set to teslaLegacy, then stuck in noOutput for the drive; "Steering Assist Temporarily Unavailable". [SunnyPilot-TeslaHW1 #3](https://github.com/P6g9YHK6/SunnyPilot-TeslaHW1/issues/3) | ap1, preap | `pandad.cc:260-263`, `panda_safety.cc:5-18` | Code path exists here [Certain]; trigger unknown [Guessing] | 027 |
| R8 | Two quick downs just after a single pull can choose openpilot (found while checking Gemini's UI notes) | ap1 | `tesla_legacy.h:38-66` | By design, driver must know [Certain] | 028 |
| R9 | `steer_limited_by_safety` compares against stale carOutput. [openpilot #39493](https://github.com/commaai/openpilot/issues/39493) | ap1, preap | `controlsd.py:182` | Applies [Likely], upstream | 029 |
| R10 | Pre-AP safety accepted any cruise-stalk value (0x45) while disengaged. [NotAutopilot/openpilot #35](https://github.com/NotAutopilot/openpilot/issues/35), tested at cc39c7f | preap | opendbc aaa8953 `tesla_preap.h:515-545` | Already fixed on preap: cancel always, engage only with controls, speed steps gated and rate-limited, tested in `test_tesla_preap.py:637-667` [Certain]. Idle (0) frames are refused, which only blocks a frame | none |
| R11 | Autopark assumed active at boot breaks safety replay. [opendbc #2768](https://github.com/commaai/opendbc/issues/2768) | ap1 | `tesla_legacy.h:362` | Applies to tooling only [Certain]; Robot's Block 3d covers the boot test | none (tooling) |
| R12 | Light braking (-0.4 to 0 m/s²) ignored through DAS_control because set speed sits too close to current speed. [opendbc #3567](https://github.com/commaai/opendbc/issues/3567) | ap1 with speed control only | `teslacan_legacy.py` create_longitudinal_command sets speed from v_ego | Applies only with experimental speed control, which is NO-GO [Likely same pattern] | none (NO-GO feature) |

## Already handled, or does not apply

| # | Report and source | Verdict |
|---|---|---|
| R13 | High angle rate fault on a fast override. [opendbc #2174](https://github.com/commaai/opendbc/issues/2174) | Handled: `tesla_legacy.h:79` and carstate disengage on EAC_ERROR_HIGH_ANGLE_RATE_SAFETY [Certain] |
| R14 | Tesla faults above 3 m/s². [opendbc #1760](https://github.com/commaai/opendbc/issues/1760) | Handled: panda max is 2.0 m/s² [Certain] |
| R15 | Set speed can be 0. [opendbc #1909](https://github.com/commaai/opendbc/issues/1909) | Handled: carstate floors it at 1e-3 [Certain] |
| R16 | Blocked TX during gas override. [opendbc #2766](https://github.com/commaai/opendbc/issues/2766) | Only with speed control (NO-GO) [Likely] |
| R17 | Python autopark state should read every DI_state frame and keep `cruise_enabled_prev` without Autopark. [opendbc PR #4118](https://github.com/commaai/opendbc/pull/4118), commit 66f2eed | HW1 reads Autopark from DAS_control at 25 Hz, so one frame per 100 Hz update; the prev change makes no difference to the latch in single-frame updates [Likely]. Only a late card loop could hide a one-frame Autopark blip [Guessing] |
| R18 | Cold model load stalls controlsd, cruise fault on Tesla. [openpilot #39001](https://github.com/commaai/openpilot/issues/39001) | Closed upstream; this tree loads with `load_oob` [Likely fixed in the 1.0 base] |
| R19 | Model 3 DI dropped cruise to UNAVAILABLE in a highway curve. [openpilot #37795](https://github.com/commaai/openpilot/issues/37795) | Car-side; on HW1 an unavailable cruise just ends the engagement (`tesla_legacy.h` cruise states), safe [Certain] |

## Car-side and device checks (code cannot fix these)

| # | Report and source | Check on the car |
|---|---|---|
| C1 | AP1 "Autopilot features temporarily unavailable", DI_w124, cured by radar realignment; once by filing the bumper where it touched the radar. [TMC thread 297085](https://teslamotorsclub.com/tmc/threads/autopilot-features-temporarily-unavailable-ap1-been-like-this-for-over-a-week.297085/) | Stock TACC and Autosteer must work unplugged first (already in AP1.md) |
| C2 | Model S steering assist motor bolts corrode and break, recall 18V204. [NHTSA via Justia](https://auto-recalls.justia.com/tesla/model-s/2015/18v204000) | Check by VIN (already in AP1.md) |
| C3 | **Model X 2015-16**: same bolt problem, recall 20V062, about 14,113 cars, "reduction or complete loss of power steering assist". [Justia 20V062000](https://auto-recalls.justia.com/tesla/model-x/2015/20v062000) | New: check by VIN before any Model X parked test. Not yet in AP1.md |
| C4 | Fingerprint got zero ECU responses on one boot (device thermal critical), dashcam until restart. [SunnyPilot-TeslaHW1 #4](https://github.com/P6g9YHK6/SunnyPilot-TeslaHW1/issues/4) | Already in AP1.md (heat, plugs, ECU response count) |
| C5 | comma four stuck on the logo after installing an AP1 fork, 2016 S. [SunnyPilot-TeslaHW1 #5](https://github.com/P6g9YHK6/SunnyPilot-TeslaHW1/issues/5) | comma four is not validated here (AP1.md) |
| C6 | AP1 car without an active TACC licence; owner asks if longitudinal works. [opendbc #4197](https://github.com/commaai/opendbc/issues/4197), no answer | This branch needs working stock TACC (AP1.md, guide step 2) |
| C7 | Front camera replaced, "driver assistance features unavailable" kept returning after two calibrations. [TMC thread 98429](https://teslamotorsclub.com/tmc/threads/is-it-possible-to-recalibrate-ap1-without-going-to-a-service-center.98429/unread) | After any windshield or camera work, prove stock Autosteer before plugging in |
| C8 | Pre-AP: the factory EPAS wire in the frunk is a single point for power steering; one owner rebuilt it. [TMC thread 153949 p6](https://teslamotorsclub.com/tmc/threads/what-is-open-pilot.153949/page-6). NAP wiki: original comma 3 stops before openpilot on nap-release; a loose USB-C is a common "car offline" cause; fast green LED means bad firmware. [notautopilot.com wiki](https://notautopilot.com/wiki/hardware/comma-device) | preap: check the EPAS harness and the USB-C seat parked |

## Not read (and why)

- github.com issue pages for NotAutopilot #35 comments and opendbc PR #4118 review: the page fetch was rate-limited; bodies came from the GitHub API instead, comments were not read.
- Discord: not public.
