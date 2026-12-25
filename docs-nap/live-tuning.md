# Tuning while driving (comma 3X, pre-AP, stalk following)

TUNE sits under the LIMIT box on the comma 3X driving screen. It opens a panel with one thing to adjust at a time, in small steps. It closes by itself after 30 s, and makes room for every critical alert and the red brake banner. The comma 4 has no such panel.

| On the screen | What the driver notices | Value in `cruise_tune.py` |
|---|---|---|
| Slowing down: how strong | how much it slows for a car ahead or a lower speed | `gain_down` 0.40 to 0.16, standard 0.30 (less is stronger) |
| Slowing down: how it starts | eases into slowing, or slows right away | `jerk_down` 0.26 to 0.64, standard 0.40 |
| Speeding up: how strong | how hard it pulls to get back up to speed | `up_strength` 0.7 to 1.3 |
| Speeding up: how it starts | how the pull builds up | `jerk_up` 0.15 to 0.60, standard 0.30 |
| Speeding up: how soon | how long it waits when the car ahead pulls away | `up_soon` 0.5 to 2.0 |

- **From test drives:** what the speed tests found, see below. The rest goes to standard.
- **As before this drive:** the values from before this drive's first change. A second tap brings the changes back.
- **Standard:** the built-in values.

Changes stay for the next drive.

## How a change reaches the car

The panel writes `NAPCruiseTune`, which holds only what differs from the standard. The car controller reads it twice a second. `StalkACC` eases every value over by 20% of its standard per second, so one step takes 1 to 2 s. A setting that can't be read changes nothing. Each change is in the log ("cruise tune changed").

The tune decides only when following sends its next 1 mph step. While cruise holds its speed, a change sends no step. It is clamped to `TUNE_LIMITS` in the car process, whatever the setting holds.

Not touched by any value, shown in `tests/test_live_tune.py`:

- the brake alarm, the early cue, and the cancel of cruise for full regen: the same in every frame for the same drive
- a real slowdown, from 0.45 m/s² on: never aimed softer than standard, and never with steps further apart
- the driver's maximum, the ways to take over, and the panda's limits

A softer or gentler setting does cost distance: in simulation behind a car that brakes at 1 m/s² the closest gap was 0.6 to 2.5 m smaller, out of 34 to 45 m. The two stronger settings together kept 1.4 to 3.4 m more.

With everything untouched, the old and the new code gave the same output over 3,700,000 random frames.

## What the slowing values do now that they did not before

Before this, `gain_down` and `jerk_down` had next to no effect: every step down came from the part that aims ahead for a real slowdown, and that used fixed numbers made for 0.30 m/s² per mph. That part now scales with `gain_down`, and the time between its steps with `jerk_down`. At the standard values both factors are exactly 1.

`gain_up` above 0.36 counts as 0.36. With more, the pull of an ordinary change is less than one step away, and the car would stop short of its speed.

## What the test drives of 2026-12-24 add up to

12 usable runs of the 7 tests on a comma 3X, all of them noisy because the speed was still changing when they started.

| Value | Standard | Fit | Used | How sure |
|---|---|---|---|---|
| `gain_down` | 0.30 | 0.17 ± 0.03 | 0.22 | weaker than the standard is likely, how much is not known |
| `gain_up` | 0.30 | 0.78 ± 0.51 | standard | higher is likely, but using it made simulated cars slower to catch up |
| `delay_s` + `lag_s` | 1.00 | 0.90 | standard | agrees with the standard |
| `max_up` | 0.65 | 0.73 ± 0.09 | standard | agrees, and following stays below it |
| `max_down` | 0.65 | not reached | standard | not known |

The spread of the fit is too narrow for `gain_down`: simulating 6,000 cars, each with 60 different ways a run may have started, the printed response times alone fit anything from 0.17 to 0.7. So 0.22 is a careful middle. In simulation, on cars from 0.17 to 0.5, it kept 2 to 5 m more distance when a car ahead slowed at 0.4 m/s², with the same alarms and no new surging above about 1 mph.

All of this is simulation. Not driven yet.
