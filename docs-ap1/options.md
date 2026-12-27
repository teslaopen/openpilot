# Options that came from the pre-AP branch

Everything here is off, or as it was before, until you change it, except the **new menus** and the **calm colors**. Nothing changes what panda allows.

"Speed Control" is openpilot doing gas and brake (Settings, Speed). It is off by default, and then Tesla's cruise does the speed.

| Option | Installed as | What it does | Works with Tesla's cruise |
|---|---|---|---|
| New menus | On | All settings in eight groups, with a "Most used" page. Off: the old pages | Yes |
| Screen colors | Calm | Less bright, more of the camera picture. Bright is as before | Yes |
| Screen at night | Normal | Darker when it is dark outside | Yes |
| Color of the driving path, Rainbow driving path | Standard, off | Looks only | Yes |
| New driving screen (comma 3X) | Off | Numbers at the sides, the car ahead, steering and cruise in words | Yes |
| Quick controls | Off | Settings on the driving screen. What needs a warning still asks | Yes |
| Status line, developer display | Off | Steering, cruise and gap in words | Yes |
| Own speed on the driving screen, standing timer | Off | Numbers only | Yes |
| Mark key | Off | A key on the driving screen that marks the moment in the recording | Yes |
| Copy of your settings | On | Settings come back after an older version deleted them. A second copy when you tap for it, also as a code to photograph | Yes |
| Warn when the car isn't steering | Off | "Take control" when the wheel stays away from where it was sent | Yes |
| Chimes: car ahead moved, check the light | Off | Sound and text. The car does nothing | Yes |
| Volume of routine sounds | 100% | Engage sound and the two chimes. Warnings keep theirs | Yes |
| Lane changes on the signal alone | Off, behind a warning | From 20 mph. Waits for a push when the car reports something in the blind spot, but nobody has seen that work on this car yet: look yourself | Yes |
| Directions, places from a phone | Off | [navigation.md](navigation.md) | Yes |
| Speed limit assist | Off | [speed-limits.md](speed-limits.md) | Shows the limit, doesn't follow it |
| Say why it goes slower than MAX | Off | Traffic, curve, limit or stop, under MAX | No |

Names and values: `openpilot/common/options.py`. Pages: `openpilot/selfdrive/ui/lib/settings_map.py`. Text: `ui/layouts/settings/options_text.py`.

What openpilot reports after a drive: with the car off, `/usr/local/venv/bin/python3 /data/openpilot/tools/scripts/ap1_drive_report.py` on the comma says where in the lane the car drove, whether it weaves, how it takes curves, and whether the steering warning would have come. It only reads.

## Left on the pre-AP branch

- **Stalk following** and everything that belongs to it: this car's cruise follows by itself.
- **Pedal box, iBooster, brake alarm, steering unit setup:** other hardware.
- **Steering stays on when braking, turns steered by the car:** panda ends control on this car when you brake or turn the wheel firmly, and that stays.
- **Pause steering while signalling:** same reason. Turning the wheel firmly at the corner ends openpilot, so there is nothing to pause.
- **Automatic wipers and high beams, body and door alerts:** this car has its own.
- **Driver monitoring off switch.**
