# Speed limits

With **Speed limit assist** on, cruise follows the speed limit of the road: down before a lower one and back up after it, plus your offset, and never above your MAX. It is off by default.

## Switching it

- **comma 3X:** tap the **LIMIT** box under MAX on the driving screen to switch it on. To switch it off, tap the box and then **Limit off**. Green follows the limit. Blue with HELD is the last limit, because the map has none here. Amber is on, but there is no limit to go by, so cruise goes by MAX. Grey is off.
- **Both commas:** Settings, Steering, **Speed limit assist**. It is the same setting. The comma 4 has no button on its driving screen.
- **Speed limit offset** adds -10 to +15 mph.

## Before a lower limit

The car starts to slow before the sign, so that it is at the new speed when it gets there: from 55 to 25 mph about 530 m before, from 75 to 45 about 800 m. The box then says **NEXT 25** above the limit you are still in. It slows as gently as for any limit, with cruise and regen only. Down a hill, or with a soft cruise, it can still be a few mph over at the sign. A higher limit counts from its sign on.

It looks up to 1600 m ahead and only along the road you are plainly on. Where the road forks and the map can't know which way you go, it goes by the higher of the limits after the fork, and slows for the rest once you have turned. If you turn off a road, a lower limit further along it may have slowed you a little for nothing.

## Corners

Switch on **Curve speed** (Settings, Speed, Curves) as well. The car then also slows for corners on the map, before the camera sees them. The box says **CURVE 30** with the speed it goes for.

- That speed is worked out from the shape of the road. It isn't the number on the yellow sign: OpenStreetMap has a tag for those, but the map file doesn't carry it.
- **Curve speed strength** sets how much the corner may push you aside: 3.0 (gentle), 2.5 (standard) or 2.0 m/s² (firm). A corner of 50 m radius is then about 25 mph on standard.
- **Curve speed offset** adds 0 to 30% to that speed, the same share in slow and fast corners. See below.
- As a corner ends, the car is let go about 1.5 seconds early, because cruise is slow to pull. The rest of the way back up is the car's own cruise: in simulation 15 seconds from 25 to 45 mph. Your foot on the accelerator is quicker.
- Roads are drawn by hand. A corner can be tighter than it is on the map, wet, or blocked. Cruise doesn't go below about 18 mph, so you brake for a hairpin.

### How much faster

The push to the side grows with the square of the speed: +10% pushes 21% harder, +20% 44%, +30% 69%. openpilot steers for at most 3.0 m/s² on a flat road (`MAX_LATERAL_ACCEL_NO_ROLL`), and for about 3.6 on one that is banked by 6%. Past that the car runs wide unless you steer.

| Curve speed offset | Gentle | Standard | Firm |
| --- | --- | --- | --- |
| +0% | 3.0 | 2.5 | 2.0 |
| +10% | 3.6 | 3.0 | 2.4 |
| +20% | 3.6 (no more than +10%) | 3.6 | 2.9 |
| +30% | 3.6 (no more than +10%) | 3.6 (no more than +20%) | 3.4 |

The camera also slows the car when it sees more than 2.8 m/s² coming, less what a banked road takes off. So on a flat road more than about +10% on standard gains nothing. In simulation, on standard, with the camera:

| Corner | +0% | +10% | +20% |
| --- | --- | --- | --- |
| 50 m radius, flat | 24 mph | 24 to 26 | 24 to 27 |
| 110 m radius, flat | 36 to 37 | 37 to 41 | 37 to 43 |
| 110 m radius, banked 6% | 36 to 37 | 37 to 42 | 41 to 45 |

## Correcting a wrong limit

- **comma 3X:** tap the **LIMIT** box while it is on. The arrows go up or down by 5 mph (10 km/h), **SAVE** keeps the number. **Map's number** takes your limit away again. The panel closes by itself after 15 seconds and changes nothing without SAVE. The number is for the road where you opened the panel, also when you save it a little later.
- **comma 4:** the row **Limit on this road** in the quick controls, which are off by default (Settings, Screen, **Quick controls**). It saves itself 2.5 seconds after the last tap. One step below the lowest number is the map's own.

