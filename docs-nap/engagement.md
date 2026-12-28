# Engagement Flow

Pre-AP has three longitudinal modes: Comma Pedal, stalk-emulated adaptive cruise (no pedal, opt-in), and stock dumb cruise. Pedal takes precedence over stalk ACC. Mode is selected by `nap_conf.use_pedal` (NAP settings panel, persisted via Params). Both modes share the same stalk FSM in `engagement.py`.

## State vocabulary

- `cruiseEnabled` — NAP is engaged at the FSM level (lateral on)
- `enableLongControl` — NAP is actively modulating longitudinal (pedal mode only)
- `enableJustCC` — NAP is lateral-only, stock CC is (or will be) driving speed
- `pedal_long_allowed = use_pedal AND pedal_transform_valid` — pedal hardware is usable
- `long_control_allowed = (not use_pedal) OR pedal_transform_valid` — NAP's FSM may transition into the "cruise" state (pedal mode requires a valid pedal transform)

## Pedal mode

`use_pedal=True`, pedal hardware present:

1. Driver double-pulls stalk → `cruiseEnabled=True`, `enableLongControl=True`
2. `carcontroller.py` sends `GAS_COMMAND` (0x551) based on `actuators.accel` from the long planner
3. Zero-torque learning tracks the resting pedal position that produces zero torque at the current speed. On engage, we seed `prev_pedal_di` to this value so there is no regen spike
4. Brake rising edge → drops `enableLongControl=False`, keeps `cruiseEnabled=True` (steering stays on, pedal drops). `enableJustCC` flips true so the carcontroller knows to spoof stock CC cancel
5. Gas press → `OVERRIDE_LONGITUDINAL`. Pedal command passes through with `enable=0` — driver's foot controls throttle directly, NAP tracks position for smooth resume
6. Stalk cancel (real, not spoof echo) → full disengage

Interface flags for this mode: `openpilotLongitudinalControl=True`, `pcmCruise=False`. Long planner runs; accel goes to pedal.

## No-pedal mode

`use_pedal=False`, no pedal hardware:

1. Driver double-pulls stalk → `cruiseEnabled=True`, `preap_cc_engage_needed=True`
2. `carstate` publishes `ret.cruiseState.enabled=True`
3. selfdrived sees this with `pcmCruise=True` → engages op lateral
4. `carcontroller` sends `RES_ACCEL` stalk spoof via `0x45` → stock Tesla CC engages and holds current speed
5. `CC.longActive=False` always (`openpilotLongitudinalControl=False`) — no planner accel is produced or consumed
6. Stalk cancel → `preap_cc_cancel_needed=True` → carcontroller spoofs `CANCEL` stalk → stock CC drops
7. Driver's own stalk +/- buttons adjust stock CC speed directly (stock CC is on the same CAN bus)

Interface flags for this mode: `openpilotLongitudinalControl=False`, `pcmCruise=True`. Mirrors the honda/hyundai/volkswagen pattern. Stock cruise holds its set speed and does not follow traffic — this is why a no-pedal tester saw no following.

## Stalk-emulated adaptive cruise (no pedal, opt-in)

`use_pedal=False` and `NAPFollowLeadEnabled=True` ("Follow the car in front" in the "Pre-autopilot software flash" steps / NAP settings, restart after changing):

