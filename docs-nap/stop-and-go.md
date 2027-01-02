# Braking to 0 and pulling away again

Asked for by the owner on 2027-01-02: brake and resume from 0 mph. Short answer: a pre-AP Model S can't do it as built. The
software here does the part that a comma pedal box makes possible. The braking part needs brake hardware.

## What the car can do

| On the car | Slowest it holds | Brakes to 0 | Holds at 0 | Pulls away |
| --- | --- | --- | --- | --- |
| As built: stock cruise, moved by stalk taps | about 18 mph | no, the driver | no, the driver | no, the accelerator |
| With a comma pedal box | about 5 mph, regen ends there | no, the driver | no, the driver | **yes** |
| Pedal box and a retrofitted iBooster | 0 | yes, says the retrofit's maker | not documented | yes |

- **Car limit, certain:** the April 2013 car has a vacuum brake booster (`docs/tesla-open/toolbox-2013-model-s-findings.md`), and no message is known
  that makes its stability unit brake (`docs/tesla-open/AGENT-COORDINATION.md`, ABS CAN sniff test). Cruise slows with the motor alone.
- **Car limit, likely:** stock cruise can't be set below about 18 mph. The port uses 18 mph / 29 km/h as the floor, and the
  [xnor wiki](https://wiki.xnor.shop/docs/tesla/openpilot_for_preap_tesla_models/) gives the same number.
- **The retrofit:** the [iBooster page](https://wiki.xnor.shop/docs/tesla/hardware/ibooster/) asks for an iBooster, its controller, a newer ABS/ESP unit, four
  wheel speed sensors and a pedal box, $800 to $1,000 in parts. That is work on the car's only service brake. Nothing in this
  repository sends it a command: that needs the controller in hand, its message layout proven on a bench, and panda limits written for it.

## Where the software stops near 0

| Gate | Where | What it does |
| --- | --- | --- |
| `PREAP_MIN_SET_MPH` 18, `PREAP_MIN_SET_KPH` 29 | `safety/modes/tesla_preap.h` | the panda's floor for 5 mph down steps |
| cruise must be ENABLED for a step | `tesla_preap_tx_hook`, `0x45` | below its floor the car's cruise is off, so no step goes out |
| `MIN_SET_SPEED`, `RESUME_STOP_SPEED` 18 mph, 29 km/h | `preap/stalk_acc.py` | following doesn't step below the floor or switch cruise on under it |
| `FOLLOW_MIN_CRUISE_SPEED` 19 mph | `preap/carstate.py` | slower than this "cruise is off" is normal |
| brake ends speed control | `preap/engagement.py`, `_drop_longitudinal` | with a pedal box too: every stop needed a new pull |
| a pull takes the present speed | `_capture_target_speed` | pulled at 0 mph the maximum is 0, so the car stays |
| pedal power only in Drive with controls allowed | `tesla_preap_tx_hook`, `0x551` | no speed floor here: the panda lets a pedal box pull away from 0 |
| planner | `longitudinal_planner.py`, `drive_helpers.should_stop` | no floor either |

These are not walls in front of something the car could do. Lowering the 18 mph numbers would only send taps that the car ignores.

## Stop and go (`NAPStopAndGo`)

Off by default, Settings > Developer on both commas, behind a warning, never in a backup. Counts only with a pedal box. `preap/stop_go.py`.

- Regen slows the car behind another one. "Get Ready To Brake" and "Brake Now" ask for the driver, who stops the car and holds it.
- The maximum from before the brake is kept. The car pulls away once the foot has been off the brake for 0.3 s **and** the car it waited behind drives
  off, or the accelerator was tapped, or the stalk was pulled twice (also up to 5 s before the foot comes off).
- Letting go of the brake alone never starts the car. Neither does a car ahead that was lost from view, or one that wasn't waited behind.
- Over at once with the stalk pushed away, firm steering, or leaving Drive. Forgotten after 10 minutes.
- New in the panda, whatever the setting: no pedal power goes out while the driver's brake is on. It is a block, nothing was loosened. It
  counts only once the panda runs this version.

What it can't do:

- **Hold the car.** Foot off the brake on a hill and it rolls. With the car's Creep setting on it creeps into the car ahead. Switch Creep off.
- **See lights, signs, people or cross traffic.** It follows the car ahead, over a light that has turned red too.
- **Stop by itself.** With nobody braking it hits the car ahead at 2 to 6 mph in simulation.

## Simulated, not tried on a comma or in a car

The real car interface, panda code, planner and speed controller around a made-up car. Its regen fades out from 9 to 2 mph, which is assumed.

| Case | Result |
| --- | --- |
| Behind a car that stops and goes, driver brakes when asked | stands, pulls away 0.3 s after the foot is off, back to the old speed |
| The same with the setting off, or without a pedal box | stays at 0 |
| First at a light, foot off the brake for 25 s | stays. A tap on the accelerator: goes |
| Car ahead lost from view, or another one squeezes in | stays |
| Stalk pushed away, or Reverse or Park, while waiting | stays |
| Driver brakes at 6 mph while pulling away | motor let go after 0.01 s, no power while the brake is on |
| Standing car ahead, camera distance off by 8% | no false start in 60 waits of 30 s, and none in 4 of 40 s with the whole chain |
| Nobody brakes, from 20, 30 and 45 mph | hits the car ahead in all 12 runs, at 1.8 to 6.3 mph. "Brake Now" comes 2 to 7 s before, "Get Ready To Brake" 4 to 10 s |
| Foot off the brake on a 5% hill | rolls, "Brake Now" after 2 to 3 s |

## Parked checks before any drive

Only with a pedal box fitted. Level ground, nobody and nothing within 30 feet ahead or behind, parking brake on where it says Park. One miss ends it.

1. **Creep off** in the car's own settings.
2. **Panda:** after the update the comma has started once with the car on and shows no panda error. The brake block is in the panda.
3. **Pedal box:** Park, car on. Run "Teach the comma pedal". Press the accelerator slowly to the floor and let go: it must return to 0 every time. Pull the box's
   data plug and press again: the accelerator still has to work.
4. **Pedal box after a restart:** the box setting is cleared whenever the comma starts (`NAPPedalEnabled`), so it has to be taught again. Check that before you rely on it.
5. **The setting:** it is off. Switch it on, choose "Keep it off": still off. Again, and accept: on.
6. **Park:** foot on the brake, pull the stalk twice. Steering comes on. Motor torque (Developer, Car signals) stays at 0.
7. **Drive, foot hard on the brake the whole time:** pull twice and wait 10 s. Motor torque has to stay at 0. Push the stalk away, back to Park, then take the foot off.
   Any torque, or any pull against the brake: stop here, switch the setting off and keep the log.
8. **Brake light and message:** press and release the brake five times with car signals on. Each press has to show at once. The whole design hangs on that signal.

Then it is ready for a first try on an empty lot, which is not part of this list.
