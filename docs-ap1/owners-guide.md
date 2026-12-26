# Owner's guide for the AP1 car

From the older `ap1` branch, December 2026: what was collected there about the car, the harness, the mount and the messages on the screen. Only what holds for `apone` came over. How to switch openpilot on and what each option does is in [AP1.md](../AP1.md), not here: the older branch used two pushes of the stalk, this one does not.

Most of this comes from owners and from reading code. It has not been checked on a car with this branch.

## What you need

- A comma 3X (checked first) or a comma 4.
- An AP1 harness that intercepts both the camera and radar wiring:
  - **Bought:** the xnor AP1 harness (the easy route).
  - **DIY:** the Tesla ends are TE MQS 0.63 mm, keying B, 2.54 mm pitch —
    housing `1-1743282-2`, header `1-1743284-2`, terminals `5-963715-1`.
    Pitch alone does not make a generic kit mate; the keying has to match.
    Use locking connectors, not screw blocks (vibration). The defog pins are
    passthrough.
- A USB 3.1 Gen 2 cable to the OBD-C port. A cable that is not really
  USB 3.1 Gen 2 is a prime suspect for a car that is not seen at all.
- Not interchangeable: the Tinkla OBD-C harness is a **pre-AP** part and is
  incompatible with AP1. Clone comma/panda hardware is unsupported. A DIY
  harness built to the connector spec above is a different thing from a
  clone device, and it is on you to meter-verify it.
- Wi-Fi, steady power, storage headroom, and time. Spare mount/adhesive.

## Harness pitfalls

- **Meter-verify 12V and ground. Never trust wire colors** — on at least one
  documented AP1 install Tesla's red wire was not 12V and the blue one was.
- Model S installs at the mirror camera housing; the mirror must fully snap
  back.
- Check continuity on every path and check for a 12V-to-ground short before
  the harness ever meets the car. That includes the defog passthrough: if it
  is open, Tesla's camera can fog in winter and stock cruise will refuse for
  a reason that looks like an openpilot bug.
