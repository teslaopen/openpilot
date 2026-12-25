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
- It doesn't know school zones, road works, or signs that change.
- It starts to slow at the sign, not before, and with cruise and regen only. From 65 to 45 mph takes 20 seconds or more. You brake if you want to be slower sooner.
- Cruise can't hold less than about 18 mph.
- GPS tells the road. On two roads side by side with other limits it keeps to the one it was on, or shows "not known".

## For developers

`openpilot/selfdrive/speedlimit`: `map_download.py` (what to get, and a whole state: download and pack), `tile_download.py` (the small parts), `tiles.py` (their format), `tile_map.py` (reads them on the device), `osm_pbf.py` (reads an extract), `road_map.py` (the grid of road pieces), `matcher.py` (which road, which limit), `hold.py` (where there is none), `speedlimitd.py` (sends `speedLimitMap` twice a second). The planner aims cruise at the lower of MAX and limit plus offset (`_speed_limit_cruise`).

**The small parts:** `.github/workflows/speed-limit-map.yaml` runs `make_tiles.py` once a month on GitHub's own computers, which are free for a public repository. It reads Geofabrik's extract of every state and writes one file for the US, 566 MB on Dec 25 with an index in front, to the release `speed-limit-map`. A comma reads `speed-limits.json` (1 KB, names the newest file), then the index (150 KB, once per map), then only its parts of the file with HTTP range requests. Every part has a checksum in the index and one of its own. github.com leads each request on to another server and refuses about 40 in a row, so the comma keeps that link for ten minutes and goes straight there.

- GitHub runs a scheduled job only from the default branch, `master`: the workflow file has to be there too. It takes the code from `preapone`.
- GitHub switches a schedule off after 60 days without any activity in the repository. The commas then keep the map they have.
- A new file with fewer than 90% of the roads or limits of the one before isn't published.
- Try it on a computer: `make_tiles.py out --states delaware`.
- For a format that older software can't read, raise `FORMAT` in `tiles.py`. Older software then goes by whole states.

Map data: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). The small parts are a database made from it, so they are under the same license: `MAP_NOTICE.md` is the text on the release. Extracts by [Geofabrik](https://download.geofabrik.de).

**Who learns what:** GitHub can see which parts of the file a comma asks for, which is where the car is to about 100 km, and its internet address. Geofabrik only sees which state's file is asked for, and only where the small parts don't work.
