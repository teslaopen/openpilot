# AP1 Gemini audit — recovered 2026-12-16

Provenance: recovered from chat transcript, not byte-verified verbatim. Source: long user message beginning 'Code-first audit of therotherman/openpilot@6ccc6aba', read via chat.read_messages limit 5 on 2026-12-16. Tool output cannot be byte-verified against the original paste, so this is not claimed as verbatim. Report body reproduced as exactly as possible below.

---

Code-first audit of `therotherman/openpilot@6ccc6aba` and `therotherman/opendbc@164418b5` confirms the prior audits' core conclusion—the dominant risk in default configuration is silent loss of steering (TACC active, camera `0x488` blocked, openpilot unable to steer or cancel) or an unintended stale-param longitudinal activation—and uncovers **six additional code-proven defects** missed by Audits 1 and 2, including a potential **CAN-ignition address collision on the HW1 Bosch radar bus (`0x348` inside the Bosch radar ID span)**, a **test harness flaw (`init_tests()` wiping `safety.tesla_autopark`)**, an **unbounded `uint32_t` wraparound bug in `tesla_hw1_down_seen**`, a **refutation of Audit 2's claim that Python cannot trigger `desired_angle_last` poisoning in `PENDING**`, a **static `CANBUS` global-state hazard**, and an **infinite stale-radar return path on empty `can_strings**`.

---

## 1. Findings Ranked by Driving Risk

Severity tags note whether each finding is **NEW** (missed by Audits 1 & 2), **CONFIRMED**, or **REFINED/REFUTED** relative to the handoff.

### Risk 1 — CRITICAL / HIGH (NEW): Sole ignition source (`GTW_status` `0x348`) is unverified on 2014 AP1 and listens on HW1's Bosch radar bus (bus 1)

* **Location:** `opendbc/safety/ignition.h:108-121`; `opendbc/car/tesla/radar_interface.py:12-15,50`; `opendbc/dbc/generator/tesla/tesla_radar_bosch.py:46`; `openpilot/selfdrive/pandad/pandad.cc:259-263`; `AP1.md:50`
* **Concrete scenario:** Because the AP1 harness leaves `IGN` unused, CAN ignition on `0x348` (`GTW_status`) is the **only** ignition signal keeping the comma 3X onroad and the harness relay open. `ignition.h:111` matches `0x348` (decimal `840`) on **both bus 0 and bus 1** (intended for HW3 where chassis is on bus 1), with no checksum check and no awareness of whether the car is HW1 or HW3. On HW1, bus 1 is the **Bosch radar bus**, whose messages span from `769` (`0x301`, `TeslaRadarSguInfo`) through `878` (`0x36E`, `BOSCH_TRIGGER_MSG`)—directly straddling `840` (`0x348`).
1. If any 8-byte Bosch radar message uses ID `0x348` on bus 1 and two consecutive frames happen to have `(data[6] & 0xF)` step by `+1 mod 16` with bit 0 equal to `0`, `ignition_can` flips `false` mid-drive. `pandad.cc:259-263` immediately forces `NO_OUTPUT` (closing the harness relay mid-drive) and tears down onroad.
2. Independently, `ignition.h:109` notes `GTW_status` has not been verified against a real HW1 capture; if a 2014 AP1 sends `0x348` with a different DLC, counter nibble, or `GTW_driveRailReq = 0` in Park, openpilot will fail to go onroad (preventing parked logging) or drop offroad mid-drive.


* **Code evidence:**
* `ignition.h:111-119`: `if (msg_matches(msg, 0x348U, 0U, 8U) || msg_matches(msg, 0x348U, 1U, 8U))` sets `ignition_can = GET_BIT(msg, 0U)` whenever `counter == (prev + 1) % 16`.
* `pandad.cc:260-263`: `bool should_close_relay = !ignition_local || !is_onroad;` -> `panda->set_safety_model(NO_OUTPUT);`.


* **Confidence:** High (code-proven in `ignition.h` and `pandad.cc`; whether Bosch radar actually emits `0x348` on bus 1 and `GTW_status` exact 2014 encoding require a parked bus inventory).
* **Blocks:** **Parked logging** (verify `ignition_can` stays high in Park without dropouts), **rolling factory capture**, and **steering-only** (must prove `0x348` is absent on bus 1 and matches exact 8-byte/counter/bit-0 layout on bus 0).



### Risk 2 — HIGH (CONFIRMED): Stale `AlphaLongitudinalEnabled` param silently enables unproven HW1 longitudinal on custom builds

