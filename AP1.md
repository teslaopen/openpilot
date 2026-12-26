# openpilot 1.0 for Tesla AP1 (Model S / X)

AP1 is Tesla's first Autopilot hardware (roughly late 2014–2016). This branch
is the community xnor AP1 car port merged with upstream openpilot 1.0, with
plain-language setup and the safest mode as the default:

> **Tesla's cruise control controls speed. openpilot only steers.**
> In that default comma mode Tesla cruise still slows for the car ahead
> and speeds back up to the speed you set, exactly as stock TACC does —
> panda forwards Tesla's speed message untouched.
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
  buy anything. That includes cars **software-disabled later** — reported
  after an MCU swap, and after Tesla's servers ("the mothership") turned
  AP1 off. Such a car may still be *recognized* and simply never engage,
  because this branch starts from factory cruise. No setting here fixes
  that. ACC-only cars (cruise but no Autosteer) are untested, and plain
  fixed-speed cruise is unsupported. Reports exist of other, older
  projects doing longitudinal-only work on a software-disabled car; that
  is not this branch, and it is not proven full steering support either.
- **Leave Tesla Autosteer enabled in the car's settings.** Unlike newer
  Teslas, do not set an AP1 car to TACC-only for openpilot: this branch has
  no such settings lockout, regular stalk commands are supposed to stay
  factory, and Autopark needs Autosteer enabled. There is no driver-profile
  workaround here.

## What you need

- A comma 3X (the primary target; the setup guide is built for its screen).
  The comma four is **not validated** on this branch, whatever other forks
  report.
- An AP1 harness that intercepts both the camera and radar wiring:
  - **Bought:** the xnor AP1 harness (the easy route).
  - **DIY:** the Tesla ends are TE MQS 0.63 mm, keying B, 2.54 mm pitch —
    housing `1-1743282-2`, header `1-1743284-2`, terminals `5-963715-1`.
    Pitch alone does not make a generic kit mate; the keying has to match.
    Use locking connectors, not screw blocks (vibration). The defog pins are
    passthrough and IGN is unused.
- A USB 3.1 Gen 2 cable to the OBD-C port. A cable that is not really
  USB 3.1 Gen 2 is a prime suspect for a car that is not seen at all.
- Not interchangeable: the Tinkla OBD-C harness is a **pre-AP** part and is
  incompatible with AP1. Clone comma/panda hardware is unsupported. A DIY
  harness built to the connector spec above is a different thing from a
  clone device, and it is on you to meter-verify it.
- Model X reports mention a different adapter and dual-CAN/dual-panda
  setups on some cars. This branch treats X like S, on one panda. Do not
  assume an S harness fits your X, and do not force a fingerprint to make
  it look recognized.
- Wi-Fi, steady power, storage headroom, and time. Spare mount/adhesive.

### Harness pitfalls

- **Meter-verify 12V and ground. Never trust wire colors** — on at least one
  documented AP1 install Tesla's red wire was not 12V and the blue one was.
- Model S installs at the mirror camera housing; the mirror must fully snap
  back. Model X installs behind the glovebox (trim, Torx, and several
  light/sensor/actuator connectors).
- Check continuity on every path and check for a 12V-to-ground short before
  the harness ever meets the car. That includes the defog passthrough: if it
  is open, Tesla's camera can fog in winter and stock cruise will refuse for
  a reason that looks like an openpilot bug.
