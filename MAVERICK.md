# Ford Maverick 2025-26 (hybrid) on openpilot 1.0: branch `maverick-2025`

**Nobody has driven this branch.** It was written and tested on a computer, without the truck. One owner steers a 2025 hybrid with another fork, BluePilot, and the same kind of harness. That is where the hope comes from, not from this code.

## What works and what can't

- **Steering:** openpilot steers while Ford's adaptive cruise is on. The steering unit of these trucks takes openpilot's messages without Ford's signature ([tests by owners](https://github.com/BluePilotDev/bluepilot/issues/564)).
- **Gas and brake:** Ford's cruise does them. The engine and brake computers reject unsigned commands, so there is no Speed Control, no stopping for lights, no own following gap.
- **You need adaptive cruise.** Without it there is nothing to switch on. XL and XLT trucks without the front radar need the radar and its coding first.
- **The comma can't switch Ford's cruise off, resume it or change its speed.** The wheel's buttons go through the gateway one way only. When openpilot stops steering by itself, **the truck keeps driving at its set speed until you brake or press cancel.** That includes the moment when driver monitoring stops you. An alert says it once: cruise is still on.
- **Ford may end it.** An update of the truck's software could make the steering unit ask for the signature too.

## What was not changed

Panda checks every steering message with the same limits as on other Fords: the largest curve and sideways acceleration, how fast the curve may change, and how far it may be from the one the truck drives. Driver monitoring is openpilot's own, with no switch to turn it off. Panda only accepts the two steering messages in the new 16 byte form, with the signature field at zero. Cruise commands are refused.

## Before the first drive

1. Read [wiring.md](docs-maverick/wiring.md). Plug the comma power into the OBD port first: without it the comma takes its power from a radar's feed, and owners report blown fuses and radar warnings.
2. Drive the truck without the comma: adaptive cruise and lane keeping have to work, with no warning on the dash.
3. Switch Ford's **lane centering** off, and keep adaptive cruise on.
4. Install `teslaopen/maverick-2025` and choose no other branch. It builds on the comma, so the first start takes long. Keep the power on.
5. Parked, truck on: the comma has to say "Ford Maverick 2025-26". If it doesn't recognize the truck, check the comma power, switch the truck off and on, and only then use Settings, Car and updates, **This is a 2025-26 Maverick**.
6. Look at the speed on the comma and on the dash while you drive by hand. Look at the turn signals and the brake too.
7. First try: empty, straight, dry road, daylight, 35 to 45 mph, both hands on the wheel. Pull at the wheel against openpilot: it has to give way at once. Brake: everything has to go off.
8. Look at both blind spot radars and the dash afterwards. Any new warning: take the comma off and drive without it.

Not with a trailer: one owner reports that Ford's cruise and lane centering go off, another swings of the trailer.

## When openpilot goes on and off

It follows the truck's cruise, like upstream openpilot: cruise on, it steers; brake or cancel, it ends.

## What came over from the Tesla branches

[What came over, and what didn't](docs-maverick/what-came-over.md), and [the options](docs-maverick/options.md).

## Where the truck support comes from

- commaai/opendbc 66b40028, the one that openpilot 1.0 shipped with. It is in this repository as files, not as a submodule.
- commaai/opendbc pull request 4069 (2026 F-150 with the same signed messages, open, not merged): the 16 byte messages and panda's check of them.
- New here: the Maverick itself (`FORD_MAVERICK_MK1_5`), recognized by its VIN (Maverick, model year 2025 or 2026), and `test_maverick_2025.py`. Wheelbase and steering ratio are those of the 2022-24 truck. How strongly it steers is taken over from there too.
- No firmware of this truck is known here. The VIN has to come over the OBD port.

## Report a problem

The same day, on Wi-Fi: note the route, the exact words on the screen, and what you had just done. With the truck off, `tools/scripts/drive_report.py` on the comma says how it steered (see [options](docs-maverick/options.md)).
