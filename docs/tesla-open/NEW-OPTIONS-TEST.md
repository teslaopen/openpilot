# New options of 2026-12-24: what to check on the car

None of these has been driven. They were tested in a simulated car and on simulated screens only.
All are off by default, and with all of them off the car gets the same commands as before.
One thing outside this table did change by default: a full push of the cruise stalk is 1 mph instead of 5 ("NAPStalkPush").

Before each drive: check that the brake, the accelerator, a push on the stalk and firm steering
end or override openpilot at once, as always. Switch on one new option at a time.

Settings are on the Steering page unless noted. "Out" is the fastest way to be rid of it on the road.

| Option | Parked check | First drive | Out |
| --- | --- | --- | --- |
| Quick controls on the driving screen (3X) | Switch it on, start the car. Press every key once, also MORE. Values match the settings page. | Quiet road: change the following distance by one step, see the gap follow. A finger beside a key must not open the menu. | Switch it off in the settings |
| Quick controls beside the road (comma 4) | Switch it on, start the car, swipe right on the driving screen: four pages of big keys, then the home page. A tap on the road still goes home, a swipe left still marks the moment. | Quiet road: change the following distance by one step. Leave a page open: the road comes back by itself after about 5 seconds without a touch, and at once when a warning shows. | Switch it off in the settings |
| New driving screen, numbers at the sides (3X) | Switch it on, start the car. Speed, MAX and LIMIT left, quick controls right, the camera picture between them with the green path on the road. A tap beside a key does nothing, a tap on the road opens the menu. The Steering settings now have tabs on top; "Changed" lists what differs from a new installation. | CAR AHEAD: seconds and speed look right, "none" on an empty road. STEER and FOLLOW change with the stalk, FOLLOW says PAUSED under your foot. | Switch it off in the settings |
| TRAFFIC (behind MORE) | ON shows 2.0 s and Quick. OFF brings back the former values. Restart while ON: former values are back. | Slow traffic only. The gap is short and this car has no braking of its own: foot ready. | Tap it again, or change the distance |
| Warn when the car isn't steering | With the car off, in a terminal on the comma: `/usr/local/venv/bin/python3 /data/openpilot/tools/scripts/preap_steer_log.py`. It reads the drives recorded so far and lists when this would have warned. None is what you want. | It must stay silent while the car steers well, also in brisk curves and lane changes. If it comes anyway: write down where, and the words after "The Car Isn't Steering". | Switch it off in the settings |
| Say why it goes slower than MAX | - | Following a car that is slower than your MAX: "traffic" beside the set speed (on the comma 4 for a moment, together with MAX). With curve speed or speed limit assist on: "curve", "limit". At a red light: "stop". Write down when the word is wrong. | Switch it off in the settings |
| Say what a stalk pull did | In Neutral, pull twice: "Steering Only, Speed control needs Drive". Push away. | Pull twice slowly, about a second apart: "Pull twice faster". Below 19 mph: "Cruise needs 19 mph". A normal double pull says nothing. | Switch it off in the settings |
| Pause steering while signalling | Its warning comes first. | Empty parking lot, below 20 mph: signal, the screen says "Steer Yourself, Signal On". Turn by hand. Steering returns with a sound about a second after the signal is off and the wheel is straight. Then hazard lights: no pause. | Firm steering or the stalk |
| Chime when the car ahead drives off | - | Stand behind a car with steering on for 3 s. One chime after it rolls. | Tap CHIMES |
| Chime to check the light | - | Red light, nobody ahead. It may chime early, late or not at all: write down which. | Tap CHIMES |
| Volume of routine sounds | 25%, then engage: quieter. Disengage: as loud as ever. | - | 100% |
| Screen at night | In the dark: darker. | Any alert brings the full brightness back at once. | Normal |
| Color of the driving path, rainbow path | Colors show while the car is on. | You no longer see green turn to red as it slows. | Normal |
| Save a copy of my settings | Save, change a setting, put back. Driver monitoring and options with a warning are left alone. | - | - |
| Driving model files | Both read "ready" with their size. | - | - |
| Warnings accepted while driving | - | Open one, touch nothing: it closes by itself after 15 s and the option stays off. | "Keep it off" |

Also new and on by default:

- The brake alarm is the loudest sound from the first beep. A softer one asks for a warning first.
- The first tap on the driver face icon opens the driver monitoring warning on the driving screen.

What to write down when something is off: the option, speed, what the car did, what the screen said,
and the time. Leave out places and names, this repository is public.