- The camera defog can draw about 10A; thin harness wire in series is not
  acceptable. Tinkla specifies #18 wire for its pins 6/7 — verify against
  your actual connector/readings before acting, check continuity, keep the
  fuse unchanged. (https://tinkla.us/index.php/AP1_Harness)

### Before you install anything

The default mode needs stock cruise, so prove the car is healthy first,
without the comma connected:

- Drive it on stock TACC and stock Autosteer and confirm both work. Note any
  Tesla warning exactly. If stock cruise refuses, fix that first — seatbelt,
  doors or frunk open, valet mode, low speed, and blocked camera or radar
  all refuse cruise on their own.
- Record the Tesla firmware version from the touchscreen. Every later report
  is worth much more with it. OTA 2026.26.1 was reported to break AP1
  visuals/driving with and without comma. Autopark and Summon are reported
  lost with comma plugged in on other setups, maintainer-confirmed there.
  This branch is built so that cruise-off is the stock car (see Driving
  it), but that is code-checked, **not a claim Autopark or Summon works**:
  test stock first in a safe empty area, A/B plugged against unplugged,
  and report the route either way.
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
full remount. On this branch that screen says **"Calibration Invalid"** with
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

## Install

Custom Software, exactly this string (a typo fails with no warning):

## `teslaopen/ap1`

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
  parked, on Wi-Fi, with the branch name re-verified. **Then confirm it
  actually changed:** over SSH, `cat /VERSION` must say `20.8`. An older
  AP1 branch had an updater that could crash and leave the wrong AGNOS in
  place; this branch carries upstream's fixed updater, but "it rebooted" is
  not proof. If `/VERSION` is not 20.8, or first launch loops on the updater
  instead of finishing, stop, photograph the screen, and check the LFS gate
  below before retrying.
- **Hard gate after the build:** the driving model must be real, not a
  pointer. `openpilot/selfdrive/modeld/models/driving_supercombo.onnx`
  should be **69,699,274 bytes**. About 130 bytes means a Git LFS pointer —
  the installer was too old. Run `./tools/lfs.sh pull` on device (SSH) and
  reboot. UI assets (fonts, icons) are LFS too, so a pointer-only tree can
  also boot to a broken UI; if the screen looks wrong, check LFS first. The
  AGNOS updater itself is LFS as well:
  `openpilot/common/hardware/comma/updater` should be **41,289,720 bytes**,
  not about 133.
- Recovery if an install goes wrong: SSH fallback, or factory reset /
  flash.comma.ai. Photograph any build error exactly.
- Confirm the version shows 1.0 and Settings → Developer →
  "openpilot Speed Control (Experimental)" is **off**.
- **Soak test before any drive:** leave the 3X running disconnected, then
  parked in the car, and check for communication errors, process lag, or
  thermal warnings. Fork merges have produced "Low Communication Rate
  Between Processes" before. If you see one, that is a stop-and-log, not a
  cable-swap guess. While parked, also cycle the car off and on (including a
  real sleep and wake, not just Park), turn the stalk follow-distance ring,
  and switch the blinkers and hazards on and off, watching for new warnings
  each time. In the logs, the panda safety model should stay `teslaLegacy`
  while the car is on — not fall back to `noOutput` — and transmit counters
  should move only when expected. Record the steering (EPAS) status and
  error codes at idle too; what is normal there is not proven yet. Note the
  device temperature: a hot device can fail to identify the car on one boot
  and work on the next.

Then open **Settings → Device → Tesla AP1 Setup** with the car off. It walks
through setup one step at a time and closes itself the moment the car is
turned on, so it can never cover the driving screen.

## Driving it

- **Cruise off is the stock car.** With cruise off, panda forwards the
  camera's steering and speed messages untouched and openpilot transmits
  nothing at all — not even an inactive frame or a cancel. Autopark
  initiation, emergency lane keep, and automatic emergency braking see
  the car Tesla built. Honest limit: the moment cruise engages, the power
  steering's frame source switches (stock frames are held back for the
  decision window), and how a real 2014 EPAS takes that switch is
  **capture-unproven**. That capture is a gate below, not a detail.
- Steering authority falls with speed, in openpilot's limits and the
  car's. There is no fixed "20 degree Tesla limit" to tune around; a curve
  it cannot hold at speed is a curve you slow down for.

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
  *engage* command is ever synthesized; like upstream, openpilot can send a
  silent cruise cancel when it must not be engaged. The openpilot screen
  engaging means comma; Tesla's cluster steering-wheel icon means Tesla.
  To switch, cancel first.
  Stalk values (0x045 DN_1ST/DN_2ND) are DBC/manual evidence, **not yet
  capture-proven on a 2014 car** — see the capture gate below.
