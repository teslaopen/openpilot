# New options of 2026-12-24: what to check on the car

None of these has been driven. They were tested in a simulated car and on simulated screens only.
All are off by default, and with all of them off the car gets the same commands as before.
Two things did change by default: a full push of the cruise stalk is 1 mph instead of 5 ("NAPStalkPush"), and the driving screen's colors are calm ("Screen colors").

Before each drive: check that the brake, the accelerator, a push on the stalk and firm steering
end or override openpilot at once, as always. Switch on one new option at a time.

With the new menus (on by default), the comma 3X finds a setting by a word of its name: tap the magnifier. `MENUS.md` has the groups.
With them off, settings are on the Steering page unless noted. "Out" is the fastest way to be rid of it on the road.

| Option | Parked check | First drive | Out |
| --- | --- | --- | --- |
| New menus (on by default) | Open every group once and look for text that is cut off. Change the following gap, restart the comma: it kept it. Tap something with an amber triangle: the red warning comes, and nothing changes until you accept. | - | "New menus" under Screen brings the old pages back |
| Quick controls on the driving screen (3X) | Switch it on, start the car. Press every key once, also MORE. Values match the settings page. | Quiet road: change the following distance by one step, see the gap follow. A finger beside a key must not open the menu. | Switch it off in the settings |
| Quick controls beside the road (comma 4) | Switch it on, start the car, swipe right on the driving screen: four pages of big keys, then the home page. A tap on the road still goes home, a swipe left still marks the moment. | Quiet road: change the following distance by one step. Leave a page open: the road comes back by itself after about 5 seconds without a touch, and at once when a warning shows. | Switch it off in the settings |
| New driving screen, numbers at the sides (3X) | Switch it on, start the car. Speed, MAX and LIMIT left, quick controls right, the camera picture between them with the green path on the road. A tap beside a key does nothing, a tap on the road opens the menu. The Steering settings now have tabs on top; "Changed" lists what differs from a new installation. | CAR AHEAD: seconds and speed look right, "none" on an empty road. STEER and FOLLOW change with the stalk, FOLLOW says PAUSED under your foot. | Switch it off in the settings |
| Following gap under 2 seconds | Settings, Speed, Following gap: a step under 2.0 s shows the red warning, and the gap stays at 2.0 s until you accept. | Foot over the brake the whole time. First 2.0 s behind a car on an open freeway, then one step at a time. Brake as soon as the car ahead does, don't wait for the alarm. | Back to 2.0 s or more, or press the brake |
| The chosen gap is held (always on) | - | 2.0 s behind a car on the freeway, with the status line on. Steady: 1.8 to 2.3 s, with a 1 mph step now and then. When the car ahead speeds up, the gap grows to about 3 s and closes again. Tap MARK if it stays over 2.5 s, or if the car surges. | - |
| Slowing for stops, timed by regen (always on) | - | Foot over the brake. A light you know that is red, nobody ahead: the car starts to slow as soon as it plans the stop, first gently. Compare a cold start with half an hour later: about the same place at the line. Tap MARK for a light it missed, for slowing where there is no stop, and for a stop far too early or too late. | The accelerator, or push the stalk |
| TRAFFIC (behind MORE) | ON shows 2.0 s and Quick. OFF brings back the former values. Restart while ON: former values are back. | Slow traffic only. The gap is short and this car has no braking of its own: foot ready. | Tap it again, or change the distance |
| Warn when the car isn't steering | With the car off, in a terminal on the comma: `/usr/local/venv/bin/python3 /data/openpilot/tools/scripts/preap_steer_log.py`. It reads the drives recorded so far and lists when this would have warned. None is what you want. | It must stay silent while the car steers well, also in brisk curves and lane changes. If it comes anyway: write down where, and the words after "The Car Isn't Steering". | Switch it off in the settings |
| Steering in general | After a drive, with the car off: `/usr/local/venv/bin/python3 /data/openpilot/tools/scripts/preap_drive_report.py`. It says where in the lane the car sits, if it weaves, how it takes curves, which planned stops were none, and if our stalk messages touched the wipers. It reads only and prints no places. | - | - |
| Speed limits before the sign, and your own limits | Start the car where it has GPS. Tap LIMIT: the panel opens. Change the number, SAVE, and the box says YOURS. Restart the comma: still YOURS once you drive on that road. | A road you know, from a higher into a lower limit, nobody close behind: the box says NEXT and the number, and the car is near it at the sign. Be ready to brake. | Tap LIMIT, then "Limit off" |
| Curve speed with the map | Switch on Curve speed and Speed limit assist. | A corner you know, dry road: the box says CURVE and a speed before you see the corner. Brake if it is too fast for you: the map can be wrong about it. | Switch Curve speed off |
| Curve speed offset | - | First with +5%, on a dry corner you know, nobody coming the other way, both hands on the wheel. Go up one step at a time. If the car drifts to the outside, go one step back. | Set it to +0% |
| Stop signs on the map | Switch it on and wait until Speed limit map says that this area is ready. | A quiet road with a stop sign you know, nobody behind you: the car slows to about 18 mph before it. You brake to stop. Then a road without stop signs: it must not slow. Write down where it slows for nothing. | Accelerator for a second, or switch it off |
| Say why it goes slower than MAX | - | Following a car that is slower than your MAX: "traffic" beside the set speed (on the comma 4 for a moment, together with MAX). With curve speed or speed limit assist on: "curve", "limit". At a red light: "stop". Write down when the word is wrong. | Switch it off in the settings |
| Say what a stalk pull did | In Neutral, pull twice: "Steering Only, Speed control needs Drive". Push away. | Pull twice slowly, about a second apart: "Pull twice faster". Below 19 mph: "Cruise needs 19 mph". A normal double pull says nothing. | Switch it off in the settings |
| Say what is on | A line on the driving screen: STEERING OFF, FOLLOWING OFF. | Single pull: STEERING ON, FOLLOWING OFF. Double pull: both ON. Behind a car: the real gap beside the chosen one. Brake: FOLLOWING OFF, or WAITS when cruise comes back by itself. | Switch it off in the settings |
| Settings in groups (comma 4, only with the new menus off) | - | Steering settings show Speed, Steering, Screen and sound, Car and setup, Changed. Every setting is in one of them. | Switch it off, it is the second button |
| MARK key for the drive log (comma 3X) | - | Tap MARK, lower right: "Bookmark Saved". Use it whenever the car does something odd. | Switch it off in the settings |
| Show your speed (comma 4) | - | The car's speed, upper right. It matches the dash. | Switch it off in the settings |
| How long you have been standing | - | Stop for a light: after 3 s the 0 becomes 0:03, 0:04 and so on. It goes when you roll. | Switch it off in the settings |
| Pause steering while signalling | Its warning comes first. | Empty parking lot, below 20 mph: signal, the screen says "Steer Yourself, Signal On". Turn by hand. Steering returns with a sound about a second after the signal is off and the wheel is straight. Then hazard lights: no pause. | Firm steering or the stalk |
| Chime when the car ahead drives off | - | Stand behind a car with steering on for 3 s. One chime after it rolls. | Tap CHIMES |
| Chime to check the light | - | Red light, nobody ahead. It may chime early, late or not at all: write down which. | Tap CHIMES |
| Volume of routine sounds | 25%, then engage: quieter. Disengage: as loud as ever. | - | 100% |
| Full stalk push: only 1 mph (on by default) | Settings show "Only 1 mph". | Empty road, 40 mph, cruise on. Push up fully once: MAX goes up by 1, the car's own display jumps and comes back within 2 s. The same down. Then hold the small click up for 3 s: MAX climbs about 3 a second. | "Car's own 5", from the next start |
| Full stalk push, the experimental ones | Pick one, accept its warning, turn the car off and on. | Empty road, nobody behind, foot ready. Only one choice per drive, see the table below. | Brake. Then "Only 1 mph" and restart the car |
| Screen colors (also in the quick controls) | Path, lines and buttons are soft, more so in the dark. After 5 seconds the buttons fade; one tap on a faded button works. | Any warning brings the bright colors back at once. Engaged, steering only and off still tell apart. | Calm |
| Screen at night | In the dark: darker. | Any alert brings the full brightness back at once. | Normal |
| Color of the driving path, rainbow path | Colors show while the car is on. | You no longer see green turn to red as it slows. | Normal |
| Save a copy of my settings | Save, change a setting, put back. Driver monitoring and options with a warning are left alone. The copy is also a file: `/data/media/0/my_settings.json`. | - | - |
| Show my settings as a code | Scan it with a phone: it reads the settings you changed. | - | - |
| Lane changes on the signal alone: at the edge of the road | - | Right lane of an empty highway, signal right: it must wait for a push on the wheel. Cancel. Where there is a lane, it starts as before. | Cancel the signal |
| Navigation: the lane for an exit | - | Set a place behind a freeway exit you know. One to two miles before: a sound, the side, and arrows for the lanes if the map has them. Compare with the signs. Check the lane, signal, nudge. | Drive on: a missed exit gives a new route |
| Driving model files | Both read "ready" with their size. | - | - |
| Warnings accepted while driving | - | Open one, touch nothing: it closes by itself after 15 s and the option stays off. | "Keep it off" |