The box then says **YOURS**. Your limit counts at once, and:

- **Where:** the same road, forward to where the limit or the road's name changes (8 km at most) and back to where the wrong limit began (5 km at most). A higher limit goes back only 400 m, because the sign isn't far behind you. On a two-way road it counts for both directions.
- **How long:** until you change it. It is kept by where the road is, so new maps and software updates leave it alone. Erasing the comma's data removes it.
- **Who sees it:** nobody. It says where you drive, so it stays on this comma, in no log and in no copy of your settings. To help everybody, correct it on [openstreetmap.org](https://www.openstreetmap.org) as well.

If the car isn't sure which road it is on, SAVE is grey.

## Where the map has no limit

Settings, Steering, **Where the limit isn't known**:

- **Hold last limit** (standard): cruise keeps the last limit and never speeds up by itself, also after a red light, without GPS or on a long road. It ends when:
  - the map knows a limit again, higher or lower
  - you switch the assist off: then cruise goes up to MAX
  - you put the car in Park, or drive up to MAX with the accelerator

  To go faster or slower, tap the stalk: the held speed moves 1 mph, more while you hold it, and the box shows it. A full push also moves it 1 mph, or 5 with "Full stalk push" at the car's own 5. MAX moves by the same step, because the car moves its own cruise speed with that tap. Or press the accelerator to the speed you want and let go: that speed is held from then on.
- **Go to my MAX**: cruise climbs back to your MAX, also on a small street.

Right after you switch it on, or start the car, there is no last limit yet, so it goes by MAX until the first known one.

## The stalk while the map knows the limit

A tap up doesn't send the car to MAX here either. It moves MAX for later, and the car goes back to the limit about 3 seconds after your last tap. A single tap of 1 mph can stay. To drive faster than the limits all the time, use the offset, or switch the assist off.

## Stop signs on the map

Settings, Speed, **Stop signs on the map**. Off by default. It works with Speed limit assist on or off, and gets the same map by itself. In the US only.

**At a stop sign on the map** cruise slows before it, down to about 18 mph at the sign, the slowest that the car's cruise can hold. **You brake to stop.** It starts about 900 feet before the sign from 45 mph, 300 from 30 and 1,750 from 60 (in simulation). On the comma 3X the LIMIT box says **STOP SIGN** meanwhile. As soon as the camera sees the stop too, it is a stop as always: cruise goes off for full regen, and BRAKE NOW sounds when that isn't enough. If the camera hasn't seen it about 5 seconds before the sign, the comma says "Stop Sign Ahead, from the map" with a chime.

**At a traffic light on the map** the car doesn't slow. The map can't know its color. The light has one use: from more than 29 mph the camera sometimes sees the beginning of a stop before the stop itself. The car then slows gently for at most 4 seconds, in case it was nothing. With a light on the map up to 250 m ahead it keeps slowing for as long as the camera sees that.

**When the map is wrong:**

- **A sign that isn't there:** the car is down to about 18 mph there, and cruise takes it back up once it is past. That costs about 15 seconds at 45 mph. Press the accelerator for a second while it slows, and it lets go of that sign. Cruise never goes off for a sign that only the map has, and BRAKE NOW never sounds for one.
- **A sign that is missing:** as without this. The camera may see it, or not.
- **A wrong place or direction:** where the map doesn't say which way a sign is for, it counts for the nearest crossing within 60 m. On real roads in Los Angeles, San Francisco and Dallas the guess was right for 99 of 100 signs whose direction is known. A sign that could be for either road of a crossing is left out.
- **Where the road forks** and the map can't know which way you go, nothing after the fork counts yet.

How many signs the map has differs a lot: volunteers add them one by one. In a part of Los Angeles residential streets have 2.8 of them per km on the map, in a part of Dallas 1.2. To add one for everybody, use [openstreetmap.org](https://www.openstreetmap.org).

**Not tried in a car.** All speeds and distances here are simulated.

## The map

The limits come from OpenStreetMap, kept on the comma. It needs no route and no comma prime.

In the US it comes in small parts, each about 28 by 22 km, by itself once the switch is on. That works parked or driving, on Wi-Fi or on your phone's hotspot, with nothing to tap:

- **On the hotspot:** at least 50 km north and south of you and 40 km east and west. That is 4 to 10 MB around a big city, mostly under 2 MB elsewhere, and a little more as you drive on.
- **On normal Wi-Fi:** at least 160 by 120 km, so most trips need nothing on the way.
- **Without internet:** what is on the comma keeps working. Where a part is missing, the box says "no map" until it has come.
- **Newer maps:** a new one is made every month. Wi-Fi fetches what changed, a hotspot only parts that are 60 days old.
- **The limit:** after 100 MB over the phone in a month it stops and waits for a tap. Driving around doesn't get there. It is there for a fault.

Settings, Steering, **Speed limit map** shows how far it is. **Get now** looks for a newer one at once.

### A whole state

Outside the US, or when the small parts can't be reached, it gets the whole state or country you last drove in, as before: 20 MB (Delaware) to 1.2 GB (California), only while parked, by itself on normal Wi-Fi, over a hotspot after a tap on **Get now**. If you switch the car on halfway, it goes on the next time you park. A newer one is fetched every two months.

## What it can't do

- The map can be wrong, old, or have no limit for a road. In the US a limit without "mph" on the map is not used.
- It doesn't know a traffic light's color, school zones, road works, or signs that change.
- It slows with cruise and regen only. You brake if you want to be slower sooner.
- Cruise can't hold less than about 18 mph.
- GPS tells the road. On two roads side by side with other limits it keeps to the one it was on, or shows "not known".

## For developers

`openpilot/selfdrive/speedlimit`: `map_download.py` (what to get, and a whole state: download and pack), `tile_download.py` (the small parts), `tiles.py` (their format), `tile_map.py` (reads them on the device), `osm_pbf.py` (reads an extract), `road_map.py` (the grid of road pieces), `matcher.py` (which road, which limit), `road_ahead.py` (lower limits and curves on the way), `corrections.py` (the driver's own limits, in `corrections.json` beside the maps), `hold.py` (where there is none), stop signs and lights: `SignsAhead` in `road_ahead.py`, `speedlimitd.py` (sends `speedLimitMap` twice a second: `speedLimit` is what cruise goes by, `roadLimit` the sign's number). The planner aims cruise at the lower of MAX and limit plus offset (`_speed_limit_cruise`).

**The small parts:** `.github/workflows/speed-limit-map.yaml` runs `make_tiles.py` once a month on GitHub's own computers, which are free for a public repository. It reads Geofabrik's extract of every state and writes one file for the US, 566 MB on Dec 25 with an index in front, to the release `speed-limit-map`. A comma reads `speed-limits.json` (1 KB, names the newest file), then the index (150 KB, once per map), then only its parts of the file with HTTP range requests. Every part has a checksum in the index and one of its own. github.com leads each request on to another server and refuses about 40 in a row, so the comma keeps that link for ten minutes and goes straight there.

**Stop signs and lights** are in the same file, behind the tiles with the roads, in small tiles of their own (about 4 bytes a sign) with an index of their own. `speed-limits.json` says under `signs` where that index is. Software from before them reads the same file and never looks there, so `FORMAT` stayed 1. A comma gets them only with **Stop signs on the map** on. A sign is found by having exactly the place of a road's point.

- GitHub runs a scheduled job only from the default branch, `master`: the workflow file has to be there too. It takes the code from `preapone`.
- GitHub switches a schedule off after 60 days without any activity in the repository. The commas then keep the map they have.
- A new file with fewer than 90% of the roads or limits of the one before isn't published.
- Try it on a computer: `make_tiles.py out --states delaware`.
- For a format that older software can't read, raise `FORMAT` in `tiles.py`. Older software then goes by whole states.

Map data: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). The small parts are a database made from it, so they are under the same license: `MAP_NOTICE.md` is the text on the release. Extracts by [Geofabrik](https://download.geofabrik.de).

**Who learns what:** GitHub can see which parts of the file a comma asks for, which is where the car is to about 100 km, and its internet address. Geofabrik only sees which state's file is asked for, and only where the small parts don't work.