- **Off:** brake, or cancel cruise. Those are the reliable off switches.
  The wheel is not an off switch: holding it lightly does **not** pause
  openpilot. It keeps steering and can push back, because it only stops
  when the car reports a hard hands-on level (`carcontroller.py`,
  `hands_on_level < 3`), which then turns openpilot steering off until
  cruise is cancelled and engaged again. You cannot feel exactly where that
  line is, so never test it to find out — brake or cancel when you want off. Gas alone only overrides speed unless
  "disengage on accelerator" is on.
- First drive: empty straight road, clear lane lines, daylight, dry, slow,
  no passengers or kids, no curves/intersections/cars near you. Let
  calibration finish on a straight road. Verify in order: engages cleanly,
  steers centered, stock TACC still controls speed, brake and cancel both
  disengage, no faults. Any fault = off, get logs, do not retry blindly.
- Capture gate before trusting the choice: log stalk 0x045, camera
  steering 0x488, DAS_control 0x2b9 and cruise 0x368 through single pull,
  double pull, double down, cancel and brake. Confirm down is 32/8, what
  the first down does to cruise and set speed, and that factory steering
  is type 1. If any differ, stop — the signal assumption is wrong. Also log
  the steering (EPAS) status and error codes at idle, engaged, and through
  one gentle override, plus the first steering command after the decision
  window. Also capture `0x488` gaps and EAC status/error across single-down,
  double-down, decision-window timeout and cancel. Also inventory
  `0x209`/`0x399`/`0x389`/`0x218` (present? bus? rate? — none is parsed
  here, and a 2020 report of a DAS brake request on `0x2b9` on the chassis
  bus is a thing to cross-check in the capture, not assume), census every
  `0x488` steering type the camera sends, log the accelerator pedal
  position at rest (see "Pedal Pressed" below), and check relay continuity
  with the panda in its no-output state. The key safe AEB check is passive:
  compare `DI_aebState` plugged against unplugged, parked and in ordinary
  driving — never by provoking AEB — and stop if plugging in faults it.
  Log EAC status/error across the cruise-off to decision-window frame
  switch, and A/B Autopark stock against plugged in a safe empty area.
- **Radar, honestly:** the Bosch radar can take a few seconds to wake after
  ignition. In the default steering-only mode a dirty or faulted radar
  shows **no openpilot warning at all** — that alert only exists when
  openpilot controls speed — so no warning does not mean the radar is
  healthy. Clean it, and believe Tesla's own radar-visibility warnings. A
  radar that is missing or silent does fault, but under a misleading name:
  "Communication Issue Between Processes" (see Troubleshooting). Never
  ignore or toggle away either one; there is no ignore toggle on purpose.

## Automatic emergency braking — the honest version

Keep Tesla's AEB and forward-collision warning on, and drive as if AEB may
not happen. Never test it. What the code does, checked in code and **not
proven on a car**:

- **Default (steering-only):** panda forwards the stock `DAS_control`
  message at all times in normal operation, cruise off included, so the
  stock AEB request is never replaced. Once panda has received an
  AEB-active frame it also blocks openpilot's cruise cancel. There is a
  fraction-of-a-second race in that cancel: a cancel already on its way
  before the AEB frame arrives is not recalled.
- openpilot steering does **not** switch itself off during stock AEB while
  comma is chosen; you get the critical "BRAKE!" alert and you are the
  driver. Tesla's emergency lane keep is forwarded with cruise off and in
  factory mode, but not while comma is chosen — comma is the steering then.
- **Experimental speed control:** the stock message is replaced only while
  comma is latched, and forwarded again only once an AEB-active frame has
  been received. Whether that first AEB frame itself gets through depends
  on hook ordering in panda firmware, unproven here, so it may be lost. An
  AEB *fault* event is suppressed while comma is latched. Whether the car
  accepts AEB again mid-engagement is unproven. openpilot cannot command
  AEB (panda refuses any AEB event from it) and its braking is limited.
  That is a NO-GO, stated plainly, not a tuning note.

## Autospeed / openpilot speed control — the honest version

