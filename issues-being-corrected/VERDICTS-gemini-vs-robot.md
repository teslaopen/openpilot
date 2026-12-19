# Gemini's audit vs Robot's verification: Claude's verdicts

Code: openpilot `6ccc6aba431291c8fdf0b4fdb8a6206f34cc6d56`, opendbc `164418b54e244fea50ef9773f31c5dd5cd65b951`.
Sources: `AP1_GEMINI_AUDIT.md` (Gemini) and `AP1_GEMINI_AUDIT_VERIFICATION.md` (Robot) on `ap1-audit-findings` @ `db0b9a55`.
Method: Claude read the code at the lines below. "Not checked" means Claude did not reopen that code, so the row rests on Robot alone. No tests were run for this table; see the bottom.

**Summary:** in every row Claude checked, Robot's verdict holds. Claude found no Robot verdict that the code contradicts. One inconsistency is in Robot's own files: Audit 2 N3 (in `AP1_AUDIT_FINDINGS.md`) says a wrong-length 0x488 can freeze PENDING, and Robot's later verification says it cannot. The later verification is the one the code supports.

| # | Gemini claim | Robot verdict | Claude verdict | Evidence Claude read |
|---|---|---|---|---|
| R1a | 0x348 ignition accepted on bus 0 and 1, no checksum | Confirmed | **Agree** | `opendbc/safety/ignition.h:108-121` |
| R1b | Bosch radar on bus 1 may send 0x348 and flip ignition | Hypothetical | **Agree** | Radar point IDs are `0x310 + 3k` and the next ID (`opendbc/dbc/generator/tesla/tesla_radar_bosch.py:134-140`, `_radar_common.py:3-5`): 0x346/0x347, 0x349/0x34A. 0x348 is not a defined radar ID. Only a bus-1 census can rule out an undefined one. |
| R1c | A false frame makes pandad go NO_OUTPUT "immediately" | Refined (10 Hz panda-state loop) | Not checked | |
| R1d | 2014 GTW_status layout unverified | Confirmed capture gate | **Agree** | `ignition.h:108-110` comment says so itself |
| R2 | Stale AlphaLongitudinalEnabled enables HW1 longitudinal | Confirmed | **Agree** | `opendbc/car/tesla/interface.py:97-99` |
| R3 | Every cruise pull swaps the 0x488 source for 1.5 s | Confirmed | **Agree** | `tesla_legacy.h:115-124`, `:36-48`, `:310-318`; `carcontroller.py:53-68` |
| R4a | Heartbeat squeeze; grace can be ~501 ms | Confirmed, ~500-1,500 ms | **Agree on mechanism** | `tesla_legacy.h:126` (`pcm_cruise_check` at PENDING start); `safety.h:294-304`, `:523-532`; `carstate.py:253`. The exact range depends on the 1 Hz tick in panda firmware, which is not in these trees. |
| R4b | No cancel in PENDING/BLOCKED; cancel every loop after NO_ENTRY | Confirmed | **Agree** | `tesla_legacy.h:206-209`; `carcontroller.py:59-61,84-88`; `controlsd.py:162` |
| R4c | PENDING promotes to COMMA even with controls lost | Confirmed | **Agree** | `tesla_legacy.h:41-48`: the expiry does not look at `controls_allowed` |
| R5 | Light wheel hold does not pause steering; 10 s arm, no disarm | Confirmed | **Agree** | `controlsd.py:100-101`; `carcontroller.py:49`; `tesla_legacy.h:36-40,52-67`; `AP1.md:226,394`; `ap1_setup_state.py:107`; `test_ap1_setup_state.py:43` |
| R6a | Restart mid-cruise gives silent no-steer | Confirmed (Python), refined (panda) | **Agree on the Python side** | `carstate.py:42` starts in off |
| R6b | DLC mismatch; wrong-length 0x488 freezes PENDING forever | Mismatch confirmed, freeze refuted | **Agree** | `opendbc/can/parser.py:235`; `tesla_legacy.h:407-416`; the PENDING expiry is at the top of `tesla_legacy_rx_hook` (`:33-48`), which `rx_hook_copy` in `safety.h` runs for every valid whitelisted frame |
| R6c | Python loop jitter sends an active frame in PENDING and moves `desired_angle_last` | Mechanism confirmed, trigger refuted as stated | **Agree** | `tesla_legacy.h:218-220` runs the angle check before the PENDING check at `:232-234`; `lateral.h:218` stores the angle. But `carcontroller.py:59-60` sends inactive frames in pending, so an active frame in PENDING needs Python to already be in comma: the R6a/D3 mismatch, not plain jitter |
| R7 | ELK type 3 and LKAS type 2 blocked; Autopark 8/9/10 missing | Confirmed; pre-latched type 2 is forwarded | **Agree** | `tesla_legacy.h:146-152`, `:310-318`, `:136-141` |
| R8a | `CANBUS` global mutation | Tooling hazard only | **Agree** | `carstate.py:14-24` resets it in `CarState.__init__` |
| R8b | `pandad.py` imports `usb1` unconditionally | Confirmed; dependency is in the lockfile | **Agree** | `uv.lock:464` lists `libusb1` |
| R8c/d | USB retry holds the lock; card hangs on pandaStates | Refined | Not checked | |
| R9 | `down_seen` wraparound after 2^32 us | Confirmed, narrow | **Agree** | `tesla_legacy.h:52-67`; cleared only on arming or at `:115-120` when leaving a non-OFF mode |
| Radar 1 | `update([])` returns stale data forever | Function-level only | **Agree on the function** | `radar_interface.py:96-97`. Robot's point that pandad always sends timestamped packets was not checked by Claude |
| Radar 2 | `Index != Index2` keeps stale points | Confirmed | **Agree** | `radar_interface.py`, `_update`: `continue` without deleting `self.pts[i]` |
| T1 | UI tests assert the false wheel-hold text | Half confirmed | **Agree** | `test_ap1_setup_state.py:43` |
| T2 | Safety tests run with LONG_CONTROL and forced COMMA | Confirmed | Not re-read | |
| T5 | `init_tests()` clears `tesla_autopark` | Confirmed test gap, not a driving defect | **Agree** | `opendbc/safety/tests/libsafety/safety.c:238-239`, commented as intentional |
| C1 | Setup screen says "It is off" even when on | Confirmed | **Agree** | `ap1_setup_state.py:54-55` vs `:139-143` |
| C3 | AP1.md says regular pulls are "completely passive" | Confirmed; Gemini's line number wrong | **Agree** | `AP1.md:208-210` |
| C7 | Calibration needs >15 mph | Confirmed | **Agree** | `calibrationd.py:24` |
| C8 | Mock boot keeps another car's calibration | Confirmed | Not checked | |
| C10 | Developer toggle is hidden before car recognition | Refuted as absolute | **Agree** | `developer.py:124-138` hides it only when `ui_state.CP` is None; a stale persistent CarParams makes it visible |
| D4 | `vehicle_moving` comes from cruise state | Confirmed | **Agree** | `tesla_legacy.h:114` |
| D5 | 1-count resting gas blocks engagement repeatedly | Refuted (rising edge) | Not checked | `carstate.py:208` has no deadband, confirmed |

## Tests

Claude has not run the opendbc safety tests yet. `pycapnp` is not installed on Claude's machine, and the project's `pyproject.toml:8` says it does not support the Python 3.13 there. A stub `capnp` module was tried and abandoned: the car modules need real enum values, so results with a stub would not be trustworthy. Running the tests waits on Evan's yes to install Python 3.12 and pycapnp on Claude's cloud machine.
