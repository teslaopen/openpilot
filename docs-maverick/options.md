# Options

Everything here is off, or as in upstream openpilot, until you change it, except the **new menus** and the **calm colors**. Nothing changes what panda allows.

| Option | Installed as | What it does |
|---|---|---|
| New menus | On | All settings in eight groups, with a "Most used" page. Off: the old pages |
| Screen colors | Calm | Less bright, more of the camera picture. Bright is as before |
| Screen at night | Normal | Darker when it is dark outside |
| Color of the driving path, Rainbow driving path | Standard, off | Looks only |
| New driving screen (comma 3X) | Off | Numbers at the sides, the car ahead, steering and cruise in words |
| Quick controls | Off | Settings on the driving screen. What needs a warning still asks |
| Status line, developer display | Off | Steering, cruise and gap in words |
| Own speed on the driving screen, standing timer | Off | Numbers only |
| Mark key | Off | A key on the driving screen that marks the moment in the recording |
| Copy of your settings | On | Settings come back after an older version deleted them. A second copy when you tap for it, also as a code to photograph |
| Warn when the car isn't steering | Off | "Take control" when the wheel stays away from where it was sent |
| Chimes: car ahead moved, check the light | Off | Sound and text. The car does nothing |
| Volume of routine sounds | 100% | Engage sound and the two chimes. Warnings keep theirs |
| Lane changes on the signal alone | Off, behind a warning | From 20 mph. Waits for a push when Ford's blind spot radars see something, if your truck has them: look yourself. Use the full lever, a light tap is most likely over too soon |
| Directions, places from a phone | Off | [navigation.md](navigation.md) |
| Speed limit assist | Off | Shows the limit, doesn't follow it: [speed-limits.md](speed-limits.md) |
| This is a 2025-26 Maverick | Off, behind a warning | For a comma that doesn't recognize the truck. Counts from the next start |
| Lane position | Center | Where the truck aims in the lane, up to 60 cm left or right |

Names and values: `openpilot/common/options.py`. Pages: `openpilot/selfdrive/ui/lib/settings_map.py`. Text: `ui/layouts/settings/options_text.py`.

What openpilot reports after a drive: with the car off, `/usr/local/venv/bin/python3 /data/openpilot/tools/scripts/drive_report.py` on the comma says where in the lane the car drove, whether it weaves, how it takes curves, and whether the steering warning would have come. It only reads.

Hidden on this truck, because they need openpilot's own gas and brake: Speed Control, following gap, acceleration, braking feel, initial max speed, driving personality, speed limit offset, what to do without a limit, and why it goes slower than MAX.
