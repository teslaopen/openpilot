# Closed-course joystick: who may send what, and what releases it

Status: text only. No code in this commit, nothing on any screen changes, and
with every option off the car behaves exactly as before. Written for Claude to
check before any code. Base checked: `preapone` at `bdf3e27` (2026-12-25).
Line numbers below are that base; they will move.

Plain words first. CAN is the car's internal network (controller area
network). EPAS is the electric power-assisted steering unit. The panda is the
safety board between the comma and the car. "Arm" means the driver has gone
through a parked checklist that gives the joystick permission to steer.
"Deadman" means a button the driver must keep holding; letting go releases
the joystick at once.

## Short answer

Do not switch on the upstream joystick debug mode on this car as it stands.
The pieces are useful, but the authority path is wrong for a 2012-2014
pre-Autopilot Model S in five specific ways, each shown in the code below.
A bounded version is possible without touching the panda: steering only,
armed parked, deadman held, hard speed and angle caps in the gate, instant
release on every driver override, and the normal stalk engage still required.
Speed stays with the driver's foot or the car's own cruise, set by the
driver. This car has no software friction brake, so no version of this can
brake, stop, or hold the car; the text on screen must say so.

## What exists today, exactly

1. **The joystick replaces the normal controller.** With
   `JoystickDebugMode` on, `controlsd` does not run and `joystickd` runs
   instead (`openpilot/system/manager/process_config.py:35-39`, `:138` and
   the `controlsd` line). `joystickd` publishes `carControl` itself
   (`openpilot/tools/joystick/joystickd.py:24-25`). Everything `controlsd`
   normally gates — planner limits, driver-monitoring responses inside the
   controller, lateral and longitudinal control laws — is simply not in the
   path. `selfdrived` still runs and still owns the engage state machine
   (`openpilot/selfdrive/selfdrived/state.py`), and `joystickd` follows it:
   lateral active only while `selfdriveState.active` and no steering fault
   (`joystickd.py:36`), longitudinal only while enabled, no longitudinal
   override event, and the car reports openpilot longitudinal control
   (`joystickd.py:37`).

2. **There is no deadman.** The message has a buttons field
   (`openpilot/cereal/log.capnp`, `Joystick` struct: `axes @0`,
   `buttons @1`), but the sender never fills it. `joystick_control.py`
   tracks a cancel button locally (`:47`, `:71-76`) and then sends only the
   two axes (`:95-107`). The axes latch: keyboard presses step a value that
   stays (`:18-36`), and a gamepad axis keeps its last value. The only
   release is packet freshness: axes reset to zero if no `testJoystick`
   packet arrived for 0.2 seconds (`joystickd.py:43-49`). A sender that
   keeps sending a latched axis at 100 Hz looks fresh forever. There is no
   counter or timestamp in the message, so a frozen sender repeating one
   packet cannot be told apart from a live one.

3. **The caps are not this car's caps.** Longitudinal is the axis times
   4.0 m/s² (`joystickd.py:52-55`). Steering is the axis scaled to a
   lateral acceleration of 3.0 m/s² through the vehicle model
   (`joystickd.py:15`, `:58-65`). There is no speed cap, no steering-angle
   cap of its own, and no rate cap in `joystickd`. Two downstream limits do
   still apply and must stay: the car controller rate- and angle-limits the
   request (`apply_steer_angle_limits_vm` in
   `opendbc_repo/opendbc/car/tesla/carcontroller.py`, `_update_preap`, with
   `lat_active` also requiring hands-on level under 3 and a gear that may
   steer), and the panda checks every steering frame
   (`steer_angle_cmd_checks_vm`, controls allowed, and a steerable gear, in
   `opendbc_repo/opendbc/safety/modes/tesla_preap.h` around `:893-920`).
   Firm steering (hands-on level 3 or more) or the EPAS rejecting commands
   (error 6-9) disengages in the panda (`tesla_preap.h:633-637`) and in
   Python (`carstate.py:218`). Steering pauses in reverse and in an
   unknown gear (`tesla_preap.h:132-135`).