Off by default, behind Settings → Developer → "openpilot Speed Control
(Experimental)", and **not proven on AP1**. No source checked for this branch
has a demonstrated AP1 longitudinal drive behind its numbers. In code the
planner does follow a lead car (radar/vision lead braking wins over the
cruise-speed target) and caps its target at the cruise set speed it is
given — but that set-speed signal is the unverified one below, so do not
read that as a promise it will speed back up to your set maximum.
Specifically:

- The cruise set-speed signal is **unverified, and the references conflict**:
  Unity and xnor disagree on the bit layout of `DI_state` (0x368) —
  `DI_digitalSpeed` and `DI_cruiseSet` are swapped between them. A stock-TACC
  capture (set well above and below actual speed, raw 0x368 bytes, cluster
  set/displayed speed) is **mandatory before openpilot speed control**.
  Steering-only is unaffected.
- No hold command is sent: the car may creep or roll back at a stop, and
  resume may need the stalk or gas. Jerk recovery after a gas override can
  take about 20 seconds. It may affect automatic emergency braking — see
  the AEB section above; that alone is a NO-GO until captured and proven.
- If the experimental toggle **turned itself off**, that is the safe
  direction, not a fault to defeat: the code removes it when the
  recognized car says alpha longitudinal is unavailable, and on release
  builds. This branch has no separate "legacy HW1 mode" toggle to enable
  first (HW1 is fingerprinted), so there is no toggle-order ritual here.
  Leave it off.
- Only after parked and steering-only checks pass and logs are reviewed,
  parked when you flip it, empty road, in order: highway follow, slow for a
  lead, stop behind a lead, hold, resume, lights/stop signs last. Stay ready
  to brake yourself at all times.

## Driving feel settings — what they do and do not do

Settings → Toggles has four driving-feel controls. Defaults are exactly the
previous behaviour; nothing changes until you move one.

- **Lane Position** (Center, or up to 60 cm left/right in 10 cm steps):
  while openpilot steers, gently prefer that side of the lane. It is a
  small, slow bias, not a lane change: it gives way to traffic, obstacles,
  lane changes, turn signals and your own steering, and it does nothing
  when lane lines are not seen clearly. Center means no correction at all.
- **Following Gap** (0.70–1.90 s; default 1.45 s, the previous standard),
  **Acceleration** (Gentle/Standard/Brisk) and **Braking Feel**
  (Smooth/Standard/Firm): these apply **only when openpilot controls
  speed** — the experimental Autospeed mode above. In the default mode,
  stock Tesla cruise (TACC) controls speed and keeps its own following
  settings; these three controls do nothing to it. Brisk never exceeds the
  previous maximum acceleration. Only Smooth limits comfort braking (to
  -1.0 metres per second squared); Standard (the default) and Firm have no
  comfort cap, so default braking is exactly the previous braking.
  Emergency braking, model-requested stops, end-to-end (e2e) model braking
  and curve slowing are never capped, whatever Braking Feel is set to.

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

## Troubleshooting, by the exact words on the screen

Search this page for the exact text you saw. Several of these names are
misleading on AP1, and that is the point of the table. For every row: turn
it off if you are driving, note the date and time, keep the device on Wi-Fi
so the route uploads the same day, and report the route ID, the exact screen
text, what you had just done with the stalk and wheel, and your Tesla
firmware version. The last column adds the one extra thing worth capturing
for that fault. "Restart the car" always means parked, once — if the fault
comes back, stop and log it instead of retrying.

