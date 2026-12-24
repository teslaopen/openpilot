# Open road speed tests (pre-AP, stalk following)

Stock cruise takes whole steps of its set speed only: 1 mph (stalk codes 16 and 32) and 5 mph (8 and 4). How smooth a speed change feels depends on when the steps come. These tests measure how the car answers steps, so the timing in `cruise_tune.py` rests on the car and not on a guess.

Page: Settings > Developer > Speed tests and tuning (3X), settings > developer > speed tests and tuning (comma 4).

## How a test runs

1. Arm a test on the page, or all of them. This works while parked. A request only arms: `NAPSpeedTestRequest`, read by the car controller, cleared when the car turns on or off.
2. With following on, a steady speed of 40 to 75 mph at the driver's maximum, no lead, no turn signal and no slowing asked for 2 s, a chime says "Speed Test n Ready".
3. The driver taps the stalk up once. That starts it, 3.5 s later at the earliest: for 3 s after a driver press the maximum follows the cluster (`engagement.py`, `tesla_preap.h`), and a test step in that time would lower it.
4. The set speed goes down by at most 10 and back to where it was. Never above the driver's maximum, never below 30 mph.

Brake, accelerator, any stalk press, firm steering (or 0.5 s of steering torque), a turn signal, the Stop button or a disengagement ends it in the same frame and disarms it. A lead (0.2 s), a slowdown asked by following, Brake Now, the hard slowdown cancel or cruise leaving ENABLED ends it too; following has the steps back in the same frame, and the test waits for a new tap. An unused request expires after 20 minutes. An exception in the test switches the tests off until the next start and nothing else.

`StalkACC.update(hold_steps=True)` keeps running during a test, so Brake Now and the cancel for full regen work as always. The panda has no notion of a test: every step passes its normal rules.

## Tests

`TESTS` in `opendbc/car/tesla/preap/speed_test.py`: single 1 mph steps, 5 taps at 0.3, 1 and 2 s, one 5 mph step, two 5 mph steps with the second timed from the car's speed, and a bang-bang test (3 down, 3 up, switched each time the speed crosses the middle). The 5 mph tests only show when `stalk_acc.py` has `DECEL_5`.

## Results

`scripts/nap/speed_test_report.py` reads the logs (`carState` at 100 Hz, `sendcan`), and `speed_test_fit.py` fits the model of `cruise_tune.py`: gain up and down, delay, lag, and the strongest acceleration either way when a test reached it. It refuses the result when the model is more than 0.25 mph off, a value sits at its limit, or the spread is too wide. The page shows measured next to current values. Nothing is used until "Use new values" is pressed with the car off, and the car controller reads values at start only.

## Motor torque

`DI_torque1.DI_torqueMotor` (0x108, bus 0, 0.25 Nm steps, negative is regen) follows stock cruise's own request. In a logged drive on 2026-12-22 it went from 13.5 to 91.75 Nm within a second of the set speed going from 44 to 49 mph, with the foot off. No motor or battery current is on the bus the comma listens to: the ids known for it on the powertrain bus (0x102, 0x126, 0x154, 0x266) are not in the pre-AP fingerprint.

The page shows it live (`carState.preapMotorTorque`). The report reads the raw `can` messages instead, so tests driven on a version without that field have it too. Per test:

- biggest jump: largest change within 0.1 s
- fastest: steepest change over 0.5 s, per second
- uneven: up and down between the steps of one slowdown, only for steps at least 3 s from first to last
- steady: biggest jump in the 3 s before the first step, the level of plain noise

The fit first checks that torque explains at least 80% of the speed changes, with drag and slope taken as slow. If so it fits torque and speed together, and keeps that answer only when it is surer about gain, delay and lag and still fits the speed. Otherwise speed alone counts, as before.

Why not a PID tune: a PID controller on a set speed that only moves in whole mph hunts around the target. The bang-bang test still gives the textbook PI numbers for comparison. A measured response plus steps timed from it does the job input shaping does on a 3D printer: the steps blend into one push.

Numbers in the tests come from an invented car (`FakeCar`). Only a drive gives real ones.