4. **The longitudinal axis would reach two different machines.** On this
   car `openpilotLongitudinalControl` is true with a comma pedal fitted
   *or* with stalk following opted in
   (`opendbc_repo/opendbc/car/tesla/preap/interface.py:63`, `:94`). With a
   pedal, `actuators.accel` becomes a pedal command through VirtualDAS,
   the driver's foot passes through, and negative is regenerative braking
   only — no friction brake, no stop, no hold
   (`opendbc_repo/opendbc/car/tesla/preap/carcontroller.py:50-57`,
   `:98-125`). With stalk following and no pedal, the same accel request
   becomes stalk steps that move the car's own cruise set speed
   (`interface.py:88-94`). A joystick axis moving the set speed is a
   different authority from a joystick axis pressing a pedal, it is bounded
   by the driver maximum and the panda's up-step block, it cannot go below
   about 18 mph, and the stalk files are claimed by the cruise work in
   progress (coordination doc, "Cruise, stalk and set speed"). The
   longitudinal axis therefore stays out of the first version entirely.

5. **The brake does not cancel steering on this car, by the owner's
   decision.** Normal driving keeps steering on through the brake unless
   the driver chose pause-below-speed or brake-off
   (`opendbc_repo/opendbc/car/tesla/preap/engagement.py:213-240`;
   `openpilot/selfdrive/selfdrived/selfdrived.py:301-329`). That default
   must not change. But a joystick mode whose brake only drops speed
   control while the stick keeps steering is not acceptable: joystick mode
   needs its own full release on the real brake pedal
   (`preapDriverBrake`, named at `selfdrived.py:313-314`), inside the
   joystick gate, without touching the normal default.

Two more facts that shape the design:

- **Door and seatbelt are not both available.** Door state is parsed and
  published as `preapDoorOpen`, while the generic `doorOpen` is forced
  false so doors never end normal engagement
  (`opendbc_repo/opendbc/car/tesla/preap/carstate.py:144-153`).
  `seatbeltUnlatched` is hardcoded false because its message collides with
  the comma pedal (`carstate.py:260-261`). So "release on door open" can
  use a real signal today; "driver in seat" and "seatbelt on" cannot be
  promised from code until a signal is proven on the car. Until then they
  are procedure plus the deadman, and the screen text must not claim the
  car checks them.
- **The setting keys are the wrong shape for arming.**
  `JoystickDebugMode` clears on manager start and on the offroad
  transition (`openpilot/common/params_keys.h:72`) — that part is right.
  `NAPClosedCourseJoystick` is declared persistent (`params_keys.h:215`)
  and is currently read by nothing; it is already excluded from settings
  backup (`openpilot/selfdrive/ui/lib/settings_backup.py:52`, `:59`) and
  from settings put back after a version change
  (`openpilot/common/kept_settings.py:41`, `LEFT_ALONE`). A persistent
  "armed" value is exactly what must not exist: permission to steer by
  stick must die with the session, the drive, and the process. If the key
  is kept at all, it may only mean "show the closed-course page", never
  "armed". Arming itself is runtime state in the gate process, cleared on
  start, on offroad, and on every release below.
- The existing on-screen sign is a permanent alert, "Joystick Mode" with
  gas and steer percentages (`openpilot/selfdrive/selfdrived/events.py:390-394`,
  `:521-523`, triggered by the debug controls state at
  `selfdrived.py:177-180`). It does not show armed, deadman, caps, or why
  it released, and it is not the giant state both screens need.

Input path today: a gamepad or keyboard sender publishes `testJoystick`
(`joystick_control.py`), locally on the device or over the network through
the WebRTC bridge (`openpilot/tools/joystick/README.md:28-44`; the Athena
stream path only bridges it for not-a-car, `athenad.py` `startStream`).
First version: local sender only. No network joystick.

## Proposed authority path

Who sends what, in order. Each step can only narrow permission; no step can
grant what an earlier step refused.

1. **Driver, parked.** Car in Park, foot on brake, closed course. The
   driver opens the closed-course page (off by default, Experimental in
   the title), accepts the warning — what it does, what can go wrong, that
   it cannot brake/stop/hold, how to stop it at once — and arms. Arming
   alone steers nothing.
2. **Sender.** Local gamepad only. Every packet carries both axes and the
   deadman button held. Releasing the deadman, unplugging, or the sender
   dying must zero the axes at the sender and stop or mark the packets;
   the gate treats all three the same. Proposed schema addition: a counter
   in the `Joystick` struct (next free field is `@2`; check
   `message_numbers.txt` at the base used) so a repeating frozen packet is
   stale even if it keeps arriving. Claude's call whether the counter or a
   sender timestamp is cleaner.