* **Location:** `opendbc/car/tesla/interface.py:90-99`; `opendbc/safety/modes/tesla_legacy.h:352-357`; `openpilot/selfdrive/car/card.py:93`; `openpilot/selfdrive/ui/layouts/settings/developer.py:78-84`
* **Concrete scenario:** A comma 3X previously used with alpha longitudinal on another vehicle/fork retains `AlphaLongitudinalEnabled = True`. Because this branch is not a release build (`is_release == False`) and panda builds include `ALLOW_DEBUG`, `interface.py:97-99` silently sets `openpilotLongitudinalControl = True` and panda `LONG_CONTROL` (`safetyParam = 9`), replacing stock `DAS_control` (`0x2b9`) and suppressing stock AEB faults / risking first-AEB-frame loss in `COMMA` mode.
* **Code evidence:** `interface.py:97`: `if alpha_long and not is_release:` sets both `ret.openpilotLongitudinalControl = True` and `safetyParam |= LONG_CONTROL`. `AP1SetupGuide` displays the param but contradicts itself (see Section 3); Developer toggle is hidden before car recognition.
* **Confidence:** Certain (code-proven).
* **Blocks:** **Steering-only** (must verify `AlphaLongitudinalEnabled == False` and live `CarParams.openpilotLongitudinalControl == False` after car recognition, before any engagement). Does not block parked logging or rolling factory capture (OFF/FACTORY block all TX and forward `0x2b9`).



### Risk 3 — HIGH (CONFIRMED): Every stock cruise pull switches the `0x488` frame source twice in 1.5 s with arbitrary counter phase