| Exact screen text | What it means on AP1 | Safe next step, and what else to report |
|---|---|---|
| "Dashcam Mode" / "Car Unrecognized" | The car was not identified: unseen steering firmware, or zero ECU responses on that boot (wake, heat, plugs). See the section above | Cool, reseat plugs once, retry parked; save logs within minutes. Report the ECU response count. Never force a fingerprint |
| "Unknown Vehicle Variant" | **Not** an unrecognized car — it was recognized, then a needed CAN message was missing, late, or on the wrong bus (with openpilot speed control on, a silent radar lands here too). Stock Tesla driving may still work while the comma stays faulted | Park, check every plug once, do not touch fingerprints. Report the route and, if you can get it, the log line naming the missing bus and message |
| "openpilot Unavailable" / "Waiting to start" | The driving screen has had no selfdrive state for over 10 seconds after going onroad. It is a startup/process symptom, **not a car diagnosis** | Park, give it a minute once, then save the logs and report how long startup took and what else was on screen. Do not touch harness or fingerprints for this alone |
| "Controls Mismatch" | Panda's safety checks are failing: a required message missing or late (the stalk message counts), the safety model not what openpilot set, openpilot engaged while panda does not allow controls, or openpilot and panda disagreeing about who was chosen. The screen never names the message | Off, park, save the route with raw CAN. Note whether the car had just slept, woken, or been in Autopark, and the panda safety model in the logs if you can see it |
| "Communication Issue Between Processes" | A catch-all, with the service names under it. In the default steering-only mode a **missing or silent radar also lands here**, not under a radar warning | Photograph the service names first. Parked, check the radar plug and device temperature; do not guess cables at random |
| "Low Communication Rate Between Processes" | Something is running too slowly: a merge, thermal, or load problem, not a car signal | Stop and log it, with the device temperature. Do not drive through lag |
| "CAN Bus Disconnected: Likely Faulty Cable" / "CAN Bus Disconnected: Check Connections" | A whole bus is empty: loose plug, wrong 12V, bad cable, or the car side asleep | Meter 12V and ground (never colors), continuity, USB 3.1 Gen 2 cable, plugs clicked in |
| "Harness Relay Malfunction" | Panda can see a stock computer on the side it transmits from: harness relay or wiring. The "Contact comma.ai/support" line is upstream wording; this is a community fork | Do not drive on it. Check the harness and plugs parked, and report the route and which harness you have |
| "Nothing Is Steering" / "Cancel cruise now" (older builds: "Tesla and openpilot both requested") | Tesla's steering request appeared after openpilot was chosen, so **neither system steers** until cruise is off. Stock cruise may still control speed. Older builds called this "Invalid LKAS setting", which it is not | Drive it yourself, cancel cruise, then choose again from scratch. If it repeats, save the route and report your exact stalk sequence |
| "LKAS Fault: Restart the Car" | The power steering (EPAS) reports a real fault, and openpilot will not engage. LKAS is upstream's generic name for steering assist | Park, restart the car once, check Tesla's own warnings and stock Autosteer. Report the EPAS status and error codes from the logs |
| "Steering Assist Temporarily Unavailable" (or "Steering Temporarily Unavailable") | Power steering is inhibited right now. A brief one around an override can be the car protecting itself; a lasting or repeating one is evidence we do not have yet | Take control and do not fight it. Report how long it lasted, speed, wheel angle, and the EPAS codes |
| "Cruise Fault: Restart the Car" | Tesla's cruise itself is faulted, so the default mode has nothing to engage from | Park, restart once, then prove stock TACC works alone before blaming the comma. Report Tesla's cluster warnings |
| "Enable Adaptive Cruise to Engage" | Generic upstream wording: cruise is not available at all, not an instruction about the stalk. Seatbelt, doors, frunk, valet mode, low speed, or blocked camera/radar can all cause it | Read Tesla's cluster message and fix that first. Report that message exactly |
| "Calibration Invalid" / "Remount Device (Pitch: …, Yaw: …)" | The mount is outside the tight limits (yaw about ±3.96°). The numbers are on the screen | Photograph pitch and yaw, then remount with a second person checking level. Do not widen limits in code |
| "Radar Error: Restart the Car" | Dirty or faulted radar — but this alert **only exists with openpilot speed control on**. In the default mode a dirty radar is silent, so no warning does not mean a healthy radar | Clean the radar face, check for ice, stay steering-only. Report the weather and whether Tesla warned about radar visibility |
| "Pedal Pressed" | Brake, or the accelerator if "disengage on accelerator" is on. There is **no deadband**: one count of pedal position is "pressed", so a pedal that does not rest at exactly zero can refuse or drop engagement | Foot fully off, check that setting, and report the logged pedal position at rest. Do not add a guessed deadband |
| "Process Not Running" | A software process exited; its name is under the title (reported examples elsewhere: `dmonitoringmodeld`, `encoderd`) | Photograph the names, reboot parked once. If it repeats, stop and report the names and route |
| No GPS / wrong position, and no warning | There is no GPS warning to wait for; a coated windshield can block GPS quietly. It does not gate steering here | Note it in the report; do not diagnose the car from it |
| "Driving Model Lagging" | The driving model is dropping frames, shown as a percentage; usually heat or load | Stop, let it cool, log the percentage and temperature |
| "Excessive Actuation" | The car moved far harder than it should have while openpilot was active. It also leaves an offroad alert that blocks the next start | Leave it off. Do not clear the alert and retry blindly; save the route the same day and report it first |
| "Steer ratio mismatch" / "Steering misalignment detected" / "Abnormal tire stiffness" | What openpilot learned about your steering or tires is outside sanity limits: alignment, tire pressure or size, a loose mount, or bad sensor data. The value is on the screen | Photograph the value, check tires, pressure, alignment, and mount. Report tire size and whether the car is S or X |
| "Pay Attention" / "Driver Distracted" / "Touch Steering Wheel: No Face Detected" / "Too Distracted" | Driver monitoring: it cannot see you watching the road, or it locked you out after repeated distraction. A mirror-blocked or badly aimed device causes the no-face version | Eyes on the road, hands on the wheel. Parked, check the cabin-camera preview and mount. Never weaken or bypass monitoring |

