# Car signals on the driving screen

Up to six of the car's own signals in small text, for diagnosis. Off by default: **Settings > Developer > Car signals on the driving
screen**. **Choose the car signals**, under it, has all of them with what the car says right now. Both commas have it.

- It only listens. Nothing is sent to the car.
- **not heard**: the message isn't arriving. **no value**: it arrives, but the car marks it as not available, or it makes no sense.
  Nothing is estimated, and an old value goes away after 3 seconds (CAC after 30).
- An alert you have to act on hides the signals. On the comma 4 they take the place of the developer display and the status line.

## Which ones work

| Signal | Message | With the harness as it is |
|---|---|---|
| Motor torque, motor speed, accelerator pedal | 0x108 on the chassis bus | Yes. Torque was seen following cruise in a drive log |
| Battery current, voltage | 0x102 on the powertrain bus | No, two more wires |
| Cell capacity (CAC): average, lowest, highest | 0x7E2, page 0, powertrain | No, two more wires |
| Cell voltage: lowest, highest, difference. Battery temperature | 0x332, powertrain | No, two more wires |
| Isolation resistance, steps of 20 kOhm | 0x212, powertrain | No, two more wires |
| State of charge, full battery energy | 0x302, 0x382, powertrain | No, two more wires |

None of the battery messages is in this repository's list of what a pre-AP car sends on the comma's bus
(`opendbc/car/tesla/fingerprints.py`). A raw log of a drive settles it for one car.

Isolation is one number in this message. No public source was found that splits it into internal (inside the pack) and external (the
rest of the car) for a Model S of these years.

## The two wires

**Not tried on a car.** The powertrain bus also carries what the motor and the battery say to each other. A short between the two wires,
or to 12 V or ground, can take the car's drive away.

| | Car's 12-pin diagnostic connector | Comma harness box v3, 18-pin plug |
|---|---|---|
| High | pin 1 (CAN3 H) | pin 8, joined to 9 in the box (CAN1 H) |
| Low | pin 6, beside pin 1 (CAN3 L) | pin 7, joined to 11 in the box (CAN1 L) |

The car's pins come from one forum post, the box's from comma's drawing. The box puts no resistor across this pair, and none is needed.
Comma's drawing says nothing about what a harness of another maker has in those places.

**Where the car's connector is.** Built before August 2014: behind the side cover at the driver's end of the instrument panel, says Tesla's
manual. An owner of a 2013 car found one in the cubby under the center screen. Later cars: in the center console under the screen.

1. **Update first.** Install a version that has this page and finish the pre-autopilot software flash page once. From then on nothing is
   sent on this pair on its own, also not the questions at the start (`car_helpers.py`, `_keep_off_bus`). Leave the radar option off: with
   it on, the comma sends the radar's messages on this pair.
2. **Plug instead of splice.** A 12-pin to OBD2 adapter cable goes into the car's connector, so no car wire is cut. With it in your hand,
   find with the meter's beep which holes of the other end belong to pins 1 and 6, and that these two don't beep to each other.
3. **Power off,** in the order of Tesla's manual: charge cable out, all windows fully down, driver's door unlatched, Controls > Safety >
   Power Off, then 12 V battery ground off, first responder loop unplugged (never cut), 2 minutes. Unplug the comma.
   With the 12 V off, don't open a door whose window is up: the glass can shatter.
4. **Measure the car's side.** Pin 1 to pin 6: about 60 ohms. Pin 1 and pin 6 to ground (pin 9) and to 12 V (pin 10): not near zero.
   Anything else: stop, these are not the right pins or something is wrong.
5. **Measure the box,** unplugged: 8 beeps to 9, 7 beeps to 11, 7 does not beep to 8. That also shows that you count the pins the right way.
6. **Look at the plug's places 7 and 8.** A wire that already goes somewhere (a radar) must not be joined. An empty place needs a crimped
   contact that fits the plug (2 mm pitch); don't solder to the box's pins, they are too close together.
7. **Join** high to high and low to low, twisted together, as short as it goes. Solder, a sleeve of heat shrink on each wire, one over both,
   tied away from the pedals and the steering column.
8. **Measure again** at the comma's plug, before it goes into the box: 7 to 8 about 60 ohms, neither near zero to ground.
9. Plug in, power back in reverse order. Any warning on the dash: power off again and unplug the adapter cable.
10. Parked, open **Choose the car signals**. "Hearing the battery" is right. "Another pair" means these two wires are not the powertrain bus.
11. First drive on an empty road.

Sources: car's pins, garygid in
https://teslamotorsclub.com/tmc/threads/logging-multiple-can-buses-to-pc-with-my-can-do-program.64292/ ; harness box,
https://github.com/commaai/hardware/blob/master/harness/v3/Harness_Box.pdf ; connector location,
https://service.tesla.com/docs/ModelS/ServiceManual/en-us/GUID-F043BBA9-95D8-4808-80D8-47D290267B7F.html ; power off,
https://service.tesla.com/docs/ModelS/ServiceManual/en-au/air/GUID-B4F072DA-3583-4456-BD00-07107B151FAD.html

## Compare once

The battery layouts come from https://github.com/dalathegreat/Battery-Emulator (`TESLA-LEGACY-BATTERY.cpp`) and
https://github.com/DaniilKi/tesla-bms-studio. Nobody has compared them with this car.

- **Voltage and cells:** lowest and highest cell times 96 (85 kWh pack; 84 for a 60) should be just around the battery voltage.
- **Current:** current times voltage, divided by 1000, should follow the power gauge. It is probably negative while the car pulls.
- **Charge:** the same as the dash, within a percent or so.
- **CAC and isolation:** only another reader of the same car can confirm these, such as Scan My Tesla.