* **Location:** `opendbc/safety/modes/tesla_legacy.h:41-48,119-121,307-312`; `opendbc/car/tesla/carcontroller.py:57-68`; `opendbc/car/tesla/teslacan_legacy.py:15-30`
* **Concrete scenario:** Even on a plain single-pull intended for stock Tesla TACC, `DI_state` cruise rising puts panda in `PENDING`, blocking camera `0x488` for up to 1.5 s while Python injects inactive `0x488` at 50 Hz with counter `(self.frame // 2) % 16` (unsynchronized with the camera's counter because `self.frame` increments freely in `OFF`). When `PENDING` exits to `FACTORY`, panda switches back to the camera's `0x488`—creating a second counter discontinuity. On a late-2014 EPAS, counter jumps or an unproven additive checksum can trigger `EAC_INHIBITED` or `EAC_FAULT` ("Steering Assist Temporarily Unavailable" / "LKAS Fault").
* **Code evidence:** `tesla_legacy.h:307-311` blocks `0x488` whenever mode is not `OFF` or `FACTORY`; `carcontroller.py:57,67` increments `self.frame` in `OFF` and uses `(self.frame // 2) % 16` in `PENDING`.
* **Confidence:** Certain in code; EPAS reaction requires rolling capture.
* **Blocks:** **Steering-only** (must pass a low-speed single-pull rolling factory capture confirming clean `EPAS_eacStatus`/`EPAS_eacErrorCode` across both switch edges). Does not block parked logging.



### Risk 4 — HIGH (CONFIRMED + REFINED): Permanent `controls_allowed` loss during a cruise cycle leaves TACC running with camera `0x488` blocked and no software cancel in `PENDING`/`BLOCKED`

* **Location:** `opendbc/safety/modes/tesla_legacy.h:41-48,115-125,206-209,307-312`; `opendbc/car/tesla/carstate.py:253`; `opendbc/car/tesla/carcontroller.py:59-61,86-88`
* **Concrete scenario:**
1. **Built-in heartbeat squeeze:** Panda calls `pcm_cruise_check(true)` at `t = 0` (`OFF -> PENDING`), setting `controls_allowed = true` immediately, while Python holds `cruiseState.enabled = False` for the full 1.5 s `PENDING` window. `pandad` therefore sends `heartbeat(engaged=false)` through 1–2 of panda's 3 one-second mismatch checks before `COMMA` even begins, leaving as little as 501 ms of grace after latch. Any engagement delay or `NO_ENTRY` exhausts the remaining checks and permanently clears `controls_allowed` for the rest of that cruise cycle—while `mode` stays `COMMA` (blocking camera `0x488`).
2. **Unthrottled cancel & no cancel in `PENDING`/`BLOCKED`:** On `NO_ENTRY` at latch, `carcontroller.py:86-88` injects `DAS_control` `accState=13` at 100 Hz (4 duplicate counters per 25 Hz stock frame) competing with forwarded stock `0x2b9` (DI acceptance unproven). In `PENDING` and `BLOCKED`, both Python and panda (`tesla_legacy.h:206-209`) refuse `0x2b9` entirely, leaving zero software cancel path.
3. **Override during `PENDING`:** If `hands_on_level >= 3` (or an rx-check lag) clears `controls_allowed` during `PENDING`, timer expiry still promotes `PENDING -> COMMA` with `controls_allowed == false`, blocking camera `0x488` while rejecting openpilot active TX.


* **Confidence:** Certain (code-proven).
* **Blocks:** **Steering-only** (requires calibrated, engageable state before any double-down and explicit driver protocol to brake/cancel immediately if no steering). Does not block parked logging or rolling factory capture.



### Risk 5 — HIGH (CONFIRMED): False driver instruction ("light wheel hold pauses steering") + no disarm for 10 s arm window

* **Location:** `opendbc/car/tesla/carcontroller.py:49`; `opendbc/car/tesla/carstate.py:68-83`; `opendbc/safety/modes/tesla_legacy.h:36-39,52-66`; `AP1.md:229-231`; `openpilot/selfdrive/ui/layouts/ap1_setup_state.py:106-108`
* **Concrete scenario:** Both `AP1.md` and the on-device setup guide tell the driver that lightly holding the wheel "pauses steering." In code, `carcontroller.py:49` gates steering only on `CS.hands_on_level < 3`, ignoring `CS.out.steeringPressed`; openpilot keeps commanding active steering angle and will fight a light hold until `hands_on_level` reaches 3 or EPAS inhibits. Separately, a double stalk-down arms `COMMA` for 10 s with no UI indicator and no disarm path (brake, stalk up/cancel, or Autopark do not clear `armed`), and two speed-down presses within 1 s during `PENDING` after a normal single pull silently convert a factory TACC pull into `COMMA`.
* **Confidence:** Certain (code-proven).
* **Blocks:** **Steering-only** until driver briefing corrects wheel-override expectations and stalk rules; does not block parked logging or rolling factory capture.



### Risk 6 — HIGH (CONFIRMED + NEW REFINEMENT): Process/panda restart mid-cruise, DLC mismatch, and Python/panda boundary races produce silent no-steer

* **Location:** `opendbc/car/tesla/carstate.py:42,72-100`; `opendbc/car/tesla/carcontroller.py:52-58`; `opendbc/safety/modes/tesla_legacy.h:41-48,154-164,217-229,408-417`
* **Concrete scenario:**
1. **Restart mid-cruise:** If `card`/Python restarts while cruise is engaged and panda remained in `COMMA`, fresh Python starts unarmed -> `pending -> factory`, sends `[]`, and shows no alert while panda keeps blocking camera `0x488`. Conversely, if panda resets mid-cruise (`pandad.py:148-151` only resets on `first_run`, though `PandaSafety::setSafetyMode` re-inits mode 39 on reconnect), panda drops to `OFF`/`FACTORY` while Python thinks it is in `COMMA`.
2. **DLC mismatch:** `CANParser` accepts any DLC up to 64 bytes while panda requires exact DLCs (`0x045/0x108/0x155/0x20a/0x368/0x370/0x2b9 = 8`, `0x488 = 4`). A wrong-length `0x488` can freeze panda in `PENDING` indefinitely because `tesla_legacy_rx_hook` expiry only runs on accepted RX frames.
3. **Refused `PENDING` active TX poisons `desired_angle_last` (REFUTING Audit 2 N9's "not triggered by current Python"):** Because Python counts 150 loop iterations (`carstate.py:95-97`) while panda measures `1,500,000 us` (`tesla_legacy.h:42`), slight scheduling/jitter making 150 loops complete in `1.48-1.499 s` causes Python to enter `comma` and send `0x488` with `steer_control_enabled = true` while panda is still in `PENDING`. In `tesla_legacy.h:217-229`, `steer_angle_cmd_checks_vm()` executes **before** the `PENDING` violation check on line 229, updating `desired_angle_last` on a frame panda then rejects.


* **Confidence:** High (code-proven).
* **Blocks:** **Rolling factory capture** and **steering-only** until parked DLC inventory matches all 8 `tesla_legacy_hw1_rx_checks` entries exactly.



### Risk 7 — MEDIUM-HIGH (CONFIRMED): Stock ELK (type 3) and LKAS (type 2) blocked during `PENDING` and `COMMA`; Autopark states incomplete

* **Location:** `opendbc/safety/modes/tesla_legacy.h:134-142,148-164,307-312`; `opendbc/dbc/tesla_can.dbc:928`
* **Concrete scenario:** `tesla_legacy.h:149` only latches `steering_control_type == 2` (`LANE_KEEP_ASSIST`) while `!controls_allowed`, and never special-cases type `3` (`EMERGENCY_LANE_KEEP`). Both are blocked throughout `PENDING` (even on a factory-intent pull) and `COMMA`. Additionally, `Autopark` only matches `DAS_accState` values `5, 6, 7, 11`, omitting `APC_ABORT`/`APC_PAUSE`/`APC_UNPARK_COMPLETE` (`8, 9, 10`).
* **Confidence:** Certain (code-proven).
* **Blocks:** **Autopark/Summon (NO-GO)**. Does not block parked logging or cautious daylight steering-only once the driver knows stock ELK is inactive while cruise is on.



### Risk 8 — MEDIUM (NEW): `CANBUS` class-attribute global mutation and `pandad` multi-panda / USB error handling hazards

* **Location:** `opendbc/car/tesla/carstate.py:14-23,332-342`; `opendbc/car/tesla/carcontroller.py:29-35`; `openpilot/selfdrive/pandad/panda_comms.cc:137-178`; `openpilot/selfdrive/pandad/pandad.py:4,122-127`; `openpilot/selfdrive/car/card.py:94`
* **Concrete scenario:**
1. `CarState.get_can_parsers(CP)` is a `@staticmethod` that reads process-global `CANBUS.powertrain` (default `4`) and `CANBUS.autopilot_powertrain` (default `6`). It only listens on bus `0` and `2` for HW1 because `CarState.__init__` mutates `CANBUS` right before `CarInterfaceBase` calls `get_can_parsers`. Any tool, test, or subprocess calling `get_can_parsers(CP)` before `CarState(CP)` silently parses buses `4` and `6`.
2. `pandad.py:4` imports `usb1` unconditionally (must verify present in runtime venv after build). In `panda_comms.cc:137-178`, any USB error other than `LIBUSB_ERROR_NO_DEVICE` retries in an infinite `do ... while (err < 0 && connected)` loop holding `hw_lock` (low risk on internal SPI 3X, real hang risk on USB/dual-panda).
3. `card.py:94` blocks on `messaging.recv_one_retry(self.sm.sock['pandaStates'])`; if `pandad` stalls flashing or hits missing `usb1`, `card` hangs and triggers "openpilot Unavailable / Waiting to start".


* **Confidence:** High (code-proven).
* **Blocks:** **Disconnected build/soak gate** (verify `pandad` builds and launches cleanly with `usb1` and `comma-deps-libusb` on device). Does not block steering-only once soak passes.



### Risk 9 — MEDIUM (NEW): `tesla_hw1_down_seen` never expires in `OFF` and can false-arm on 71.58-minute `uint32_t` timer wraparound

* **Location:** `opendbc/safety/modes/tesla_legacy.h:52-66`
* **Concrete scenario:** A single stalk-down press in `OFF` sets `tesla_hw1_down_seen = true` and stores `tesla_hw1_last_down_ts`. Unlike `tesla_hw1_armed`, `tesla_hw1_down_seen` is never cleared by a timeout while staying in `OFF`. After `2^32 us` (~71.58 minutes) of manual driving without engaging cruise, `safety_ts` wraps around; a single stalk-down within 1 s of the wrapped timestamp satisfies `safety_get_ts_elapsed(...) <= 1000000U`, arming panda while Python (unbounded `int` frame counter) stays unarmed.
* **Confidence:** Certain (exact arithmetic).
* **Blocks:** None for short test drives; fix before daily driving.



---

## 2. Python vs. Panda Divergences & Edge CAN Cases

| Axis | Python (`carstate.py` / `carcontroller.py`) | Panda (`tesla_legacy.h` / `ignition.h`) | Driving impact |
| --- | --- | --- | --- |
| **Timebase** | Counts 100 Hz `update()` calls (`150` / `100` / `1000` frames); loop lag stretches windows (`20 ms` loop = `3.0 s` decision window) | Microsecond `safety_ts` (`1.5 s` / `1.0 s` / `10.0 s`) checked only when accepted CAN RX frames arrive | Window drift causes ~10 ms+ cliff mismatches (`Python=comma` while `Panda=PENDING` or `FACTORY`, or `Python=factory` while `Panda=BLOCKED` with no alert) |
| **Same-tick event ordering (NEW)** | `carstate.py:72-90` resets `mode -> off` **before** checking `down_now`, and checks `steering_type == 1` **immediately** on the `off -> pending` frame | Separate CAN frames in wire order: `0x045` 1 ms before `0x368` (cruise off) is ignored; `0x488` type=1 1 ms before `0x368` (cruise on) is ignored until the next `0x488` | Brief stalk/type-1 edges straddling a cruise edge can latch different modes on Python vs. panda |
| **Boundary `t == 1.5 s` with type 1 / 2nd down** | `carstate.py:78-97` processes stalk down before pending expiry, and checks `steering_type == 1` before incrementing `hw1_pending_frames` | `tesla_legacy.h:41-48` expires `PENDING` **before** parsing the current frame (`0x045` or `0x488`), promoting `PENDING -> COMMA -> BLOCKED` or `PENDING -> FACTORY` on a boundary frame | Knife-edge divergence: panda can latch `BLOCKED` (camera blocked) while Python latches `factory` (no alert) |
| **Stale `down_seen` wraparound (NEW)** | Unbounded Python `int` (`hw1_frame`)—never wraps | `uint32_t` `tesla_hw1_last_down_ts` wraps at 71.58 min while `tesla_hw1_down_seen` stays `true` in `OFF` | Single stalk-down 71.58 min later can arm panda alone |
| **`standstill` / `vehicle_moving**` | `carstate.py:267-270`: `cruise_state == "STANDSTILL" or abs(vEgoRaw) < 0.1` | `tesla_legacy.h:113`: `safety.vehicle_moving = cruise_state != 3U` (ignores `ESP_vehicleSpeed`) | Pre-held brake during `DI_cruiseState == 3` leaves `controls_allowed = true` in panda even if car rolls; parked with cruise off reads `vehicle_moving = true` |
| **CAN DLC enforcement** | `CANParser` accepts any DLC `<= 64` bytes | Exact DLC required (`8` bytes on 7 RX checks + `0x348` ignition; `4` bytes on `0x488`) | Wrong DLC passes Python `canValid` while panda drops frames, fails `rxInvalid`, or freezes `PENDING` |
| **Checksum / counter / SNA / QF** | No checksum/counter validation on `tesla_can`; door SNA -> closed; EAC SNA -> no fault; `ESP_vehicleSpeedQF` ignored; `DI_digitalSpeed` read instead of `DI_cruiseSet`; `brakePressed` only `== 2`; `gasPressed` has zero deadband (`> 0`) | All 8 HW1 RX checks set `.ignore_quality_flag = true, .ignore_checksum = true, .ignore_counter = true`; `ESP_vehicleSpeed == 0` relaxes panda angle limit to ~182.8 deg/frame | Corrupted/SNA frames fail open on speed/doors/EAC; 1-count resting accelerator pedal blocks engagement if disengage-on-gas is on |
| **Heartbeat & restart** | No panda mode readback; `controlsMismatch` counter resets whenever `!enabled`; `pandad.py` only resets panda on `first_run` | `controls_allowed` armed at `PENDING` start (`t=0`), lost permanently for the cycle after 3 unengaged 1 Hz heartbeats without resetting `mode` | Silent no-steer on restart or slow engagement; 501–1,499 ms effective grace after `COMMA` latch

 |

---

## 3. Stale Params/Calibration, Fingerprint/Variant, Radar, AEB/ELK/Autopark, and UI/Docs Contradictions

* **Stale params & calibration:**
* `AlphaLongitudinalEnabled` persists across car swaps and silently activates HW1 longitudinal on non-release builds (`interface.py:97-99`).
* `calibrationd.py` only wipes `CalibrationParams` when `carFingerprint` changes and neither brand is `mock`; a `mock` boot in between preserves a previous car's calibration, and same-fingerprint remounts are not auto-invalidated. Calibration also requires `> 15 mph` straight driving (`MIN_SPEED_FILTER`), which neither the UI nor checklist states.
* Stale `DisengageOnAccelerator`, `IsPassive`, or driver-monitoring settings are unchecked by the AP1 setup guide.


* **Fingerprint & vehicle variant:**
* Only two Model S HW1 EPS firmwares (`0x730`) and one Model X HW1 EPS firmware exist (`fingerprints.py:77-100`), with no VIN cross-check and no CAN fallback (unknown fails safe to dashcam/mock).
* `NO_SDM1` (`interface.py:63-64`) depends on seeing `0x201` on bus 0 during the short fingerprint window; if `0x201` wakes late and the car lacks `RCM_status` (`0x211`), `canValid` fails permanently. Neither `SDM1` nor `RCM_status` has verified `VAL_` mappings for `1 == latched` in the diff.
* Model X HW1 is explicitly untested, treated as single-panda (excess pandas forced `SILENT` -> `NO_OUTPUT` in `panda_safety.cc:70` / `pandad.cc:250`), and uses `STW_ACTN_RQ.TurnIndLvr_Stat` for blinkers (`carstate.py:285-287`).


* **Radar (`radar_interface.py`):**
* **NEW:** If `can_strings` is empty (`now_nanos is None`), `radar_interface.py:96-97` returns `self.last_radar_data` indefinitely without checking staleness.
* When `Index != Index2`, existing points in `self.pts` are never deleted (stale points persist forever with `canError = False`).
* `RADC_HWFail` and `RADC_SensorDirty` set `radarFault = True` but still publish points; `RADC_SGUFail` and raw misalignment fields are log-only. In steering-only mode, `radarFault` is silent to the driver (matches `AP1.md`, reinforces longitudinal NO-GO).
* `TeslaRadarSguInfo` DLC was changed from `8` to `6` (`tesla_radar_bosch.py:46`); verify real 2014 DLC.


* **AEB / ELK / Autopark:**
* Default steering-only forwards `0x2b9` (`DAS_control`) and does not touch `0x209`, and blocks openpilot cancels once `tesla_stock_aeb == true` (subject to relay health—a single `0x488` on bus 0 triggers `relay_malfunction`, halting **all** forwarding including `0x2b9` even in `OFF`).
* Experimental longitudinal replaces `0x2b9` in `COMMA` and only re-enables forwarding after `rx_hook` sees `aeb_event == 1` (first AEB frame can be dropped depending on firmware rx/fwd ordering; AEB fault values `2/3` are suppressed).
* Openpilot does not disengage steering during stock AEB; ELK (type 3) is blocked in `PENDING` and `COMMA`; Autopark misses `DAS_accState` `8/9/10` (`APC_ABORT`/`PAUSE`/`UNPARK_COMPLETE`).


* **UI & docs contradictions:**
* `ap1_setup_state.py:54-55` hardcodes `"It is off"` on the same screen where `:139-143` appends `"Right now the experimental speed control is ON"` when stale-enabled.
* `ap1_setup_state.py:106-108` and `AP1.md:229-231` falsely claim a light wheel hold "pauses steering" (code keeps `lat_active = True` until `hands_on_level >= 3`).
* `AP1.md:214` claims regular single/double pulls are "completely passive" with panda forwarding stock steering untouched (false during the 1.5 s `PENDING` source switch).
* `ap1_setup_state.py:64-66` tells users to mount "high in the middle" and plug "behind the mirror," contradicting `AP1.md:69,129` (4–5 fingers down on S; behind glovebox on X).
* `ap1_setup_state.py:99-108` omits the 10 s arm window, the 1 s double-down window, the "neither steers" 1.5 s window, and the immediate-cancel instruction; `ap1_setup.py:72-75` calls `gui_app.pop_widget()` inside `_render()`, which should be smoke-tested on device.







---

## 4. Tests Giving False Confidence & Exact Tests / Captures Still Needed

### Tests giving false confidence

1. **NEW — `test_tesla_hw1.py` silently bypasses boot-time `safety.tesla_autopark = hw1`:** `tesla_legacy_init` (`tesla_legacy.h:360`) initializes `safety.tesla_autopark = true` on HW1 so starting up mid-Autopark stays passive until `DAS_control` clears it. However, `test_tesla_hw1.py:70-71,290-292` calls `self.safety.init_tests()` *after* `set_safety_hooks()`, which clears `tesla_autopark` to `False`—proven by `test_cruise_state_is_4_bits` (`:294-299`) and `test_hw1_off_is_the_stock_car` (`:407-410`) passing without ever sending `DAS_control`. The actual post-`init` boot state and initial clearing of `tesla_autopark` are completely untested.
2. **Default steering-only safety config under-tested:** `TestTeslaHW1Safety.setUp` (`test_tesla_hw1.py:70-75`) hardcodes `LONG_CONTROL` (`ALLOW_DEBUG`) and manually forces `HW1_COMMA` via `_set_hw1_mode(HW1_COMMA)`, so inherited `CarSafetyTest` checks do not exercise the real default (`FLAG_HW1` alone) or CAN-driven entry from `OFF`.
3. **UI tests assert wrong behavior:** `test_ap1_setup_state.py:42-45` explicitly asserts the false `"only pauses steering"` wording and never checks the self-contradictory `speed_control_on=True` Step 0 screen.
4. **No closed-loop integration test:** No test joins `selfdrived` + `controlsd` + `carcontroller` + `carstate` + `libsafety` with 1 Hz panda heartbeat ticks, so the `PENDING` heartbeat squeeze, 100 Hz cancel spam, and `PENDING` -> `COMMA` timing skew are completely invisible to CI.
5. **Simulated CAN tests assume DBC truth:** `TestTeslaHW1SimulatedCAN` packs and parses using the same `tesla_can` DBC (`test_tesla.py:267`), which cannot detect wrong 2014 AP1 DLCs, bus assignments, `0x045` stalk values, `0x368` `DI_cruiseSet` vs. `DI_digitalSpeed`, or `0x348` ignition layout.



### Exact offline tests & car captures still needed

* **Offline tests to add before driving:**
1. Remove/avoid `init_tests()` wiping `tesla_autopark` in a dedicated post-`set_safety_hooks` boot test verifying `tesla_autopark == true` at init, passive forwarding until first non-APC `DAS_control`, and clean transition afterward.
2. Closed-loop `CarState` + `CarController` + `libsafety` test with 1 Hz heartbeat checks across `PENDING` -> `COMMA`, testing `NO_ENTRY`, 149-vs-150 frame jitter, and `PENDING` active-TX rejection without mutating `desired_angle_last`.
3. `test_tesla.py` tests for `RadarInterface.update([])` (`now_nanos is None` staleness) and `Index != Index2` point eviction.


* **Mandatory car captures (full `rlog`, never `qlog`):**
1. **Parked bus inventory (bus 0, 1, 2):** Confirm presence, exact DLC, bus, and Hz for `0x348` (`GTW_status`—**especially prove `0x348` does NOT exist on bus 1 radar!**), `0x045`, `0x108`, `0x155`, `0x20a`, `0x368`, `0x370`, `0x2b9`, `0x488`, `0x201`/`0x211`, `0x209`, `0x301`..`0x36E`, `0x389`/`0x399`/`0x218`.
2. **Parked controls & health:** Verify `ignition_can` stays steady, safety mode `39` (`teslaLegacy`), `relay_malfunction == False`, `rx_invalid == False`, live EPS firmware match, `AlphaLongitudinalEnabled == False`, `CarParams.openpilotLongitudinalControl == False`, `DI_pedalPos == 0` at rest, brake/seatbelt/gear/EAC readings, stalk `0x045` raw values across every detent (`DN_1ST`/`DN_2ND`/intermediate `IDLE`), and passive AEB availability unplugged vs. plugged `OFF`.
3. **Rolling factory capture (daylight, dry, empty road):** Single pull (verify EPAS `eacStatus`/`eacErrorCode` across both `0x488` source switches at `t=0` and `t=1.5 s`, ESP speed vs. cluster, `0x368` raw bytes with set speed well above/below actual speed) and double pull (measure camera `0x488` type-1 latency and `0x488` type census).







---

## 5. Go / No-Go by Stage

| Stage | Verdict | Mandatory gates / blockers |
| --- | --- | --- |
| **1. Disconnected install, build & soak** | **GO** | Steady power; verify `cat /VERSION == 20.8`, LFS model size `69,699,274 B` and updater `41,289,720 B`, `pandad` builds/runs with `comma-deps-libusb` and `usb1`, zero comm/thermal faults during soak, and smoke-test `AP1SetupGuide` closing on ignition. |
| **2. Parked logging (in Park, car stationary)** | **GO (mandatory gate)** | Harness continuity and meter-verified 12V/GND first. Confirm `rlog` recording, `0x348` ignition stability and **zero `0x348` collisions on bus 1**, exact DLC/rate for all 8 RX checks, mode `39`, no relay/rx faults, EPS fingerprint, `AlphaLongitudinalEnabled == False` + `CarParams.openpilotLongitudinalControl == False`, sane seatbelt/brake/gas-at-rest/EAC, and passive AEB unplugged vs. plugged `OFF`. Stop and unplug on any relay fault or AEB fault. |
| **3. Rolling factory capture (regular single/double pulls only)** | **NO-GO until Stage 2 passes + daylight/dry** | Requires clean Stage 2 (exact DLCs, no `0x348` bus-1 collision, no relay/rx faults, ESP tracks cluster). Low speed first, hands on wheel, watch EPAS across the 1.5 s `0x488` source switch; no stalk adjustments within ~2 s of engaging; brake/cancel immediately on any fault. |
| **4. Steering-only drive (double stalk-down, stock TACC speed)** | **NO-GO tonight / conditional GO in daylight only after Stages 1–3 + calibration** | Requires dry, empty, daylight road; Stage 3 clean (no EPAS fault on source switch, confirmed stalk encodings and type-1 latency); fresh straight calibration (`> 15 mph`, not stale from prior car); `AlphaLongitudinalEnabled == False` and `CP.openpilotLongitudinalControl == False` verified post-recognition; comma fully booted before any cruise; driver briefed that **light wheel hold does NOT pause steering** and to brake/cancel immediately if no steering or any reboot/blank screen. |
| **5. Openpilot longitudinal / Autospeed, Autopark/Summon, cardboard AEB, Model X steering** | **HARD NO-GO** | Unverified `0x368` set-speed layout, bang-bang `setSpeed`, AEB ordering/suppression risk, stale Bosch radar `Index` bug, incomplete Autopark states (`8/9/10`), and untested Model X hardware.

 |

---

## 6. Proposed Remediation Branch (For Independent Verification Only)

Do not merge directly into `ap1-autospeed-1.0` without re-running `opendbc` safety tests, `openpilot` UI/car tests, and parked verification on device.

* **Suggested branch names:** `therotherman/opendbc:ap1-audit-fixes-1` and `therotherman/openpilot:ap1-audit-fixes-1`
* **Scoped patch items (preserving default stock TACC + openpilot steering only):**
1. **`opendbc/safety/ignition.h`:** Scope `0x348` bus-1 ignition acceptance so a Bosch radar message on bus 1 cannot falsely toggle `ignition_can` (once parked capture confirms which bus carries `GTW_status` on HW1 and whether `0x348` appears on bus 1, restrict or gate bus 1 cleanly and add a regression test in `TestTeslaLegacyIgnition`).
2. **`opendbc/safety/modes/tesla_legacy.h`:**
* Move the `PENDING`/`BLOCKED` `steer_control_enabled` check **before** `steer_angle_cmd_checks_vm()` so rejected `PENDING` frames never mutate `desired_angle_last`.
* Clear `tesla_hw1_down_seen` once `safety_get_ts_elapsed(safety_ts, safety.tesla_hw1_last_down_ts) > TESLA_HW1_DOUBLE_DOWN_WINDOW_US` in `tesla_legacy_rx_hook` to eliminate the 71.58-minute `uint32_t` wraparound false-arm.
* In `PENDING` expiry, if `!safety.controls_allowed`, latch `FACTORY` (not `COMMA`) so panda never blocks camera `0x488` when controls are already dead; evaluate allowing a clean `controls_allowed` entry at `COMMA` latch (or resetting heartbeat mismatch count on `PENDING -> COMMA`) so the 1.5 s `PENDING` window does not consume 1–2 of 3 heartbeat checks.
* Add `8, 9, 10` (`APC_ABORT`/`APC_PAUSE`/`APC_UNPARK_COMPLETE`) to `tesla_autopark_now` (in both `tesla_legacy.h` and `carstate.py`) and forward `EMERGENCY_LANE_KEEP` (type 3) in `PENDING` at minimum.
* Allow brake or stalk-cancel to disarm `tesla_hw1_armed` in `OFF`.


3. **`opendbc/car/tesla/carstate.py`, `carcontroller.py`, `radar_interface.py`:**
* Remove process-global `CANBUS` mutation; compute bus mapping purely from `CP.carFingerprint` inside `CarState`, `CarController`, and `RadarInterface`.
* Throttle steering-only `0x2b9` cancel transmission in `carcontroller.py` (e.g., 25 Hz / only when `DAS_controlCounter` advances or every 4 frames) instead of 100 Hz duplicate-counter spam.
* In `radar_interface.py`, handle `now_nanos is None` via monotonic/age fallback instead of returning stale `last_radar_data` forever, and delete `self.pts[i]` on `Index != Index2` mismatch.


4. **`openpilot/selfdrive/ui/layouts/ap1_setup_state.py`, `test_ap1_setup_state.py`, `AP1.md`:**
* Remove the false `"light hold pauses steering"` claim everywhere; state plainly that openpilot stays active until `hands_on_level >= 3` and that only brake or stalk cancel turns it off.
* Fix Step 0 so `"It is off"` is never printed when `snapshot.speed_control_on` is `True`; align mount/harness wording with `AP1.md`, document the 15 mph calibration floor, 10 s arm window, and immediate-cancel rule.


5. **Required tests on the fix branch:**
* Post-`set_safety_hooks` HW1 boot test (without `init_tests()` clearing `tesla_autopark`).
* Default `FLAG_HW1` (no `LONG_CONTROL`) safety test class mirroring `TestTeslaHW1Safety`.
* Closed-loop `CarState` + `CarController` + `libsafety` test covering `PENDING` 149/150 jitter, 1 Hz heartbeat mismatch across `PENDING -> COMMA`, `71.58 min` wraparound (`0xFFFFFFFF -> 0`), and `RadarInterface.update([])` staleness.
