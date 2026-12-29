Speed limits, roads, stop signs and traffic lights of the US, in small tiles for the comma. A scheduled job makes a new file every month. It is not a version of openpilot.

- **Data:** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). State extracts by [Geofabrik](https://download.geofabrik.de).
- **License:** this map file is a database derived from OpenStreetMap, and is available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). You may copy, change and share it, with this credit and under the same license.
- **What was changed:** only the roads for cars are kept, with their speed limits, direction, kind and a number made from their name. Of the points on them only stop signs and traffic lights are kept, with the direction they are for. All is cut into tiles of a quarter degree, and points are rounded to 0.1 m.
- **How it is made, and its format:** `make_tiles.py` and `tiles.py` in `openpilot/selfdrive/speedlimit` on the `preapone` branch.

The limits, signs and lights can be wrong, old or missing. There is no warranty of any kind. Look at the signs.
