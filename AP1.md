# openpilot 1.0 for Tesla AP1 (Model S / X)

AP1 is Tesla's first Autopilot hardware (roughly late 2014–2016). This branch
is the community xnor AP1 car port merged with upstream openpilot 1.0, with
plain-language setup and the safest mode as the default:

> **Tesla's cruise control controls speed. openpilot only steers.**
> openpilot speed control (Autospeed) is experimental, **off by default**,
> and not proven on these cars.

This is a community fork. It is not made, tested, or supported by comma or
Tesla. You are the driver at all times. If anything behaves unexpectedly,
turn it off and leave it off.

## Who this is for — and who it is not

- Tesla Model S with AP1 and **working stock Traffic-Aware Cruise Control
  (TACC)**. The default mode engages from stock cruise, so working TACC is
  required, not optional.
- Model X with AP1: code exists, but it is **untested on this branch**.
  Treat it as an experiment and report routes.
- **Not supported:** AP1 hardware with Autopilot convenience features
  disabled or never purchased (some early cars have the hardware and safety
  features only, with no TACC), pre-AP cars (different fork and harness),
  and the comma three (deprecated). Check that stock TACC works before you
  buy anything.

## What you need

- A comma 3X (the primary target; the setup guide is built for its screen).
- An AP1 harness that intercepts both the camera and radar wiring:
  - **Bought:** the xnor AP1 harness (the easy route).
  - **DIY:** the Tesla ends are TE MQS 0.63 mm, keying B, 2.54 mm pitch —
    housing `1-1743282-2`, header `1-1743284-2`, terminals `5-963715-1`.
    Pitch alone does not make a generic kit mate; the keying has to match.
    Use locking connectors, not screw blocks (vibration). The defog pins are
    passthrough and IGN is unused.
- A USB 3.1 Gen 2 cable to the OBD-C port.
- Wi-Fi, steady power, storage headroom, and time. Spare mount/adhesive.

### Harness pitfalls

- **Meter-verify 12V and ground. Never trust wire colors** — on at least one
  documented AP1 install Tesla's red wire was not 12V and the blue one was.
- Model S installs at the mirror camera housing; the mirror must fully snap
  back. Model X installs behind the glovebox (trim, Torx, and several
  light/sensor/actuator connectors).
- Check continuity on every path and check for a 12V-to-ground short before
  the harness ever meets the car.

## Mounting, with numbers

Calibration limits are tight: yaw must be within about **±3.96°**, and the
device must be within 4° left/right and 5° up or 9° down. One documented AP1
install (Jack Stromberg) failed at −4.03° yaw — 0.07° out — with only
"Unable to calibrate" to show for it, and needed a full remount.

- Mount before pulling the mirror. Have a second person check level/yaw from
  outside the windshield.
- On Model S, about 4–5 fingers down; higher can leave the device fully
  mirror-blocked. The driver camera must see the driver — camera driver
  monitoring replaces Tesla's torque nag, and the parked cabin-camera
  preview is part of setup.
- Tesla windshields are steep and curved: standard 3X mount vs 8-degree
  mount is a check, not an assumption.
- If calibration fails, read pitch/yaw from the log before remounting blind.
  Do not widen calibration limits in code.

## Install

Custom Software, exactly this string (a typo fails with no warning):

## `therotherman/ap1-autospeed-1.0`

Settings → Software → Uninstall, then Custom Software. Uninstall wipes
settings and calibration, so note your current setup first.

Know before you start:

- This is a **source branch, not a prebuilt release**. It downloads about
  **911 MB** of model files (including a big model the 3X never uses) and
  builds on device. Expect it to take a long time and reboot.
- This branch pins **AGNOS 20.8** (`launch_env.sh`). If your device is on a
  different AGNOS, first launch may **reflash the OS — do not let it lose
  power**. Keep another device known-good if you have one, and do not accept
  an in-device software update the night before a test drive. Updates only
  parked, on Wi-Fi, with the branch name re-verified.
- **Hard gate after the build:** the driving model must be real, not a
  pointer. `openpilot/selfdrive/modeld/models/driving_supercombo.onnx`
  should be **69,699,274 bytes**. About 130 bytes means a Git LFS pointer —
  the installer was too old. Run `./tools/lfs.sh pull` on device (SSH) and
  reboot. UI assets (fonts, icons) are LFS too, so a pointer-only tree can
  also boot to a broken UI; if the screen looks wrong, check LFS first.
- Recovery if an install goes wrong: SSH fallback, or factory reset /
  flash.comma.ai. Photograph any build error exactly.
- Confirm the version shows 1.0 and Settings → Developer →
  "openpilot Speed Control (Experimental)" is **off**.
- **Soak test before any drive:** leave the 3X running disconnected, then
  parked, and check for communication-rate errors, process lag, or thermal
  warnings. Fork merges have produced "Low Communication Rate" errors
  before. If you see one, that is a stop-and-log, not a cable-swap guess.

Then open **Settings → Device → Tesla AP1 Setup** with the car off. It walks
through setup one step at a time and closes itself the moment the car is
turned on, so it can never cover the driving screen.

## Driving it

- **Tesla, normal commands:** one pull is stock TACC, two pulls is stock
  Autosteer. openpilot is completely passive — panda forwards the stock
  steering and speed messages and blocks every openpilot transmit.
- **openpilot:** with cruise off, press the cruise stalk **down twice**
  within a second, then pull once if cruise has not already started
  (period manuals say up/down can itself set/engage cruise, and the second
  down may lower the set speed by 1 mph — check the cluster). Neither
  system steers for about 1.5 s while panda decides; then openpilot
  engages. If down does not engage cruise on your firmware, the double
  down arms openpilot for 10 s and the single pull completes it. No cruise
  command is ever synthesized. The openpilot screen engaging means comma;
  Tesla's cluster steering-wheel icon means Tesla. To switch, cancel first.
  Stalk values (0x045 DN_1ST/DN_2ND) are DBC/manual evidence, **not yet
  capture-proven on a 2014 car** — see the capture gate below.