1. Interface flags flip to `openpilotLongitudinalControl=True`, `pcmCruise=False`, and panda gets `PREAP_FLAG_STALK_ACC` (8). The planner runs on the vision lead (optional Bosch radar improves it) with the driver-set maximum as `vCruise`.
2. Double-pull engages steering and spoofs stock cruise engage as above. Single pull stays steering-only. The maximum becomes the present speed, or the earlier maximum after a stop or a slowdown (see 7). The car answers the driver's own pull by resuming its *old* set speed (video 2026-12-23: 31 mph while driving 47, and MAX went to 31 too), so when that is more than 3 mph off, `stock_cc_spoofer.py` cancels once more and sets cruise at the present speed. That second cancel waits 1.1 s after the first, because the panda accepts only one of our cancels per second as our own echo.
3. `stalk_acc.py` turns planner accel into one-unit stalk steps (`DECEL_SET`/`RES_ACCEL` on `0x45`): steps at most every 0.5 s (0.3 s under hard planner decel, and up only as far as the car's own speed), never above the driver-set maximum or the top speed setting, never below the stock-cruise minimum (18 mph / 29 kph). Set-speed readback is `DI_cruiseSet`; if steps go unanswered 4 times, stepping pauses 5 s instead of running away, and the screen says "The Car Won't Change Its Speed From 31" until the set speed moves or the driver takes over (`preapNotAnswering`; not for the last unit up to the maximum).

   How far the set speed aims ahead matters. Stock cruise already gives about 0.3 m/s² per mph of difference (read from the cluster in a highway video, 2026-12-23), so a change of speed keeps the set speed only that far from the car's own speed. Slowing by 0.35 m/s² or more, or by 0.3 for longer, aims 3.5 s ahead while the car does not yet slow as much as asked, so it slows early. Aiming 3 to 4 s ahead both ways made the car surge 57-65 mph every 14 s behind a steady truck, because the camera sees the lead's speed about a second late.
   Ordinary changes are smooth (2026-12-23). The pull of one 1 mph tap is gone after about 1.5 s, so taps 2 to 5 s apart are separate pushes. Now the set speed is either held, or changed with the next tap going out while the last one still pulls, timed by the car's measured speed and acceleration. The start and the end of a change are shaped (`jerk_up`, `jerk_down`), as input shaping does on a 3D printer. A small request has to last before a change starts: 0.4 m/s² for about 2 s, 0.2 for about 7 s, so a shaky camera distance moves nothing. What the taps already sent will still do is subtracted first, or each change would run too far. Slowing by about 0.17 m/s² or more is not shaped and not kept waiting. A tap of less than 1 mph does not exist: the stalk has codes for 1 and 5, and the cluster holds whole numbers.
   A car can keep a speed a few mph under its set speed (2026-12-25): cruise goes by the car's own speedometer and openpilot by the wheels (`ESP_B`), and on a climb cruise may let some speed go. The set speed is aimed from the wheel speed, so that gap was read as a pull still to come. In simulation, with 55 asked for: a car that keeps 2 mph under its set speed stayed at 53 or 54 coming down from 60, and stuck at 44 coming up from 45; with 3 or 4 mph the set speed was tapped down until the car did 15. Now the gap is measured once the set speed has been the same for 2.5 s and the car holds its speed (`KEEPS_*`), up to 4 mph, and added when speeding up. It is not used for slowing down, less than 0.6 mph is ignored, and the driver's maximum still holds for the set speed. No step down goes out while the car is to speed up and does so by less than is aimed for. Whether this car has such a gap, and how big, has to come from a drive log: compare `DI_cruiseSet`, `DI_digitalSpeed` and `vEgo` at a steady speed.
   Just under a speed limit (2026-12-25): a video shows 58 mph at a limit of 60, 0.8 m/s² up for about a second and then as quickly back, with no car ahead on the screen. In simulation that is a cruise that answers one tap with 0.5 m/s² or more: the planner aims 1.5 s ahead of the car's own acceleration (`LIMIT_AHEAD_S`), so one tap up looked like passing the limit, a tap down followed, and that every 5 s. Measuring the gap above made it more frequent, because before the car just stayed 1 or 2 mph under the limit. Now looking ahead can end a change of speed but never turn it around. A stiff cruise with no gap passes the limit once by up to 2 mph on the way up. Not confirmed by a drive log yet.

   The numbers that describe the car are in one place, `preap/cruise_tune.py`, and the `NAPCruiseTune` setting can replace them with measured ones, or with the driver's own from the comma 3X's driving screen (`docs-nap/live-tuning.md`; read twice a second and eased in). Down steps of 5 mph (stalk code 8) are allowed by the panda, 0.5 s before and after any other step, but following does not use them unless `five_down` is 1: in simulation they slow the car at the same pace with twice the jerk at the start. 5 mph up steps stay blocked.

   Following gap (`NAPFollowGap`, 0.7 to 4.0 s, default 3.0 s, pre-AP only. The steps are 1 to 7 for 2.0 to 4.0 s and 0 to -4 for 1.8, 1.5, 1.2, 1.0 and 0.7 s, so that a saved step keeps its meaning; the older `NAPFollowDistance` is not read any more, and cars with Autopilot hardware keep openpilot's own distances). **The chosen gap is held** (`gap_lock.py`, 2026-12-27, asked for by the driver): from the gap error comes a speed, the speed of the car ahead plus at most 5.5 mph or minus at most 3.5, and `stalk_acc.py` keeps the set speed on it with single steps (`_lock_set`, `LOCK_MARGIN`). It travels as `preapFollowSpeed`, 0 where the gap doesn't decide: closing fast, the car ahead brakes, much too near, just seen, a limit, curve or stop that asks for less. The planner's own request to slow down always counts beside it. That request still comes from a gap that may float up to a second under the setting, never under 2 s or the chosen gap, and half a second over it (`float_gap.py`), or every shake of the camera would slow the car. The float ends when the gap closes at more than about 1 to 2 m/s, when the lead brakes, for a lead that just appeared, below 18 mph, and never applies to stops the model plans. In simulation with a camera distance that wanders by 3 to 8 %, 67 mph following went from 3.0-8.3 mph of swing and 16-81 taps per 100 s to 2.2-4.4 mph and 10-32 taps.
   A gap that got too long (2026-12-27, after the driver's report that 2 s often turns into 4 on the freeway). In simulation, 2.0 s chosen: behind a steady car it stood at 2.9 s for good, because the float allowed a second more and a small request moves nothing; when the car ahead sped up from 45 to 65 mph the gap grew to 4.8 to 5.7 s, because above 55 mph a speed-up was limited to 0.38 m/s², a guard against surging when the camera loses the lead for a moment. Now the float over the setting is half a second and shrinks after 5 s, half of the planner's 6 m is taken out above 45 mph (not for a chosen gap under 2 s, so that it doesn't dip as far), and behind a car that is *seen* to be faster (`PULLS_AWAY` in `stalk_acc.py`) the car speeds up as well as its cruise can and starts sooner. The same drives: about 2.0 to 2.4 s, and 4.0 to 4.2 s at most. With the real interface and its whole-mph steps a steady car sees more wander: 2.0 s went from 1.8 to 2.8, 1.0 s from 0.85 to 1.9, 0.7 s from 0.56 to 1.55. The rest of that is the car: cruise that gives 0.65 m/s² can't keep up with a car that gives 0.9. No drive log has shown the real cause yet.
   With the lock, same simulation, 2.0 s chosen, before and after: behind a steady car 2.2 to 2.9 s became 1.95 to 2.25 (camera distance wandering by 5 %, its speeds by 0.6 mph), and 1.9 to 2.1 with a perfect camera and the real car interface. The car ahead speeds up from 55 to 72 mph: 3.6 s at most became 3.1. From 45 to 65: 4.4 became 3.3. Speed swing with a bad camera (8 %, 0.9 mph): 8.5 to 11 mph became about 5. It takes more steps: about 17 a minute behind a steady car, 3 before. Slowing down for traffic is as early as before (smallest gap 1.20 s in both when a car goes from 65 to 40 mph at 1 m/s²). What it can't do: be better than the camera's distance, keep up with a car that speeds up harder than cruise, or brake.
   Under 2 s (`NAPShortGapAccepted`, asked for by the owner on 2026-12-27) a step counts only after its warning was accepted, once, on either screen. Saved, restored or written without it, it is 2.0 s. The stalk push and calm traffic can only get there after that, TRAFFIC goes to 2.0 s or stays at the shorter gap that is chosen. Seconds until the driver's brake has to be on when the car ahead brakes with 7 m/s² at 65 mph, simulated with a camera that sees speeds a second late: 1.6 at 1.8 s, 1.3 at 1.5, 1.0 at 1.2, 0.8 at 1.0, 0.5 at 0.7 (2.0 s: 1.8). BRAKE NOW comes 0.6 to 1.0 s after that car starts to brake. When traffic slows from 65 to 40 mph at 1 m/s², 1.0 and 0.7 s, and 1.2 s with a car whose cruise reacts slower, end in a collision without the driver's brake. The usual alarm waits until even the driver's brake is only just enough, which left about a second there. So with a chosen gap under 2 s, less than 1 s behind and regen not enough, it sounds at once (`short_gap` in `regen_stop.py`). The other gaps keep their alarm.
4. With `NAPStalkPush` at 0, driver stalk up/down moves the maximum by as much as the car's own set speed moved in the 3 s after it, never by more than was pressed, and pauses stepping 3 s. Only while the lever is held down for 0.45 s or longer, and 0.7 s after, does it follow further down, because the car repeats a held lever. Before, anything that moved the set speed in those 3 s took MAX along: in simulation one tap down and MAX went from 55 to 30. The panda counts the same way. A tap on another lever position than our own last step always counts as the driver's; our own step echoes are suppressed so they never move the maximum. The set speed counts for that only while cruise stays on: one from after cruise went off is not what the press did. MAX on the screen is that maximum. While following has tapped the car's cruise to another speed, the screen shows that too ("car set 68"). Gas, brake, cancel, or cruise leaving ENABLED stops stepping immediately.
   **A full push of the stalk** (`NAPStalkPush`, 2026-12-25, counts from the next start, never in a settings backup). The lever is wired to the car: a full push makes the car's own set speed jump to the next multiple of 5, and the comma cannot stop that. With 1, "Only 1" (default), it counts as one unit up or down, and `push_follow.py` steps the set speed to where one click would have put it, once the lever is idle. In simulation that takes up to about 1.5 s after a push up and 1.9 s after one down, and the car dips by up to about 2.5 mph after a push down. A push down that makes the car drop its cruise (below about 23 mph) has cruise set again at the present speed if that is above 18. With 0, "Car's own 5", nothing of this runs and a full push counts 5 as described above.

   With 1, a held small click counts on: one at once, the second after 0.5 s, then one each 0.3 s, at most 20 (`stalk_push.py`). MAX shows it while the lever is held. Whether the car repeats a held click by itself is not known, and a step of ours in the middle of a hold could look like another push to it, so the missing steps go out after the release. If no stalk frame comes for 0.25 s, that hold counts no more.

   **Experimental jobs for the full push.** "Full stalk push" is a list; all but 0 and 1 ask for their warning, which writes `NAPStalkPushAccepted`. A choice that was saved, copied or restored without it counts as 1. A choice is gone from the settings, and counts as 1, without its line in `STALK_PUSH_CHOICES` (`nap_params.py`). Each push says for about 2 s what it did, below every other alert. What holds for all of them: the car's own jump comes first and is taken back once the lever is idle; no step goes out while the lever is held, because the car might take our frame for a new push; a missing lever frame (0.25 s) ends what is held; brake, a push away and a double pull work as always; no step up while following wants to slow. If a push up is held for more than a second and following wants to slow by 0.5 m/s² or more, cruise is cancelled.

   Held down (2, 3 and 8): stock cruise is cancelled, which gives the regen of lifting off, and is set again at the speed the car has after the release. The maximum is then that speed. The brake alarm goes on watching. "Little Regen, Use The Brake" comes after 1 s with less than 0.35 m/s². Released below 18 mph, cruise stays off and the screen says so. If this car takes the still held lever for a new push and switches cruise on again, that is remembered until the next start and cruise is stepped down instead, which slows less.

   <!-- 2: slow and go -->
   - 2 Short or held: a push shorter than 0.7 s is one unit. Longer down: as above. Longer up: back to the maximum from before.
   <!-- 3: by speed -->
   - 3 By speed: the same without the wait from 35 mph (56 km/h) on, one unit below.
   <!-- 4: match traffic -->
   - 4 Match traffic: down makes the present speed the maximum, up brings the earlier one back.
   <!-- 5: calm traffic -->
   - 5 Calm traffic: down switches on 35 mph (56 km/h) at most, one step more following distance and gentle speeding up; up switches it off and everything is as it was. It outlasts a stop and ends in Park. TRAFFIC of the quick controls is its opposite: switching one on switches the other off.
   <!-- 6: gap -->
   - 6 Following gap: up is one step closer, down one farther, in `NAPFollowGap`, below 2.0 s only once the warning about short gaps was accepted on a screen. The dial's position (`DTR_Dist_Rq`) counts only after the car has sent it: until 2026-12-27 the empty value at every start wrote 2.0 s over the driver's gap.
   <!-- 7: ramp -->
   - 7 Hold to ramp: the maximum moves by one unit at once, after 0.5 s, then every 0.4 s, and from the fifth on every 0.2 s, 40 at most. The car follows after the release.
   <!-- 8: pass -->
   - 8 Pass and return: a push up that is held leaves the car its own jump, so it speeds up by at most that and may pass the maximum by up to 5. The release takes it back. Held down as above. The maximum does not come back by a push up; small clicks or a double pull raise it.
5. Red lights and stop signs: the planner adds the driving model's own request while the model plans to stop (`model_stop.py`: planned speed within 10 s below 40% of the current speed, at most 10 m/s, for about 0.5 s). It can only slow the car. For its first second it is limited to -1.4 m/s², so a short false stop taps the set speed down but does not cancel cruise. The model's curve slowdown and accel boost are not used here. The model can miss a light and can see one that is not there.

   For a planned stop cruise goes off as well: after 2 s of it, when more than 0.9 m/s² is wanted, or below 25 mph. Steering stays on and the driver finishes the stop. Unlike other braking, that brake does not end following. Once the car is above 18 mph (29 km/h) again, the accelerator is released and the model plans no other stop, cruise is set at the present speed after about 0.3 s and goes back up to the driver's maximum, behind a car ahead with the usual gap. The screen says "Cruise Comes Back After The Stop", then "Let Go Of The Pedal For Cruise" while the accelerator is still pressed, and "Cruise Is Back On" with a chime. It does not come back after a push or a pull of the stalk, firm steering, leaving Drive, the brake above 18 mph with no stop planned, three tries the car did not take, or 10 minutes. The model cannot tell a light from a stop sign or stopped traffic, so this is the same for all of them. Braking up to 15 s before the model plans the stop counts too. So does a stop the model never planned: the driver braked and within 30 s the car was slower than 18 mph (`STOP_SLOWED_FRAMES`). Braking to a speed above that still needs a double pull.
6. Hard slowdown: stepping is slow and ends at the cruise minimum. When the planner asks for -1.5 m/s² or more for 0.3 s and the car is more than 0.3 m/s² short of it, or slowing below -0.5 m/s² is still wanted with cruise at its minimum (or not answering steps) for 0.5 s, `stalk_acc.py` cancels stock cruise once. It does the same when cruise holds regen back: -0.8 m/s² or more is wanted and not easing, the set speed is already 4 mph or more below the car's speed, and for 1.5 s the car slows by less than is wanted and less than lifting off would give (about 50 kW, not measured). An ordinary cut-in at the same speed does not reach that. The cancel gives the same regen as lifting off the accelerator: limited, fading below about 20 mph, weak with a cold or full battery or with the car's regen setting on Low. It is not emergency braking. Cruise also goes off as soon as regen can still make a stop in time and cruise's own slowing can not (next point). A stop that only the model plans, with no car seen ahead, has to last 1.5 s for that (`STOP_SURE_FRAMES`), and then stays sure for 5 s: the plan makes mistakes, and in simulation two of 1.2 s each took the car from 54 to 24 mph. Meanwhile cruise is tapped down, and the warnings below do not wait. BRAKE NOW starts with a beep and gets loudest 0.5 s later. Cruise being cancelled does not interrupt it.
   When BRAKE NOW sounds: less slowing than the planner wants (for 0.5 s, or any wanted slowing below 20 mph once cruise is off) is not enough by itself. `preap/regen_stop.py` looks 14 s ahead with the distance and speed of the cars ahead and the stop the model plans (`stop_targets.py`), and with regen as it was just measured, on a curve that fades towards zero at low speed. If that leaves a gap in time, no alarm. If it does not, or the driver's brake would only just be enough (1.5 s to react, then 3.5 m/s²), or a moving car is less than 1 s ahead, or nothing is known about the distance, it sounds. Before that, with time in hand, and for the last few mph of every stop, there is one soft cue: "Get Ready To Brake". If the car ends cruise by itself below its minimum, the same watch goes on. The regen curve (50 kW, 1.5 m/s² at most, fading below 20 mph) is assumed, not measured: the measured slowing scales it, but it can not know the fade in advance.
   What it looks and sounds like: both warnings ("Get Ready To Brake" and "Brake Now") are a red see-through banner, at the bottom, clear of the cars ahead (`BANNER_EVENTS` in the two `alert_renderer.py` files). On the comma 4 it is a strip with one line. The setting "When regen isn't enough" (`NAPRegenAlarm`) picks the sound only: 0 a low beep at "Get Ready To Brake" and the loudest sound as soon as it says "Brake Now" (default, and what an unset or damaged setting means), 1 low at both, the loudest 0.5 s into "Brake Now", 2 low sounds only, 3 no sound. A softer choice counts only while `NAPRegenAlarmAccepted` holds the same number, which the settings pages write after the driver accepts that choice's safety warning. Saved, restored or written without it, the alarm is the loudest. A settings backup must never hold `NAPRegenAlarmAccepted`. `selfdrived/regen_alarm.py` swaps the sound after the alert has been chosen, so when the warnings start, what they show and what cruise and regen do can't depend on it. With 2 and 3 an alert that the banner hides, such as driver monitoring, is still heard. With 3 a driver who is not looking at the screen gets no warning at all.
7. After that cancel steering stays on, the screen says "Cruise Is Off, Regen Only", and cruise is switched back on at the present speed once the planner has wanted no more slowing than 0.15 m/s² for 0.6 s (`RESUME_*`), above 20 mph and within 60 s. Slowing "for a stop" that flickers out of the plan is waited for only just after the accelerator (see 8); otherwise what is ahead now decides, because the car is losing speed all that time. It then climbs to the maximum. The accelerator only pauses that (see 8). The brake or the stalk ends it, and then it takes a double pull. After such a cancel, after the driver's brake, or after firm steering ended control (a lane change by hand), a double pull keeps the earlier maximum if that is higher than the present speed: 55 set, a stop, and a double pull at 20 is 55 again. It is kept for 90 s of driving fast enough for cruise (18 mph), so a red light of any length doesn't count. The panda keeps the same time (`preap_keep_max_waits`). Pushing the stalk away or leaving Drive forgets it.
8. Letting go of the accelerator hands over to cruise at the speed the car has, without regen in between, and then it climbs to the maximum (`preap/handover.py`). Without a pedal box regen can't be held off once the foot is up, so cruise is set while the foot is still down: once the speed has been steady for 0.6 s, or as the pedal starts coming up. The owner's manual sets cruise with the pedal down, but this has not been seen on the car with our frames yet. If the car refuses twice, the set goes out when the foot is up, a dip of about 0.5 to 0.7 mph in simulation. A set speed left more than 1.5 mph behind is cancelled under the foot. The panda's rules are unchanged: a set is allowed with the pedal down, a step is not. While a stop is planned (0.4 s of it counts, and 3 s without it ends it) or a car ahead needs more slowing than cruise gives, cruise stays off, lifting off gives full regen, and the screen says "Slowing For The Stop" or "Slowing For The Car Ahead". The brake still ends it. The log lines start with "cruise handover".
   The car's own cruise can fail: `DI_cruiseState` 5 (FAULT) or 6, "Cruise control disabled" on the cluster. Nothing is pressed for it then, nothing brings cruise back by itself after it, and the screen says "The Car's Own Cruise Has a Fault" while following is on. Steering and the brake alarm go on, at any speed. Whether our frames can cause such a fault is not known. No set is sent below 17.5 mph (28.5 km/h) either, where the car refuses it. `carState.preapCarCruise` has the state, also in the small logs.
   Messages of the car that stop for a moment, as with a loose connector: up to about 0.1 s nothing happens. Longer than that openpilot goes off at once with "CAN Bus Disconnected" or "Unknown Vehicle Variant", steering included, and the car's own cruise holds the set speed it had, which may be far below MAX or too fast for the car ahead. The stalk state used to stay engaged: MAX stayed on the screen, nobody followed, and a pull did nothing. Now "Not Steering, Not Following" comes after 1 s, the state ends after 1.5 s (`OPENPILOT_OFF_FRAMES`), and a double pull starts afresh at the present speed. With only `DI_state` or the stalk missing for 0.5 s no steps and no set are sent.
9. Top speed setting (`NAPFollowMaxSpeed`, mph, 25 to 75, default 75): following never steps the set speed above the lower of this and the driver-set maximum. If cruise is already set higher, it is stepped down to it at up to 2 mph a second. On a car that shows km/h the cap is rounded down to whole km/h (75 mph = 120 km/h). The panda does not know this setting; it bounds steps by the driver-set maximum only.
10. This emulates the pedal with cruise taps. It cannot use the friction brakes, cannot follow below the cruise minimum, and cannot stop or hold the car. The driver brakes when traffic slows a lot or stops, and finishes every stop at a light. AP1 stock TACC can friction-brake via its iBooster; pre-AP cannot match that.
10. If the car never switches its cruise on after a double pull above 19 mph, the screen says "Car Refused Cruise, Check Service Mode and dash warnings". Service Mode Plus does this. The car sends no known Service Mode signal on this bus, so the comma can only suggest it. With "Say what a stalk pull did" on (`NAPPullAnswer`, off by default, `pull_answer.py`) the screen also says why a double pull gave steering alone: the second pull came 0.4 to 1.5 s after the first, not in Drive, or below 19 mph. A pull after "openpilot Unavailable" then counts again without pushing the stalk away first.
11. If the stability system reports 0 speed for 2 s while the drive unit and the dash both show more than 8 mph, the screen says "No Speed From The Car, Steer yourself". Steering limits depend on that speed.
12. At start the comma needs 8 messages from the car to recognize it. It waits up to 2 minutes for late ones, and falls back to dashcam mode only after that.

Set-speed readback layout (fixed 2026-12-18 after a tester saw half speed on screen: set 28 mph, comma showed 14): `DI_cruiseSet` is byte 6 (bit 48, 8-bit, scale 1) and `DI_digitalSpeed` is byte 4 (bit 32, 8-bit, scale 1), matching tesla-unity. The old pre-19.16 layout in tesla_preap.dbc read road speed through a 0.5-scale field, halving the display and making stalk-ACC readback track road speed instead of set speed. On a new car/firmware, still confirm the comma set speed matches the cluster and moves one unit per stalk tap before road-testing following; the unanswered-step pause bounds stepping if readback is wrong.

## Gears and doors

Steering can be engaged and stays engaged in P, R, N and D. Leaving Drive ends speed control only (`handle_gear`), and it takes a new double pull in Drive to start it again. In reverse, or while the gear is unknown, steering is paused (`gears.py`): no steering command goes out, the panda blocks one too, and the plan follows the wheel so that steering resumes from where the wheel is. A double pull outside Drive gives steering only. A stock-cruise fault ends cruise only. Doors, hood and trunk only warn.

What still ends steering: pushing the stalk away, firm steering (level 3), driver monitoring's lockout, a steering fault, lost communication and the other openpilot faults.

Exact on/off: double-pull = steering + following; single pull = steering only; stalk up/down = top speed; stalk cancel or firm steering = off. The brake drops speed control and leaves steering on. That is the default of "Steering stays on" (`NAPSteeringStaysOn`); switched off, the brake ends steering too.

Capability limits (not bugs): pre-AP has no emergency braking (no DAS/AEB) — the driver brakes. The turn signal can start a lane change (next section) but not a turn, unless the experimental turn setting is on (the section after it); steer turns yourself. Lateral control needs lane lines on both sides; with one line and a curb/median on the other side it can drift toward the curb — take over there.

## Lane changes on the turn signal

**Signal, then a push on the wheel toward the lane** starts a lane change, like on every openpilot car, but at any speed: pre-AP has no 20 mph minimum. It works whether or not the setting below is on.

**On the signal alone** is an extra, off by default. The switch is in the Steering settings on both screens (`NAPSignalLaneChange`) and goes on only after the driver accepts "You will crash if you do not ensure a clear lane." A pull of the turn signal then starts the change by itself after a wait of 0.0 to 5.0 s in tenths (`NAPSignalLaneChangeDelay`, 1.5 s by default). A push on the wheel during the wait starts it at once. The driving model process reads both settings once a second, so they work without a restart (`desire_helper.py`, pre-AP only).

**Nothing checks the blind spot.** Pre-AP carstate has no blind spot signal, so the driver has to look before every change. With the setting on, a signal for an exit or a turn starts a lane change too.

- One pull starts one change by itself. A signal that was already on when steering started, that came on during a change, or that is still on after one, only waits for a push.
- **During the wait**, signal off cancels it, and so does anything that ends steering. A push against the signal cancels the start by itself; a push toward the lane still works. At 0.0 s there is no time to cancel.
- **After it starts:** only ending steering stops it: push the cruise stalk away, or turn the wheel firmly (level 3). The driver then has the wheel. Signal off does not stop it, because the driving model gets the request once and finishes by itself.
- The brake does not stop it, before or after: steering stays on with the brake on this car.
- Pulling the other way during the wait starts the wait again for that side.
- The screen says "Moving Left Soon, Check Your Blind Spot" while a change is about to start by itself, and "Steer Left to Start Lane Change Once Safe" while it waits for a push (`modelV2.meta.laneChangeStartsByItself`).

**Below 20 mph** a signal and a hand on the wheel can just as well mean a turn at a junction. openpilot's own minimum is there for that reason. Instead of a minimum:

- While the car stands (under 1 m/s) nothing starts. A signal that was on in a stop never starts a change by itself afterwards; a push once the car rolls does.
- A push counts when the driver lets go of it within 1.5 s. A longer one is the driver steering.
- Turning (tighter than 15 m, or 45 degrees within 5 s) ends a lane change and uses the signal up until it is pulled again.
- Slowing harder than 0.7 m/s² for 0.25 s, for a turn or a stop, keeps the change from starting by itself. A push still works.
- Steering a turn against openpilot still takes a firm hand, which switches steering off (level 3), as before.

Not tested: what the driving model does with a lane change request at these speeds. comma's openpilot never asks it for one below 20 mph.

Not known from the car yet: whether `BC_indicatorLStatus` / `RStatus` stay at 1 between flashes. The code works either way (dark for up to 0.6 s still counts as on, but a change never starts while the status is dark). A light tap gives three flashes, about 2 s: with a longer wait it starts nothing by itself.

## Turns steered by the car (experimental)

Off by default. "Steer turns (experimental)" in the Steering settings on both screens (`NAPTurnSteering`) goes on only after the driver accepts "Experimental: it can run wide or go straight. It never checks for cars, people or lights." With it off nothing changes: the lane change code gave identical results with and without it over 400,000 random steps.

With it on, below 20 mph the turn signal means a turn and above it a lane change (`turn_helper.py`, run by the driving model process next to `desire_helper.py`):

1. Signal, then push the wheel gently toward the turn and let go within 1.5 s, while the car rolls. The signal alone never starts a turn, and nothing starts while the car stands.
2. The driving model is asked for a turn (`turnLeft`/`turnRight`) once and steers it. The driver controls the speed: stock cruise does not work below 18 mph.
3. It ends when the model is done, after 60 degrees with the wheel about straight, after 6 s without 15 degrees of turn, after 130 degrees, 15 s, above 25 mph or in a stop. Signal off calls it off before 15 degrees; later it does not, because the lever springs back in a turn. What the model was asked for is then wiped from its memory, or it would keep steering the old turn.

**The driver always wins.** Any push on the wheel (1 Nm, so a firm rest of the hand is enough) or the brake pedal during a turn stops the car's steering in the same 10 ms cycle (`TurnTakeover` in controlsd). Steering then stays paused, like in reverse, until wheel and brake have been let go for 1 s with the wheel about straight. A firm hold on the wheel or the stalk ends engagement as always.

**One signal never starts both.** A signal that started a lane change starts no turn when the car slows down, and the other way round. A new pull is needed.

**What it can do** (the real driving model steering a simulated car through public road video, 2026-12-24, never on a car): a left turn of about 14 m radius at 10 to 20 mph stayed within 2.5 m of the driver's path, and the model did much the same without being asked. In a tighter right turn at 6 to 14 mph it ran wide: 11 degrees when the driver had turned 34. At junctions where the driver of the video went straight, it mostly did too. The steering limits are the normal ones: the tightest turn is about 7 m at 10 mph, 12.5 m at 15 and 22 m at 20.

## Stalk spoofing and echo filters

NAP both reads the real stalk and sends spoofed stalk messages. This creates an echo risk: our own spoofed message could be read back as a real driver press. Two windows suppress this:

- `CANCEL_ECHO_WINDOW_MS = 600` — ignore `CANCEL` events within 600 ms of our last non-cancel stalk activity (so auto-cancel echoes from engage spoofs don't look like the driver pressing cancel)
- `SPOOF_ECHO_WINDOW_MS = 300` — ignore `CANCEL` events within 300 ms of our last explicit spoof send

Both tuned on real drive logs. If you see stale "driver canceled" events in logs, these are the knobs.

## Double-pull vs single-pull

Single stalk pull only engages lateral if `enableDoublePull` is off. In the default double-pull mode:

- First pull → pending engage state, lateral-only, window open
- Second pull within `double_pull_window_ms` → full engage (pedal or stock CC depending on mode)
- Window expires → stays lateral-only

This is a driver-training feature: prevents accidental full engage from a bump of the stalk.

## Automatic wipers and dipped beams

Two settings under "Wipers and lights", both off by default. The panda learns about them when the car is turned on. Neither needs openpilot engaged, only Drive. Nobody has confirmed on a car yet that it acts on either message.

- `selfdrive/glass/glassd.py` watches the road camera and publishes `glassState`. It runs only while a setting is on, and its failure can't end steering
- `rain.py` counts drops as they land on the glass. Four start wiping, two are enough while it rains. A wipe by the driver counts as rain for two minutes
- `lights.py` finds white and red lamps near the horizon. `beams.py` asks for low beams for those, for a car the driving model sees, below 20 mph, in rain, in a lit place, and whenever it is not sure. High beams come back after 3 s without a reason, later when that keeps failing
- `controlsd` passes both on in `CarControl`, and `opendbc/car/tesla/preap/body.py` sends them:
  - A wipe is the driver's own stalk frame with the button on the end of the lever pressed (`WprWashSw_Psd` = 1). It waits for cruise frames, for a second after the driver used the cruise lever, and is dropped if it can't go out within a second. A cruise frame right after one uses the counter after it
  - Low beams are asked for in `DAS_bodyControls`, twice a second, as Autopilot cars do. The beam lever latches, so it is not spoofed: the lamps would flicker. High beams can only be on because the driver's lever is at high
- If `BODY_R1` still reports high beams 2 s after low ones were asked for, the driver gets "High Beams Still On"

## Steering disengage

`handle_steering_disengage()` runs on every frame. Rising edge of `steeringDisengage` (hands-on level ≥ 3 or EPAS rejecting) fully tears down FSM state: `cruiseEnabled=False`, `enableLongControl=False`, `pedal_speed_kph=0`, pull timers cleared.

This is the primary user override path. The panda also enforces it independently via EPAS error codes 6–9 and hands-on level ≥ 3.

## Where to look

- `opendbc_repo/opendbc/car/tesla/preap/engagement.py` — stalk FSM
- `opendbc_repo/opendbc/car/tesla/preap/carstate.py:120+` — button event pump + cruise state publish
- `opendbc_repo/opendbc/car/tesla/preap/carcontroller.py:40+` — pedal TX + stalk spoof scheduling
- `opendbc_repo/opendbc/car/tesla/preap/tests/test_preap_engagement.py` — FSM tests (brake drop, steering disengage, double-pull)


## Autospeed on openpilot 1.0 (preap-1.0 branch)

Upstream 1.0 removed Experimental mode: the longitudinal planner always
takes `min(mpc, cruise, e2e)`, where the e2e/model candidate includes
curve slowdown and a model `shouldStop` (red lights). On pre-AP that
candidate is only actuated when "openpilot Speed Control (gas + brake)"
(`AlphaLongitudinalEnabled`, off by default) is enabled — the
pedal/iBooster path with real brake authority. In stalk-following and
stock-cruise modes that candidate is excluded in the planner
(`driving_prefs.e2e_autospeed_allowed`). Stalk following only takes the
model's request while the model plans to stop, and only to slow down (see
point 5 above). The driver still brakes to finish the stop.