Also new and on by default:

- The brake alarm: a soft beep at "Get Ready To Brake", the loudest sound as soon as it says "Brake Now". A softer one asks for a warning first.
- The first tap on the driver face icon opens the driver monitoring warning on the driving screen.

## Full stalk push, one drive for each choice

Straight empty road, nobody behind, cruise on by a double pull. Nobody has seen yet what this car does
with a lever that is held, so the first hold is the test. Ask someone behind you once whether the brake
lights come on while it slows. The steering stays on in all of them.

| Choice | Do this | It should |
| --- | --- | --- |
| Short or held | 45 mph. Push down fully and hold for 3 s, let go. Wait 10 s. Push up fully and hold for 1 s. | Slow like lifting off, keep the speed at the release, not climb by itself. Then go back to MAX. |
| By speed | The same at 45 mph with a quick push. Then at 30 mph. | Slow at once at 45. Move by 1 mph at 30. |
| Match traffic | MAX 45, let it slow to 35 behind a car, push down fully. When the car is gone, wait 10 s. Push up fully. | Stay at 35. Then go back to 45. |
| Calm traffic | 40 mph. Push down fully. Drive a few minutes with stops. Push up fully. | Say "calm traffic" in the MAX box, 35 at most, more distance. Then everything as before. |
| Following gap | Behind a car at 40 mph, far away at first. Push down fully, wait 10 s, push up fully. | Show the new gap each time and keep the speed of MAX. |
| Hold to ramp | 40 mph. Push down fully, hold for 3 s, let go. Then up for 2 s. | Count MAX slowly, then faster, and stop when you let go. The car follows after that. |
| Pass and return | 40 mph. Push up fully, hold for 4 s, let go. | Speed up by up to 5 mph while held, then go back to 40. |

Stop the test and write it down if the car speeds up after a push down, if cruise comes back by itself
while the lever is still held, or if it does not stop speeding up when you let go.

What to write down when something is off: the option, speed, what the car did, what the screen said,
and the time. Leave out places and names, this repository is public.
