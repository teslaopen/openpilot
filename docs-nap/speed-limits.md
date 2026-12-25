# Speed limits

With **Speed limit assist** on, cruise follows the speed limit of the road: down for a lower one and back up after it, plus your offset, and never above your MAX. It is off by default.

## Switching it

- **comma 3X:** tap the **LIMIT** box under MAX on the driving screen. Green follows the limit. Blue with HELD is the last limit, because the map has none here. Amber is on, but there is no limit to go by, so cruise goes by MAX. Grey is off.
- **Both commas:** Settings, Steering, **Speed limit assist**. It is the same setting. The comma 4 has no button on its driving screen.
- **Speed limit offset** adds -10 to +15 mph.

## Where the map has no limit

Settings, Steering, **Where the limit isn't known**:

- **Hold last limit** (standard): cruise keeps the last limit and never speeds up by itself, also after a red light, without GPS or on a long road. It ends when:
  - the map knows a limit again, higher or lower
  - you tap the box off: then cruise goes up to MAX
  - you put the car in Park, or drive up to MAX with the accelerator

  To go faster or slower, tap the stalk: the held speed moves 1 mph, more while you hold it, and the box shows it. A full push also moves it 1 mph, or 5 with "Full stalk push" at the car's own 5. MAX moves by the same step, because the car moves its own cruise speed with that tap. Or press the accelerator to the speed you want and let go: that speed is held from then on.
- **Go to my MAX**: cruise climbs back to your MAX, also on a small street.

Right after you switch it on, or start the car, there is no last limit yet, so it goes by MAX until the first known one.

## The stalk while the map knows the limit

A tap up doesn't send the car to MAX here either. It moves MAX for later, and the car goes back to the limit about 3 seconds after your last tap. A single tap of 1 mph can stay. To drive faster than the limits all the time, use the offset, or tap the box off.

## The map

The limits come from OpenStreetMap, kept on the comma. It needs no route, no comma prime and no internet while driving.

1. Switch it on, and leave the comma on normal Wi-Fi with the car parked. It gets the state you last drove in, 20 MB (Delaware) to 1.2 GB (California), and keeps only the roads.
2. Settings, Steering, **Speed limit map** shows how far it is. Over a phone's hotspot it waits until you tap **Get now**, because that uses your phone's data.
3. If you switch the car on halfway, the download goes on the next time you park. Unpacking starts over.

In another state, the box says "no map" until you have parked there with Wi-Fi. A newer map is fetched every two months.

## What it can't do

- The map can be wrong, old, or have no limit for a road. In the US a limit without "mph" on the map is not used.
- It doesn't know school zones, road works, or signs that change.
- It starts to slow at the sign, not before, and with cruise and regen only. From 65 to 45 mph takes 20 seconds or more. You brake if you want to be slower sooner.
- Cruise can't hold less than about 18 mph.
- GPS tells the road. On two roads side by side with other limits it keeps to the one it was on, or shows "not known".

## For developers

`openpilot/selfdrive/speedlimit`: `map_download.py` (parked: which state, download, pack), `osm_pbf.py` (reads the extract), `road_map.py` (the grid of road pieces), `matcher.py` (which road, which limit), `hold.py` (where there is none), `speedlimitd.py` (sends `speedLimitMap` twice a second). The planner aims cruise at the lower of MAX and limit plus offset (`_speed_limit_cruise`).

Map data: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). Extracts by [Geofabrik](https://download.geofabrik.de), which sees which state's file is asked for and nothing else about where you are.