- The camera defog can draw about 10A; thin harness wire in series is not
  acceptable. Tinkla specifies #18 wire for its pins 6/7 — verify against
  your actual connector/readings before acting, check continuity, keep the
  fuse unchanged. (https://tinkla.us/index.php/AP1_Harness)

## Before you install anything

The default mode needs stock cruise, so prove the car is healthy first,
without the comma connected:

- Drive it on stock TACC and stock Autosteer and confirm both work. Note any
  Tesla warning exactly. If stock cruise refuses, fix that first — seatbelt,
  doors or frunk open, valet mode, low speed, and blocked camera or radar
  all refuse cruise on their own.
- Record the Tesla firmware version from the touchscreen. Every later report
  is worth much more with it. OTA 2026.26.1 was reported to break AP1
  visuals/driving with and without comma. Autopark and Summon are
  reported lost with a comma plugged in on other setups. Test them stock first.
- Verify steering-rack bolt recall 18V204000 completion by VIN before the
  first steering test; heavy steering or EPAS_w001 = stop, stock repair.
- A misaligned radar can latch cruise/Autopilot off for weeks (DI_w124,
  APP_w010) and looks like "comma won't engage". Photograph Service Mode
  radar status; alignment is a Tesla service procedure, not a toggle. A
  swapped/donor Bosch radar may have learned another VIN and be unreadable.
- Clean the radar face (low in the front bumper) and the camera area of the
  windshield. Early Bosch radars may have no heater, so a late-2014 car can
  lose radar to snow or ice that a newer car melts off. Check the **full**
  part number, not the A/B suffix: `1038224-00-A` and `1057551-00-B` are
  both reported no-heater. Check the label if you ever have it exposed; do
  not take the bumper off just to look. Radar calibration/alignment is a
  Tesla Toolbox service procedure, not something openpilot can do.
- `PM_w041_dasMIA` means the DAS (Autopilot) CAN node is missing. It is
  not a radar-calibration code. If you see it, A/B the car stock,
  unplugged, before blaming or adjusting anything.
- Stock AP1 limits, reported by owners and worth knowing before you blame
  the comma: cruise can turn itself off in bad weather, stopped vehicles
  are recognized poorly, and the car may read speed signs without changing
  speed for them.

## Mounting, with numbers

Calibration limits are tight: yaw must be within about **±3.96°**, and the
device must be within 4° left/right and 5° up or 9° down. One documented AP1
install (Jack Stromberg) failed at −4.03° yaw — 0.07° out — and needed a
full remount. That screen says **"Calibration Invalid"** with
the pitch and yaw right on it ("Remount Device (Pitch: …, Yaw: …)").
Photograph those numbers before you touch the mount.

- Mount before pulling the mirror. Have a second person check level/yaw from
  outside the windshield.
- On Model S, about 4–5 fingers down; higher can leave the device fully
  mirror-blocked. The driver camera must see the driver — camera driver
  monitoring replaces Tesla's torque nag, and the parked cabin-camera
  preview is part of setup.
- Tesla windshields are steep and curved: standard 3X mount vs 8-degree
  mount is a check, not an assumption.
- If calibration fails, use the pitch/yaw on the screen before remounting
  blind. Do not widen calibration limits in code.

## After the install

- The branch is `teslaopen/apone`. It builds on the comma, so the first start takes long. Keep the power on.
- The system version must be 20.8 afterwards (`cat /VERSION` over SSH).
- A model file of about 130 bytes is only a pointer: run `./tools/lfs.sh pull` over SSH and restart. The settings also have a check for this.
- Leave the comma running parked, and turn the car off and on once with a real sleep in between, before the first drive.

## If it says "Dashcam Mode" / "Car Unrecognized"

Two very different faults share this screen, and the logs tell them apart:

- **Some ECU responses, but no match:** unseen firmware. Normal — only two
  HW1 Model S steering (EPS) firmwares are known. This is the route flow
  below.
- **Zero ECU responses** (`fw_count: 0`, `ecu_responses: []`, VIN read
  failed, sometimes with CAN still valid): the car did not answer at all on
  that boot. That is timing, wake, heat, or hardware — not a new
  fingerprint. One documented HW1 boot like this worked normally after a
  restart, with heat the leading suspect. Let the device cool, reseat the
  plugs once, and retry parked. Save the logs **fast**, within minutes:
  the rolling log that shows the response count and temperature rotates
  away quickly.

Either way, do not force or guess a fingerprint; that is how the wrong
safety model meets a car. The offroad alert's "submit a pull request / join
discord.comma.ai" wording is upstream boilerplate, not this branch's flow.
Instead, the same day (free comma connect retention is only about 3 days):

1. Record a few minutes in dashcam mode with the car on.
2. Keep the device on Wi-Fi until the route uploads, and note the route ID.
3. Report it with the route, plus: Model S or X, year, trim, Tesla firmware
   version, whether AP1 / TACC is enabled and working, MCU1 or MCU2, the ECU
   response count, device temperature, and the EPS firmware from the logs if
   you can get it.

New fingerprints are added only from a real route. The same applies to every
bug report: upload on Wi-Fi the same day, note the route ID per test phase,
keep raw CAN, and say exactly what the screen said.

## By the exact words on the screen

Turn it off if you are driving. Note the time, the exact words and what you had just done with the stalk and the wheel, and keep the route. "Restart the car" means parked, and once.

| Exact words | What it means on AP1 | What to do |
|---|---|---|
| "Dashcam Mode" / "Car Unrecognized" | The car was not identified: unseen steering firmware, or zero ECU responses on that boot (wake, heat, plugs). See the section above | Cool, reseat plugs once, retry parked; save logs within minutes. Report the ECU response count. Never force a fingerprint |
| "openpilot Unavailable" / "Waiting to start" | The driving screen has had no selfdrive state for over 10 seconds after going onroad. It is a startup/process symptom, **not a car diagnosis** | Park, give it a minute once, then save the logs and report how long startup took and what else was on screen. Do not touch harness or fingerprints for this alone |
| "Communication Issue Between Processes" | A catch-all, with the service names under it. In the default steering-only mode a **missing or silent radar also lands here**, not under a radar warning | Photograph the service names first. Parked, check the radar plug and device temperature; do not guess cables at random |
| "Low Communication Rate Between Processes" | Something is running too slowly: a merge, thermal, or load problem, not a car signal | Stop and log it, with the device temperature. Do not drive through lag |
| "CAN Bus Disconnected: Likely Faulty Cable" / "CAN Bus Disconnected: Check Connections" | A whole bus is empty: loose plug, wrong 12V, bad cable, or the car side asleep | Meter 12V and ground (never colors), continuity, USB 3.1 Gen 2 cable, plugs clicked in |
| "Harness Relay Malfunction" | Panda can see a stock computer on the side it transmits from: harness relay or wiring. The "Contact comma.ai/support" line is upstream wording; this is a community fork | Do not drive on it. Check the harness and plugs parked, and report the route and which harness you have |
| "Steering Assist Temporarily Unavailable" (or "Steering Temporarily Unavailable") | Power steering is inhibited right now. A brief one around an override can be the car protecting itself; a lasting or repeating one is evidence we do not have yet | Take control and do not fight it. Report how long it lasted, speed, wheel angle, and the EPAS codes |
| "Cruise Fault: Restart the Car" | Tesla's cruise itself is faulted, so the default mode has nothing to engage from | Park, restart once, then prove stock TACC works alone before blaming the comma. Report Tesla's cluster warnings |
| "Calibration Invalid" / "Remount Device (Pitch: …, Yaw: …)" | The mount is outside the tight limits (yaw about ±3.96°). The numbers are on the screen | Photograph pitch and yaw, then remount with a second person checking level. Do not widen limits in code |
| "Radar Error: Restart the Car" | Dirty or faulted radar — but this alert **only exists with openpilot speed control on**. In the default mode a dirty radar is silent, so no warning does not mean a healthy radar | Clean the radar face, check for ice, stay steering-only. Report the weather and whether Tesla warned about radar visibility |
| "Pedal Pressed" | Brake, or the accelerator if "disengage on accelerator" is on. There is **no deadband**: one count of pedal position is "pressed", so a pedal that does not rest at exactly zero can refuse or drop engagement | Foot fully off, check that setting, and report the logged pedal position at rest. Do not add a guessed deadband |
| "Process Not Running" | A software process exited; its name is under the title (reported examples elsewhere: `dmonitoringmodeld`, `encoderd`) | Photograph the names, reboot parked once. If it repeats, stop and report the names and route |
| No GPS / wrong position, and no warning | There is no GPS warning to wait for; a coated windshield can block GPS quietly. It does not gate steering here | Note it in the report; do not diagnose the car from it |
| "Driving Model Lagging" | The driving model is dropping frames, shown as a percentage; usually heat or load | Stop, let it cool, log the percentage and temperature |
| "Excessive Actuation" | The car moved far harder than it should have while openpilot was active. It also leaves an offroad alert that blocks the next start | Leave it off. Do not clear the alert and retry blindly; save the route the same day and report it first |
| "Steer ratio mismatch" / "Steering misalignment detected" / "Abnormal tire stiffness" | What openpilot learned about your steering or tires is outside sanity limits: alignment, tire pressure or size, a loose mount, or bad sensor data. The value is on the screen | Photograph the value, check tires, pressure, alignment, and mount. Report tire size and whether the car is S or X |
| "Pay Attention" / "Driver Distracted" / "Touch Steering Wheel: No Face Detected" / "Too Distracted" | Driver monitoring: it cannot see you watching the road, or it locked you out after repeated distraction. A mirror-blocked or badly aimed device causes the no-face version | Eyes on the road, hands on the wheel. Parked, check the cabin-camera preview and mount. Never weaken or bypass monitoring |

| Symptom | Likely cause | What to do |
|---|---|---|
| Model file ~130 bytes, or broken/missing UI fonts and icons | Git LFS pointers | `./tools/lfs.sh pull` over SSH, reboot, re-check 69,699,274 bytes and the 41,289,720-byte updater |
| First boot takes very long, reflashes, or loops on the updater | AGNOS pin (20.8) differs, or the updater is an LFS pointer | Let it finish on steady power; never unplug mid-reflash. Afterwards `cat /VERSION` must say `20.8` |
| No car at all | Loose plug, wrong 12V, bad cable | Meter 12V/ground (not colors), continuity, USB 3.1 Gen 2 cable |
| "Seizures": frozen or rebooting comma | Multiple reboot reports on other AP1 forks, cause unestablished there and here | Park, photograph the screen, note temperature and power, save logs fast. Do not keep rebooting and driving |

Thanks to the xnor project, Tinkla and Unity, and Jack Stromberg, whose work and install notes this comes from.
