# 027: After a brief ignition or onroad drop, the panda can stay in no-output for the rest of the drive

| Field | Value |
|---|---|
| Severity | S2 |
| Status | `needs-capture` |
| Blocks | steering-only drive |
| Code checked | openpilot 7179e07 (teslaopen ap1), opendbc 95420ad |
| Raised by | Claude, from a field report on another AP1 fork |

## Claim

pandad forces the panda to NO_OUTPUT whenever CAN ignition or the onroad flag drops, every 10 Hz tick. It sets the car's safety mode only once per onroad session. If ignition blinks while the device stays onroad, the panda drops to NO_OUTPUT and is never set back until the next offroad/onroad cycle. With the harness relay closed, the camera's own steering frames reach the car again. An owner on SunnyPilot-TeslaHW1 logged exactly this: teslaLegacy, then noOutput for the rest of the drive, with "Steering Assist Temporarily Unavailable". openpilot does raise Controls Mismatch when the safety model differs, so the driver gets an alert.

## Evidence (file:line in the code above)

- `openpilot/selfdrive/pandad/pandad.cc:260-263` (7179e07): NO_OUTPUT whenever `!ignition_local || !is_onroad`.
- `openpilot/selfdrive/pandad/panda_safety.cc:5-18`: `safety_configured_` set once; only reset when offroad.
- `openpilot/selfdrive/selfdrived/selfdrived.py:341-349`: safety model mismatch raises `controlsMismatch` after 10 s.
- `opendbc/safety/ignition.h:111-121` (95420ad): HW1 CAN ignition from 0x348 with a counter check only (issue 008).
- Field source: [SunnyPilot-TeslaHW1 issue #3](https://github.com/P6g9YHK6/SunnyPilot-TeslaHW1/issues/3), HW1 Model S on a comma 4, log counts teslaLegacy then noOutput. That fork reads onroad the same way this tree does (deviceState started).
- Robot's handoff (uploaded to the project) lists the same strand from code.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-18: [Certain] the code path exists on 7179e07. [Guessing] what dropped ignition in that report. Smallest fix idea: when pandad forces NO_OUTPUT while still onroad, clear `safety_configured_` so the safety mode is set again (controls_allowed restarts false, so it cannot re-arm steering on its own). Not built: needs the openpilot C++ build to compile and a process test.

### Muse (commits as Robot)
### Gemini
### Evan (human decision)

## What would settle it

A route where ignition blinks while onroad; or a pandad unit test that drops ignition for one tick.

## Proposed fix

Design only (see the Claude line).

## Log

- 2026-12-18 Claude: raised from the field-report sweep (REPORTS.md).
