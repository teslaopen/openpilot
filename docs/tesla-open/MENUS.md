# Settings menus of both commas

One structure for the comma 3X and the comma 4, on by default. **New menus** (`NAPNewMenus`, under Screen, and near the top of the
old steering page) brings the old pages back. Only names, places and the look of the rows changed: no default, no saved key, no
behavior and no warning. The rows are the ones the old pages build.

Nothing here was tried on a real comma. All numbers come from the real pages in the headless app, with made-up touches.

## Where a setting goes

`openpilot/selfdrive/ui/lib/settings_map.py` is the only list: the group, the part, the name on both screens, one short line, and
the marks. **A new row needs a line there**: `tests/test_settings_map.py` fails until it has one. Until then it shows last under
Developer, "Not sorted yet", so it is never lost.

| Group | Parts |
| --- | --- |
| Most used | the ten things people change most, once more |
| Speed | Following, Speed limits, Curves, Speed by the driving model |
| Steering | In the lane, Turn signal |
| Warnings | Alarms, Driver monitoring, Chimes |
| Screen | Driving view, Directions, Colors and light, Units, language, menus |
| Car and updates | Faults and updates, Setup, Wipers and lights, Steering software and pedal box |
| Wi-Fi and device | Connection, Recording, My settings, Power, About |
| Developer | Car signals, Trying out, Access, Test drives, Brake recordings |

On the 3X, Find (the key beside Close) searches names, lines and everyday words like "blinker". It asks for a word only while the
car stands still. Without a word it lists what differs from a new installation. The comma 4 has "changed by you" last.

Marks, the same on both: amber EXPERIMENTAL, and an amber triangle on what shows a safety warning before it counts.

## The way to the ten most used

Beside the tap that changes it, from the open settings. A swipe on the 3X is most of a page, on the comma 4 one card.

| Setting | 3X before | 3X now | comma 4 before | comma 4 now |
| --- | --- | --- | --- | --- |
| Following gap | 1 tap, 5 swipes | nothing | 1 tap, 31 swipes | 1 tap |
| Acceleration | 1 tap, 6 swipes | nothing | 1 tap, 32 swipes | 1 tap, 1 swipe |
| Braking feel | 1 tap, 6 swipes | nothing | 1 tap, 33 swipes | 1 tap, 2 swipes |
| Lane position | 1 tap, 5 swipes | nothing | 1 tap, 30 swipes | 1 tap, 3 swipes |
| Speed limit assist | 1 tap, 3 swipes | nothing | 1 tap, 21 swipes | 1 tap, 4 swipes |
| Speed limit offset | 1 tap, 4 swipes | nothing | 1 tap, 22 swipes | 1 tap, 5 swipes |
| Lane changes on the signal alone | 1 tap, 1 swipe | nothing | 1 tap, 10 swipes | 1 tap, 6 swipes |
| Driver monitoring | 1 tap | 1 swipe | 1 tap, 1 swipe | 1 tap, 6 swipes (Warnings) |
| Screen at night | 1 tap, 9 swipes | 1 swipe | 1 tap, 41 swipes | 1 tap, 9 swipes |
| Check for updates | 1 tap | 1 swipe | 1 tap, 5 swipes | 1 tap, 4 swipes (Car and updates) |

Driver monitoring is further away than before on the comma 4. The face on the driving screen still switches it in one tap, once its
warning was accepted.

## What was wrong before

- 3X: seven pages, one of them ("Steering") 52 rows and almost ten screens long. comma 4: 50 cards in one row there.
- Speed limits, screen colors, wipers, sounds and settings copies were all under "Steering". Driver monitoring was under
  Preferences, the developer display and navigation under Developer.
- "Experimental" stood in the name, in the line under it, or only in the explanation.
- The list on the 3X told you names and nothing else until you tapped one.

## What the design follows

- Few levels, and breadth over depth. More than two steps always fails Euro NCAP's test
  ([SD-203](https://www.euroncap.com/media/91720/sd-203-driver-controls-test-procedure-v11.pdf)). One page took 19 s where eight
  pages took 27 s ([study](https://arxiv.org/html/2404.11469v1)).
- Looking for a thing costs more than reaching for it, and drivers lose their place
  ([UW, 2026](https://faculty.washington.edu/wobbrock/pubs/chi-26.03.pdf)). So the most used ones have a fixed order, and the groups
  stay in sight on the 3X.
- Most used on top, the value beside the name, first words that matter, no jargon, dependents under their main switch
  ([Android settings](https://source.android.com/docs/core/settings/settings-guidelines)).
- No typing while driving ([Android for cars](https://source.android.com/docs/automotive/hmi/car_settings/do_car_settings)).
- Coming back within two minutes opens the page you left
  ([Apple](https://developer.apple.com/design/human-interface-guidelines/settings.md)).

Which ten people change most comes from what drivers of the forks ask for (branch `agent-log`, `robot.md`, "Task 1"), not from
measurements of this car.
