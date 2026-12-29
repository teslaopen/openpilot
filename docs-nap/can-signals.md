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
or to 12 V or ground, can take the car's drive away. Do it with the car off, solder and insulate each wire, and first drive on an empty road.

1. The car's diagnostic connector, on a Model S built before September 2015 with 12 pins: pin 1 is powertrain high (CAN3 H), pin 6
   beside it is low (CAN3 L). One forum source, so check: with the car off and asleep there should be about 60 ohms between the two.
2. The comma harness box v3, 18-pin plug: CAN1 high is pin 8 (also 9), CAN1 low is pin 7 (also 11). High to high, low to low, twisted, short.
   The box puts no resistor across this pair, and none is needed.
3. Leave the radar option off. With it on, the comma sends the radar's messages on this pair.
4. Install a version that has this page first, and finish the pre-autopilot software flash page once. From then on nothing is sent on this
   pair, also not the questions at the start (`car_helpers.py`, `_keep_off_bus`).
5. Car on, open **Choose the car signals**. "Hearing the battery" is right. "Another pair" means that these two wires are not the powertrain bus.

Sources: connector, garygid in
https://teslamotorsclub.com/tmc/threads/logging-multiple-can-buses-to-pc-with-my-can-do-program.64292/ and harness box,
https://github.com/commaai/hardware/blob/master/harness/v3/Harness_Box.pdf

## Compare once

The battery layouts come from https://github.com/dalathegreat/Battery-Emulator (`TESLA-LEGACY-BATTERY.cpp`) and
https://github.com/DaniilKi/tesla-bms-studio. Nobody has compared them with this car.

- **Voltage and cells:** lowest and highest cell times 96 (85 kWh pack; 84 for a 60) should be just around the battery voltage.
- **Current:** current times voltage, divided by 1000, should follow the power gauge. It is probably negative while the car pulls.
- **Charge:** the same as the dash, within a percent or so.
- **CAC and isolation:** only another reader of the same car can confirm these, such as Scan My Tesla.
