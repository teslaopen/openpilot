# Speed limits

**Speed limit assist** shows the road's speed limit on the driving screen. It is off by default.

It only shows the number. Ford's cruise keeps the speed you set, and the comma can't change it on this truck.

Switch it on in Settings, Speed, **Speed limit assist**. The **LIMIT** box is under MAX on the comma 3X.

## The map

The limits come from OpenStreetMap, kept on the comma. It needs no route and no comma prime.

In the US it comes in small parts, each about 28 by 22 km, by itself once the switch is on. That works parked or driving, on Wi-Fi or on your phone's hotspot, with nothing to tap:

- **On the hotspot:** at least 50 km north and south of you and 40 km east and west. That is 4 to 10 MB around a big city, mostly under 2 MB elsewhere, and a little more as you drive on.
- **On normal Wi-Fi:** at least 160 by 120 km, so most trips need nothing on the way.
- **Without internet:** what is on the comma keeps working. Where a part is missing, the box says "no map" until it has come.
- **Newer maps:** a new one is made every month. Wi-Fi fetches what changed, a hotspot only parts that are 60 days old.
- **The limit:** after 100 MB over the phone in a month it stops and waits for a tap. Driving around doesn't get there. It is there for a fault.

Settings, Speed, **Speed limit map** shows how far it is. **Get now** looks for a newer one at once.

### A whole state

Outside the US, or when the small parts can't be reached, it gets the whole state or country you last drove in, as before: 20 MB (Delaware) to 1.2 GB (California), only while parked, by itself on normal Wi-Fi, over a hotspot after a tap on **Get now**. If you switch the car on halfway, it goes on the next time you park. A newer one is fetched every two months.

## What it can't do

- The map can be wrong, old, or have no limit for a road. In the US a limit without "mph" on the map is not used.
- It doesn't know school zones, road works, or signs that change.
- GPS tells the road. On two roads side by side with other limits it keeps to the one it was on, or shows "not known".

## For developers

`openpilot/selfdrive/speedlimit`: `map_download.py` (what to get, and a whole state: download and pack), `tile_download.py` (the small parts), `tiles.py` (their format), `tile_map.py` (reads them on the device), `osm_pbf.py` (reads an extract), `road_map.py` (the grid of road pieces), `matcher.py` (which road, which limit), `hold.py` (where there is none), `speedlimitd.py` (sends `speedLimitMap` twice a second). The planner could follow it (`_speed_limit_cruise`), but not on this truck, where openpilot has no gas and brake.

**The small parts** come from the release `speed-limit-map` of this repository. A monthly job makes them with `make_tiles.py`; its workflow and guide are on the `preapone` branch (`docs-nap/speed-limits.md`). Both branches read the same file, so raise `FORMAT` in `tiles.py` on both.

Map data: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). The small parts are a database made from it, so they are under the same license: `MAP_NOTICE.md` is the text on the release. Extracts by [Geofabrik](https://download.geofabrik.de).

**Who learns what:** GitHub can see which parts of the file a comma asks for, which is where the car is to about 100 km, and its internet address. Geofabrik only sees which state's file is asked for, and only where the small parts don't work.
