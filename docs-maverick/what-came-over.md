# What came over from the Tesla branches

Base: `apone` (7d14e54, openpilot 1.0 for the Model S with Autopilot 1), not `preapone`. On `apone` everything that doesn't depend on the Tesla was already separated, each option asks whether it is in the right car, and panda is upstream's own. `preapone` is further along but tied to the pedal box, the steering retrofit and a changed panda.

## Came over as it was

New menus and search, calm colors, darker screen at night, path colors, numbers at the sides, quick controls, status line, own speed, standing timer, MARK key, developer display, copy of the settings and the code for a phone, chimes (car ahead moved, check the light), volume of routine sounds, lane position, directions with the phone page, speed limit map, model file check, extra cameras check, restart of a crashed program, on-screen installer messages and the boot guard.

From `preapone`, newer than `apone`:

- the phone code one tap away on the driving screen (7533112f4)
- directions that recover from a missed turn, and take the phone's route (a78a6200f)
- the lane for a freeway exit, said in time (b841fafce)
- updates although the comma thinks the car is on (719afaec8)

## Adapted

| What | How |
|---|---|
| Warn when the car isn't steering | Ford gets a curve, not an angle: it compares the sent curve with the driven one, with the Maverick's steering ratio and wheelbase |
| Lane changes on the signal alone | For the Maverick, its warning has to be accepted again, and it says that Ford reports the lever and not the lights |
| Speed limit assist | Display only |
| "This is a 2025-26 Maverick" | New, for a comma that doesn't get the VIN, so that nobody needs SSH for it |
| Steering log and drive report | Read the curve instead of the Tesla's steering unit |
| Saved settings | Under their own file name, so that a Tesla's don't come along |
| Words | "Ford cruise" instead of "Tesla cruise" |

## Left out

| What | Why |
|---|---|
| Speed Control, following gap, acceleration, braking feel, personality, speed limit offset, slowing for signs, lights and corners, why it goes slower | The truck rejects gas and brake commands without Ford's signature. The rows are hidden |
| Stalk following and the full stalk push | The wheel's buttons can't be sent to the truck |
| Pedal box, regen, brake alarm, steering unit setup, Tesla radar, AEB option, battery and fault code tools | Tesla hardware |
| Steering that stays on when you brake, turns, pause while signalling, steering without cruise | Needs a changed panda |
| Driver monitoring off switch | Weakens driver monitoring |
| Corner steering (48926e7cd) | It corrects the steering by what the car did before. Ford's steering unit already corrects itself, and there is no drive to tune it on |
| Car signals on the screen (8d1e5865d) | Shows Tesla battery signals. The Ford ones would have to be found first |
| Correct a wrong speed limit (part of 3dc497366) | Written into the code that slows the car for limits ahead |
| Body, door, wiper and high beam alerts | The truck has its own |
| iPhone app (a51a5e6f3) | It is the same app for every branch. It stays on `preapone` and should work with this phone page, not tried |
