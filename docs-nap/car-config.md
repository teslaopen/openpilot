# Writing car config like Toolbox (navigation and the rest)

The ask was for the comma to write the car's configuration the way Tesla's
service tool does, turning on options the car has switched off, with navigation
first, from a Developer page behind a warning.

The honest short answer: **the comma can read the gateway's configuration, but
it cannot write it.** Enabling a feature is a Toolbox online action, not a CAN
write the comma can make. What is built here is the read side only.

## Why writing is not something the comma can do

- Tesla's service tool (Toolbox 3) does feature/config changes as **ODIN
  actions**. They only appear once the tool is connected to a specific car, and
  they run online, authenticated to Tesla, against that car. Navigation is one
  of them (its diagnostics sit under `INFOTAINMENT_diagnoseNav`). Without a
  connected vehicle the catalog shows only generic read-only diagnostics.
  (Captured from a logged-in Toolbox 3, Dec 2026; community reports on
  Tesla Motors Club say protected configs need "a valid token with elevated
  access".) [Likely]
- So the write is gated two ways the comma can't satisfy: it needs Tesla's
  authenticated session, and for navigation it targets the MCU / infotainment
  config, not the gateway's `GTW_carConfig`. [Likely]
- `GTW_carConfig` (0x398), the gateway's own configuration broadcast, has **no
  navigation field** at all (see the field list below). Nav is not there to flip.
  [Certain, from opendbc `tesla_preap.dbc`]
- A commercial offline tool (masterudstools) claims it can read and write the
  "plaintext vehicle configuration" of a classic Model S over the bus offline.
  That suggests some classic-car config writes may not need Tesla's servers, but
  it publishes no protocol — no CAN IDs, no UDS service, no security level — so
  there is nothing here to build a safe, honest write from. [Guessing]

To actually turn navigation on, the path that works is the owner's own Toolbox
3 connected to the car (the owner-authorization / ODIN route), not the comma.

## What the comma can reach

The gateway sits on the chassis/party bus that the comma taps (bus 0). The comma
already hears its broadcasts — `GTW_status`, `GTW_odo`, `GTW_epasControl`, and
`GTW_carConfig`. It has never opened a diagnostic session to the gateway; no
gateway UDS address is known in this repo (only the EPAS at 0x730 is). So the
reachable, confirmable thing is **reading** `GTW_carConfig`, not writing anything.

Whether `GTW_carConfig` is actually present on this car's bus has not been
confirmed from a raw CAN log of the car (none was available). The reader shows
"not heard" if it is absent. [Likely present on bus 0, not proven]

## The reader

`scripts/nap/read_car_config.py` — listen-only. It waits for `GTW_carConfig`
(0x398) and prints every field. It sends nothing, opens no session, unlocks
nothing, and cannot change a setting. Run it while openpilot is running:

    python3 scripts/nap/read_car_config.py
    python3 scripts/nap/read_car_config.py --panda   # direct, safety mode unchanged

Fields (from `opendbc/dbc/tesla_preap.dbc`, decode validated against cantools):
performanceConfig, fourWheelDrive, dasHw, parkAssistInstalled, forwardRadarHw,
airSuspensionInstalled, country, parkSensorGeometryType, rhd, bodyControlsType,
radarPosition, rearCornerRadarHw, frontCornerRadarHw, epasType, chassisType,
wheelType, rearSeatControllerMask, euVehicle, foldingMirrorsInstalled,
brakeHwType, autopilot.

The raw value of each field is always printed. A plain-language meaning is added
only for the few well-known fields (autopilot, DAS hardware, drive, left/right
hand, EU, folding mirrors, radar/park present), and it is marked "community" —
taken from opendbc naming, not checked against a car.

## If a write is ever wanted

It would need a trustworthy, nameable source for the classic gateway: the UDS
diagnostic address, the config data identifier or routine, and the security
level it needs (the way the BMS work took its routine and key from
dalathegreat/Battery-Emulator). A capture of Toolbox or a UDS tool making the
change on the car would be such a source. Until then there is no honest write to
build, and the reader above stays read-only. Any write, if it ever exists, would
have to be parked-only, save the current config first, write one field, read it
back, and never touch drive, charging, braking or restraints.