Install and other symptoms:

| Symptom | Likely cause | Do this |
|---|---|---|
| Install does nothing / fails silently | Typo in `owner/branch` | Re-enter `teslaopen/ap1` exactly |
| Model file ~130 bytes, or broken/missing UI fonts and icons | Git LFS pointers | `./tools/lfs.sh pull` over SSH, reboot, re-check 69,699,274 bytes and the 41,289,720-byte updater |
| First boot takes very long, reflashes, or loops on the updater | AGNOS pin (20.8) differs, or the updater is an LFS pointer | Let it finish on steady power; never unplug mid-reflash. Afterwards `cat /VERSION` must say `20.8` |
| No car at all | Loose plug, wrong 12V, bad cable | Meter 12V/ground (not colors), continuity, USB 3.1 Gen 2 cable |
| Double down does not choose openpilot, or the wrong system engages | Stalk/steering signal assumption wrong on your firmware | Cancel, save the route, report it with the capture-gate signals |
| openpilot kept steering while you held the wheel, or would not come back after a hard takeover | A light hold does not pause it; only a hard takeover turns it off, until cruise is cycled | Brake or cancel cruise to turn it off; cancel and choose again to restart |
| Speed control feels wrong, creeps, won't resume | It is experimental and unproven | Turn it off, stay steering-only, report the route |
| The experimental speed toggle turned itself off | The code removes it when the recognized car says it is unavailable, and on release builds. Safe direction | Leave it off. There is no legacy-HW1 toggle order on this branch |
| It worked after sitting overnight | An anecdote reported elsewhere (a `0x488` safety alert gone next morning), cause unestablished. Sleep/wake can clear state without fixing anything | Do not call it fixed. Save both routes and report the sleep/wake sequence |
| "Seizures": frozen or rebooting comma | Multiple reboot reports on other AP1 forks, cause unestablished there and here | Park, photograph the screen, note temperature and power, save logs fast. Do not keep rebooting and driving |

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

## Extra cameras (backup / mirror) — check only

Settings > Device > **Extra Cameras** (car off) checks whether this comma
can use a cheap backup or mirror camera. Plug a USB camera into the spare
USB-C port — never the car cable port — or an analog (CVBS) camera through
a USB capture dongle, then tap CHECK. Three cameras need a powered hub.

- "Camera found and ready" — the comma sees it as a video device.
- "Camera plugged in, but this comma is missing the driver" — the camera
  is fine; the comma's system needs the USB camera driver added. Send the
  small line at the bottom of the screen when reporting this.
- "No extra camera found" — nothing camera-like is plugged in.

This check only looks; it does not show, record, or monitor the camera
yet, and the driving model cannot use rear or side views.
