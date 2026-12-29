# Corner steering

Settings, Developer, **Corner steering**. Experimental, off by default, behind a warning. Pre-AP cars only. Tried in simulation, not in a car.

openpilot knows which curve it wants. To get it, it turns the wheel by an angle that a model of the car gives: steering ratio, tires, wheel offset. If your car
turns 7% more than that model says, every corner is taken too tight, and if it turns 9% less, too wide. That happens whatever line is aimed for.

With this on, the comma's motion sensor measures in every corner how much the car really turns, compared with what the wheel's angle should give. The wheel is
then asked for that much less or more.

- It needs a corner or two, and starts over with every drive.
- At most 15% either way, moved slowly (3% a second), above about 11 mph.
- All limits of openpilot and of the panda stay as they are. Your hands still end steering as before.
- Without a good reading from the sensor it fades back to nothing.

## What it doesn't fix

- **Too fast for the corner.** openpilot steers for about 3.0 m/s^2 to the side on a flat road, then the car runs wide. Use Curve speed, or slow down.
- **The camera picks the wrong line.** The car then goes exactly where it was sent.
- **Slippery roads.** Some sliding can look like a car that turns less, and the wheel would then be turned up to 15% further. Keep it off in rain, snow or on gravel.
- **What openpilot has learned already.** It learns the same numbers by itself, only much more slowly, and keeps them from drive to drive. Where it has, there is
  little left to do.

## In simulation

The real steering code with a made-up car, a winding road at 45 mph, how far off the line on average (rms) after the first 30 seconds:

| The car | without | with |
| --- | --- | --- |
| as openpilot believes | 0.11 m | 0.12 m |
| turns 7% more | 0.33 m | 0.12 m |
| turns 15% more | 0.59 m | 0.13 m |
| turns 9% less | 0.39 m | 0.11 m |
| softer tires | 0.30 m | 0.07 m |

## In the log

On or off, about once a minute after the first corners: `corner steering off: the car turns 1.069 of what its wheel says, 42 s of corners, request times 1.000`.
That line says whether there is anything to correct on this car. Between 0.97 and 1.03 there isn't.