- **Off:** brake, or cancel cruise. Holding the wheel firmly only pauses
  steering while you hold it — it can come back when you let go — so it is
  not an off switch. Gas alone only overrides speed unless "disengage on
  accelerator" is on.
- First drive: empty straight road, clear lane lines, daylight, dry, slow,
  no passengers or kids, no curves/intersections/cars near you. Let
  calibration finish on a straight road. Verify in order: engages cleanly,
  steers centered, stock TACC still controls speed, brake and cancel both
  disengage, no faults. Any fault = off, get logs, do not retry blindly.
- Capture gate before trusting the choice: log stalk 0x045, camera
  steering 0x488, DAS_control 0x2b9 and cruise 0x368 through single pull,
  double pull, double down, cancel and brake. Confirm down is 32/8, what
  the first down does to cruise and set speed, and that factory steering
  is type 1. If any differ, stop — the signal assumption is wrong. The Bosch radar can
  take a few seconds to wake after ignition; a lasting radar fault is a
  stop, never something to ignore or toggle away.

## Autospeed / openpilot speed control — the honest version

Off by default, behind Settings → Developer → "openpilot Speed Control
(Experimental)", and **not proven on AP1**. No source checked for this branch
has a demonstrated AP1 longitudinal drive behind its numbers. Specifically:

- The cruise set-speed signal is **unverified, and the references conflict**:
  Unity and xnor disagree on the bit layout of `DI_state` (0x368) —
  `DI_digitalSpeed` and `DI_cruiseSet` are swapped between them. A stock-TACC
  capture (set well above and below actual speed, raw 0x368 bytes, cluster
  set/displayed speed) is **mandatory before openpilot speed control**.
  Steering-only is unaffected.
- No hold command is sent: the car may creep or roll back at a stop, and
  resume may need the stalk or gas. Jerk recovery after a gas override can
  take about 20 seconds. It may affect automatic emergency braking.
- Only after parked and steering-only checks pass and logs are reviewed,
  parked when you flip it, empty road, in order: highway follow, slow for a
  lead, stop behind a lead, hold, resume, lights/stop signs last. Stay ready
  to brake yourself at all times.

## If it says "Car Unrecognized"

Normal for unseen firmware — only two HW1 Model S steering (EPS) firmwares
are known. Do not force or guess a fingerprint; that is how the wrong safety
model meets a car. Instead, the same day (free comma connect retention is
only about 3 days):

1. Record a few minutes in dashcam mode with the car on.
2. Keep the device on Wi-Fi until the route uploads, and note the route ID.
3. Report it with the route, plus: Model S or X, year, trim, whether AP1 /
   TACC is enabled and working, MCU1 or MCU2, and the EPS firmware from the
   logs if you can get it.

New fingerprints are added only from a real route. The same applies to every
bug report: upload on Wi-Fi the same day, note the route ID per test phase,
keep raw CAN, and say exactly what the screen said.

## Troubleshooting

| Symptom | Likely cause | Do this |
|---|---|---|
| Install does nothing / fails silently | Typo in `owner/branch` | Re-enter `therotherman/ap1-autospeed-1.0` exactly |
| Model file ~130 bytes, or broken/missing UI fonts and icons | Git LFS pointers | `./tools/lfs.sh pull` over SSH, reboot, re-check 69,699,274 bytes |
| First boot takes very long / reflashes | AGNOS pin (20.8) differs | Let it finish on steady power; never unplug mid-reflash |
| Car Unrecognized / dashcam only | Unseen EPS firmware, or harness not seated | Reseat plugs once; then the same-day route flow above. Never force a fingerprint |
| No car at all | Loose plug, wrong 12V, bad cable | Meter 12V/ground (not colors), continuity, USB 3.1 Gen 2 cable |
| Radar fault that lasts | Plug, dirty or faulted radar | Stop and check. A dirty radar must fault; there is no ignore toggle here on purpose |
| Double down does not choose openpilot, or wrong system engages | Stalk/steering signal assumption wrong | Cancel, save the route, report it |
| "Unable to calibrate" | Yaw outside ±3.96°, or pitch | Read pitch/yaw from the log, then remount with a second person checking level |
| Low Communication Rate / lag | Merge or thermal problem | Stop and log; do not guess cables |
| Steering comes back after you held the wheel | That is an override, not off | Brake or cancel cruise to turn it off |
| Speed control feels wrong, creeps, won't resume | It is experimental and unproven | Turn it off, stay steering-only, report the route |

## Update and rollback

Update only parked, on Wi-Fi, never the night before a test drive, and
re-verify the branch name and the LFS hard gate afterwards. To go back:
Uninstall → Custom Software → `xnor-tech/xnor` (the known community AP1
branch). Settings and calibration are redone each time, and a different
AGNOS pin may reflash again.

## Credits and disclaimer

comma (openpilot), the xnor project (the AP1 port this is built on), Tinkla /
Unity (the earlier AP1 work, historical context), Jack Stromberg (documented
AP1 install and the upstream HW1 pull request), and everyone who uploads a
route that turns a guess into evidence.

No warranty. This branch has not been validated on your car, Model X is
untested, and openpilot speed control on AP1 is unproven. Nothing here
recommends steering without stock cruise, ignoring radar or CAN faults,
bypassing fingerprinting, or weakening driver monitoring. Drive like it can
be wrong, because it can.
