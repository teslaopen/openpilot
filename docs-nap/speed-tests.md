# Open road speed tests (pre-AP, stalk following)

Stock cruise takes whole steps of its set speed only: 1 mph (stalk codes 16 and 32) and 5 mph (8 and 4). How smooth a speed change feels depends on when the steps come. These tests measure how the car answers steps, so the timing in `cruise_tune.py` rests on the car and not on a guess.

Page: Settings > Developer > Speed tests and tuning (3X), settings > developer > speed tests and tuning (comma 4).

## How a test runs

1. Pick a test on the page, or all missing ones. This works while parked. A request only arms: `NAPSpeedTestRequest`, for example `run:4,2:12345` for test 4 and then 2, read by the car controller, cleared when the car turns on or off.
2. As soon as following (double pull) and cruise are on, a chime says "Speed Test n Ready". Nothing else is checked.
3. The driver taps the stalk up once. The first step comes 3.5 to 5 s later, earlier when the speed is steady: for 3 s after a driver press the maximum follows the cluster (`engagement.py`, `tesla_preap.h`), and a test step in that time would lower it.
4. The set speed goes down by at most 10 and back to where it was. Never above the driver's maximum, never below cruise's own lowest speed (18 mph).

Every test stands alone: 10 to 19 s, 0.2 to 0.4 miles at 60 mph, in any order, on any road. The page shows which are done.

Brake, accelerator, any stalk press or a disengagement ends it in the same frame, and following has the steps back. Brake Now, the hard slowdown cancel or cruise leaving ENABLED ends it too. What was measured is saved. The same test then waits for the next stretch of road: once following and cruise are on again it is ready, and only a new tap up starts it. When only the last second or so was missing it counts as done and the next one gets ready. The Stop button, or 20 minutes without a start, disarms.

**A test does not look at the road.** The project's owner asked on 2026-12-24 for the test's own checks to come off: on a clear road in the rain they never let a test start, because one bad frame restarted a 2 s wait. A car ahead, the turn signal, steering, the speed range and a steady speed neither hold a test back nor end it. Following sends no steps while a test does, so it does not slow gently for a car ahead, and the steps back up can close in on one. Only the hard slowdown and Brake Now still act. What happened is kept in `preapSpeedTest.noisy` and shown with the results, and noisy runs still count: if the fit fails with them, it is tried without. An exception in the test switches the tests off until the next start and nothing else.

`StalkACC.update(hold_steps=True)` keeps running during a test, so Brake Now and the cancel for full regen work as always. The panda has no notion of a test: every step passes its normal rules.

## Tests

`TESTS` in `opendbc/car/tesla/preap/speed_test.py`: one 1 mph step, 5 taps at 0.3 s, 4 at 1 s, 3 at 2 s, one 5 mph step, two 5 mph steps with the second timed from the car's speed, and a bang-bang test (3 down, 3 up, switched each time the speed crosses the middle, three times). All but the last have two halves, slower and back. The 5 mph tests only show when `stalk_acc.py` has `DECEL_5`.

## What is saved

`openpilot/selfdrive/car/speed_test_store.py` runs with the car on and only listens. The moment a test ends it writes one file to `/data/media/0/speed_tests`, about 45 KB, also when the driver took over: exact speed, set speed, our steps, motor torque, slope. That folder is outside the drive logs, which the comma deletes when space runs low, and outside the software, so updates leave it alone. If the process fails, driving is not affected (`selfdrived.py` ignores it, like `glassd`).

Tests from before this existed are only in the drive logs. `speed_test_report.py --save`, or "Read results" on the page, copies them over. It looks through the newest ten hours, each minute once.

A half counts as done when its last step was watched for 3.4 s. Cut runs count for the values from 5 s on, without their last half second.

## Results

`scripts/nap/speed_test_report.py` takes the newest 4 runs of each test, and `speed_test_fit.py` fits the model of `cruise_tune.py`: gain up and down, delay, lag, and the strongest acceleration either way when a test reached it. It refuses the result when the model is more than 0.25 mph off, a value sits at its limit, or the spread is too wide. In simulation tests 2 and 4 alone are enough on a flat road, all seven on hills. The page shows measured next to current values. Nothing is used until "Use new values" is pressed with the car off. On the comma 3X the same setting can also be changed while driving (`docs-nap/live-tuning.md`).

To print everything saved, over SSH, without changing anything:

    cd /data/openpilot && PATH=/usr/local/venv/bin:$PATH PYTHONPATH=/data/openpilot python scripts/nap/speed_test_report.py

## Slopes

Gravity adds to the motor, and cruise's limits are limits of the motor. `carControl.orientationNED` holds the comma's pitch, good to about 1% of slope. Each run gets a slope and a change of slope of its own, held near what the pitch says, and is fitted with them. In simulation with 2% up, 2% down, a road that tips from flat to 2%, and 1.5% waves the values stay within 20%, mostly much closer. Without a pitch the slope is found from the speed alone.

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
