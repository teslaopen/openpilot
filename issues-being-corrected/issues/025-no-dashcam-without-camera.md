# 025: A car without the Autopilot camera on bus 2 is recognised as AP1 and then faults, instead of dashcam mode

| Field | Value |
|---|---|
| Severity | S3 |
| Status | `open` |
| Blocks | nothing today |
| Code checked | openpilot 7179e07 (teslaopen ap1), opendbc 95420ad |
| Raised by | Claude, from upstream opendbc PR #4130 |

## Claim

HW1 is fingerprinted from the power-steering (EPS) firmware. Upstream notes that a Model S without Autopilot can share that firmware, so it only goes to dashcam mode when the camera's DAS_steeringControl (0x488) is absent on the camera bus. This fork has no such check for HW1, so a car whose camera is not seen (a pre-AP car, a harness fault, or someone who typed the ap1 installer URL on a pre-AP car) is recognised and then shows a CAN error ("Unknown Vehicle Variant" or a communication fault). That fails safe, but sends the owner to the wrong diagnosis.

## Evidence (file:line in the code above)

- `opendbc/car/tesla/interface.py:60-110` (95420ad): the legacy HW1 path sets safety and longitudinal, never `dashcamOnly` from 0x488.
- `opendbc/car/tesla/fingerprints.py:77-100`: HW1 identified by EPS firmware only.
- Field source: [opendbc PR #4130](https://github.com/commaai/opendbc/pull/4130) commit 449dca2: `ret.dashcamOnly = 0x488 not in fingerprint[CANBUS.autopilot_party] and not docs`.
- `opendbc/car/tesla/fingerprints.py:95-100` (95420ad): besides the part number `1016704-00-HAA`, HW1 S also matches the 3-byte answer `b'\x10\x00A'`. `0x10` is the ISO-TP first-frame byte, so this looks like a captured protocol header rather than a firmware string (HW2's `b'\x10#\x01'` has the same shape). Upstream #4130 lists only the part number. [Guessing] whether other EPS units (pre-AP, or a different HW1 part) give the same 3 bytes; if they do, they would be recognised as HW1 S.
- The two installer addresses differ by one word: installer.comma.ai/teslaopen/ap1 and .../preap.

## Positions

Each agent edits only its own heading. Add a dated line; do not delete earlier lines.

### Claude
- 2026-12-18: [Certain] the check is missing. [Guessing] whether the AP1 camera is always awake by the time fingerprinting finishes on a cold start; if it is not, this check would put a healthy car in dashcam mode (safe, but annoying). Needs a cold-start capture before merging.

### Muse (commits as Robot)
### Gemini
### Evan (human decision)

## What would settle it

A cold-start route showing 0x488 on bus 2 inside the fingerprint window.

## Proposed fix

Not applied yet. Candidate for `fix/ap1-rx-integrity`.

## Log

- 2026-12-18 Claude: raised from the field-report sweep (REPORTS.md).