3. **Gate (the new code, replacing `joystickd`'s authority, not beside
   it).** Publishes `carControl` only while *all* of these hold, checked
   every frame:
   - armed this session, and the normal engage state is exactly enabled
     (not soft-disabling, not overriding — `state.py:8` lists those as
     active; the gate must be stricter than `joystickd.py:36`);
   - the driver engaged the normal way (stalk), so the panda's
     controls-allowed path is the same one normal driving uses. Arming is
     an extra permission, never a substitute engage;
   - deadman held in the newest packet, packet fresh (0.2 s as today, plus
     counter advancing if added);
   - gear is Drive (Park may arm, never steer; reverse and unknown already
     pause steering in the panda, the gate refuses earlier and says why);
   - speed at or under the cap (number for Evan/Claude to choose; a closed
     course number, proposed starting point 15 mph). Over the cap the gate
     releases and disarms. It does not brake — it cannot;
   - no release condition below is present.
   Steering request from the gate: axis to target angle with its own angle
   cap and rate cap (numbers for Evan/Claude; proposed starting points:
   lateral acceleration cap well under today's 3.0 m/s², and an absolute
   angle cap that shrinks with speed), then the existing car-controller
   limiter and panda checks unchanged. Longitudinal: `longActive` always
   false in the first version, `actuators.accel` zero, no cruise cancel or
   resume requests from the gate. Speed is the driver's foot or the car's
   cruise as the driver set it.
4. **Car controller and panda, unchanged.** `lat_active` still requires
   hands-on level under 3 and a steerable gear; the steering frame
   (0x488) still needs controls allowed in the panda. No panda change, no
   always-allow, no new transmitted message. If the gate and the panda
   ever disagree, the panda wins and the gate shows the release reason it
   can see (steering fault, disengage) without inventing one it cannot.

Release at once, and disarm (re-arm only parked again), on any of:
deadman released; packet stale or counter frozen; sender disconnect; brake
pedal pressed (`preapDriverBrake`); accelerator pressed (`gasPressed`);
stalk push-away or cancel; firm steering (`steeringDisengage`, hands-on
level 3+); door opened (`preapDoorOpen` rising); gear leaves Drive; speed
over cap; engage state leaves exactly-enabled for any reason (including
driver-monitoring soft disable and lockout, process-not-running, controls
mismatch); steering fault temporary or permanent; gate process restart;
offroad transition; setting switched off. Seatbelt and driver-in-seat join
this list only when a signal is proven on the car; until then the warning
and the deadman carry them, stated plainly.

State on both screens, through the calm palette, alerts above it: not
armed / armed waiting for engage / steering by stick with the percentage /
released and why, in words. The existing "Joystick Mode" alert stays as
the floor, not the whole display.

## What must be proven before a car moves

- Gate unit tests: every release condition above, one at a time and in
  pairs; stale and frozen-counter packets; arm refused unless parked;
  re-arm refused while rolling; over-cap release; deadman release zeroes
  the request the same frame.
- All-off equivalence: setting off, the gate process does not start,
  `controlsd` runs as today, and a simulated drive sends the car the same
  commands as the commit before. Setting on but never armed: same
  commands again. This is the owner's off-by-default rule, shown by test
  on real code.
- Process split test: exactly one of `controlsd` / gate publishes
  `carControl` in each mode, including across the offroad transition that
  clears `JoystickDebugMode`.
- Panda safety tests unchanged and passing; no panda file touched.
- Parked on the car first: arm, deadman, axis both ways with the wheel
  free to move, every release that can be tried parked. Then closed
  course, staged speed, driver foot ready, one release tried per run.
  Nothing here is device-tested yet; this page is the design to check.

## Decisions left open, on purpose

1. Speed cap number, angle cap, lateral-acceleration cap, rate cap.
2. Steering-only first version (recommended above) versus a pedal-car
   longitudinal axis later. Stalk-following cars: no longitudinal axis,
   ever, in this design.
3. Counter versus timestamp in the `Joystick` message.
4. Whether arming also requires the driver-monitoring camera to see the
   driver. It can only narrow permission, so it is allowed; whether it is
   reliable enough parked is unproven.
5. Seatbelt / driver-in-seat signal proof on the car. Until proven, the
   words on screen must not claim them.

## Not to do

- No half-armed setting that steers by itself; the setting shows a page,
  the parked checklist arms, the stalk engages, the deadman holds. All
  four, every time.
- No network joystick in the first version.
- No change to the normal brake-keeps-steering default, to driver
  monitoring defaults, to the brake warning, or to any panda limit.
- No longitudinal axis on a stalk-following car, and no claim anywhere
  that this can brake, stop, or hold the car.
- Nothing in the cruise/stalk/planner files while that claim is in
  progress; this design needs none of them.
