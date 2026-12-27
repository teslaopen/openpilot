# Tesla Model S HW1 (AP1) on openpilot 1.0 — teslaopen `apone`

> **First-drive check — set-speed display:** the port reads the set speed from byte 6 of DI_state (0x368). A tester confirmed that byte on a pre-AP Model S, whose fields were swapped before that; nobody has confirmed it on HW1. On your first drive, set cruise to a known speed (e.g. 28 mph) and confirm the comma shows the same number; report any mismatch before using Speed Control.

Experimental. Not proven on a car yet. Read this before installing. Harness, mounting and what the messages on the
screen mean: [owner's guide](docs-ap1/owners-guide.md).

`apone` is the only AP1 branch for openpilot 1.0. It takes the place of `ap1-1.0` (December 25, 2026): a comma
that runs `ap1-1.0` gets no updates until you pick `apone` as the branch in its software settings, or install
`teslaopen/apone` again. The branch `ap1-1.0`
in teslaopen/opendbc has to stay, this branch needs it.

## What this is

Upstream openpilot 1.0 release commit `5df3948` (the commit that shipped
as 1.0, four commits after the `v1.0` tag `8773a6b`: Scarab model rename
plus mici UI tweaks), plus:

- **JackStromberg's Model S HW1 opendbc port** — his three commits
  (car, safety, Bosch radar) cherry-picked with authorship intact onto
  the opendbc pin that shipped with 1.0 (`66b40028`). All HW1 car,
  safety, and radar code is his work; credit and thanks to Jack
  Stromberg. teslaopen/opendbc branch `ap1-1.0` carries it.
- The teslaopen layer: driving-feel options, "openpilot Speed Control
  (gas + brake)" naming, Tesla Emergency Braking (AEB) option, Extra
  Cameras check, Developer update history, update-dialog scroll fix.

**Model S HW1 2014–16 only.** No Model X HW1 support in this port.
Cars without the Autopilot camera (pre-AP sharing EPS firmware) are
detected via the missing `0x488` camera message and go dashcam-only.

This branch does **not** carry the xnor stalk-latch architecture or
pandad changes from the live `ap1` branch. Engagement is upstream-style:
openpilot engages/disengages with the car's cruise control.

## Default behaviour (stock/safe)

- **Tesla cruise (TACC) controls speed, openpilot only steers.**
  "openpilot Speed Control (gas + brake)" is **off** by default.
  In this mode the 1.0 autospeed planner output is never actuated
  (`controlsd.py`: `longActive` requires
  `CP.openpilotLongitudinalControl`), so openpilot will **not** stop
  for red lights or stop signs, and does not change Tesla cruise
  behaviour. Any stop-line display is cosmetic only.
- **Tesla Emergency Braking (AEB) is on** (see below).
- Driving-feel defaults reproduce stock behaviour exactly: lane
  position Center (0 cm = zero correction), following gap 1.45 s,
  acceleration Standard, braking Standard.

## Options (everything tuneable in the interface)

| Option | Where | Default | Range / units | Applies |
|---|---|---|---|---|
| Lane position | Settings → Toggles → Driving feel | Center | −60…+60 cm, 10 cm steps, left/right | Live (~1 s), whenever openpilot steers. Bounded, yields to lane lines/obstacles; 0 = exactly stock |
| Following gap | Settings → Toggles → Driving feel | 1.45 s | 0.70–1.90 s (7 steps) | Live; only with Speed Control on (stock Tesla Traffic-Aware Cruise Control, TACC, keeps its own gap) |
| Acceleration profile | Settings → Toggles → Driving feel | Standard | Gentle / Standard / Brisk | Live; only with Speed Control on. Never above the existing accel ceiling |
| Braking profile | Settings → Toggles → Driving feel | Standard | Smooth / Standard / Firm | Live; only with Speed Control on. Only Smooth limits comfort braking (to -1.0 metres per second squared); Standard and Firm have no comfort cap, so the Standard default is exactly the previous braking. Emergency braking, model-requested stops, end-to-end (e2e) model braking and curve slowing are never capped |
| openpilot Speed Control (gas + brake) | Settings → Developer | **Off** | On/off, confirm dialog | Restarts openpilot. On = openpilot controls gas+brake incl. autospeed slowing/stopping decisions. Experimental, unproven on HW1 |
| Tesla Emergency Braking (AEB) | Settings → Developer (HW1 only) | **On** | On/off, confirm dialog to turn off | Restarts openpilot. Only has an effect with Speed Control on (below) |
| Extra Cameras check | Settings → Device → Extra Cameras → CHECK | — (button) | Read-only USB camera probe, car off | On demand. Does not show/record the camera |
| Update history | Settings → Developer → Update history → VIEW | — (button) | Recent RELEASES.md entries | On demand |

More options, from the pre-AP branch: [docs-ap1/options.md](docs-ap1/options.md). With the new menus on, all settings are in eight groups and the places above don't apply; the old pages come back with **New menus** off.

Safety bounds are enforced in code (`driving_prefs.py` clamping,
planner caps, panda safety limits). Options tune within those bounds;
no option disables panda safety checks.

## Tesla Emergency Braking (AEB) — how it works here

Verified in code, not assumed:

- The Autopilot camera sends `DAS_control` (0x2b9). Its `DAS_aebEvent`
  field is 1 while stock AEB is active.
- With Speed Control **off** (default), that message is always
  forwarded to the car: AEB is untouched, exactly as stock.
- With Speed Control **on**, panda normally blocks the camera's
  `DAS_control` and openpilot sends its own — **except** during an AEB
  event, when the camera's frame is forwarded and openpilot pauses its
  own speed commands (opendbc `safety/modes/tesla.h` fwd/tx hooks;
  `car/tesla/interface.py`: "Stock AEB is kept"). So AEB is *kept*, not
  switched off — but that is not a guarantee it behaves exactly as
  stock: panda looks at who may send before it reads the message, so the
  first AEB frame is lost (40 ms, about 1 m at 60 mph). openpilot on
  Model 3 and Y has the same. With Speed Control off nothing is lost.
- Turning **Tesla Emergency Braking (AEB) off** sets a panda safety
  flag so the camera's `DAS_control` is blocked even during an AEB
  event. openpilot still cannot command AEB itself and still pauses
  its speed commands while the camera reports AEB, so the car may
  coast or fault. Whether this fully disables Tesla-side AEB (any
  parallel path) is **unproven** — nobody has verified it on a car,
  and you should never provoke an AEB event to test it. The flag is
  only honoured in the same debug/alpha builds that allow Speed
  Control; a release panda ignores it and keeps AEB forwarding.
- Default is On. Turning it off is explicit opt-in with a confirmation
  dialog, and it does nothing while Speed Control is off.

## Honest limits (read before driving)

- **A light hold on the wheel does not pause steering.** Steering
  pauses only on a firm takeover (hands-on level 3), brake, or
  cancelling cruise. Don't expect a light touch to hand control back.
- **Autosteer has to be off on the car's screen.** With it on, openpilot
  doesn't engage and cancels the car's cruise. The alert says so.
- **Don't use Autopark or Summon with the comma plugged in.** openpilot
  keeps quiet while they steer, but not in their pause and abort states.
- **"TAKE CONTROL IMMEDIATELY" can be followed by steering that comes back
  by itself.** When the program that steers crashes, it starts again
  within about 2 s and goes on without a new pull of the stalk. Take the
  wheel, and cancel cruise if you don't want that.
- **Driver monitoring can't slow the car with Tesla's cruise.** It warns,
  loudly, and the car keeps its speed. Only with Speed Control on does
  openpilot slow down for a driver who doesn't answer.
- **Stock emergency lane keep is not intact.** The camera's emergency
  lane-keep steering (type 3) is never forwarded in this port, and
  openpilot may not send it. Do not rely on Tesla ELK while openpilot
  is installed on this branch.
- **Calibration needs straight driving above 15 mph**
  (`calibrationd.py`: `MIN_SPEED_FILTER = 15 mph`). Below that, or in
  constant curves, calibration will not progress; a stale calibration
  is not refreshed by slow driving.
- **Check the live Speed Control state, don't assume it.** The
  Developer toggle shows the current setting; on release builds Speed
  Control is forced off even if the setting was left on from another
  branch, and the toggle is hidden.

## Blind spot, and a comma from another car

- **Blind spot:** the camera reports it in `DAS_status` (0x399). With a car
  there, a lane change waits ("Car Detected in Blindspot"), and one that
  would start on the signal alone needs a push on the wheel afterwards. If
  the car doesn't send the message, or it stops, nothing is checked and
  nothing else changes. Not seen on a car yet, so look yourself.
- **Speed Control goes off by itself** at the first start in this car after
  the comma was in another one. Lane position, gap and the other options
  stay as they were: check them.
- **Steering firmware:** the car is recognised by the steering unit's
  answer. Two answers are known; another one gives dashcam mode.

## Panda

Panda pin is upstream openpilot 1.0's (`2ac5253d`), **not** the
xnor-tech panda (`a797998`) used by the live `ap1` branch. The HW1
safety mode lives in opendbc and is compiled into panda from the
opendbc pin. If the upstream panda pin proves incompatible on device,
that is a decision to revisit with evidence — safety code is never
weakened to make something pass.

## Before any road test

Parked checks first: correct fingerprint (Model S HW1, not
dashcam-only), radar present or `radarUnavailable` understood,
steering angle commands with no EPAS fault, stock TACC
engage/disengage, brake override, Autopark/Summon exclusion, defog and
12 V harness checks unchanged from the live branch. Speed Control only
after the stock-TACC steering path is validated. Never test AEB by
provoking it; the passive check is AEB availability plugged vs
unplugged, parked.

Off the car (December 27, 2026): everything builds except the two driving
models, which only the device can fetch, and simulated drives run the real
programs against the real panda safety code. On-car behaviour of this
branch is untested as of writing.
