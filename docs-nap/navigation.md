# Navigation from a phone, without comma prime

Directions only: nothing here steers, slows or changes lanes. `navInstruction` and `navRoute` are read by the screen and the map picture, not by the driving model or controls.

## What it does

- **Route:** with prime, comma's service. With `MAPBOX_TOKEN` set, Mapbox. Otherwise (`PrimeType` 0, below, or unknown) `navigation/osm.py` asks [FOSSGIS's public Valhalla server](https://github.com/valhalla/valhalla#demo-server), which uses OpenStreetMap data.
- **Destination:** the phone runs `navigation/send_destination.py` over SSH and hands it a shared place.
- **Comma 4:** the next turn, its distance, the road, and the time and distance left. The map picture comes from comma's servers; without it the road's name takes its place.
- **3X:** the same in a box under the lane position control, without a map. Alerts are drawn over it, and a full screen alert hides it.

## Who sees what

- The Valhalla server gets the car's position, its heading when it moves, and the destination, for every new route.
- A place that arrives without coordinates, as Google Maps links often do, is looked up at OpenStreetMap's address search (Nominatim).

Both services allow light use: at most one request a second, a client name (`openpilot-navd`), and credit to OpenStreetMap, whose map can be corrected at [openstreetmap.org/fixthemap](https://www.openstreetmap.org/fixthemap). navd asks once per route, and waits 10 s, then 20, 40 and 80 s between failed tries. Valhalla asks whoever publishes an app that uses its server to say so in its GitHub Discussions first.

## Destinations and stops

`NavDestination` is cleared when the car is switched off and when openpilot starts. The script also writes `NavDestinationSaved`, and navd brings the destination back at the start of the next drive if it was sent, or still being driven to, in the last 4 hours. It is dropped within 200 m of the destination, or by sending `stop`.

So a place can be sent while the car is off, as long as the comma is on and reachable.

## iPhone Shortcut

On the comma, turn on SSH and navigation (alpha) in Settings, Developer. The phone's hotspot must be on, with the comma connected to it.

1. In Shortcuts, tap **+**, and name the shortcut "Send to comma".
2. Open its details and turn on **Show in Share Sheet**. A **Receive** action appears at the top. Let it accept **Maps links**, **Locations**, **URLs** and **Text**.
3. Add the **Text** action and put the **Shortcut Input** variable in it.
4. Add **Run Script Over SSH**:
   - Script: `send`
   - Host: the comma's address, Port: `22`, User: `comma`
   - Authentication: **SSH Key**, type ed25519
   - Input: the **Text** from step 3
5. Add **Show Notification** and put the **Shell Script Result** in it.
6. In step 4's SSH Key, tap **Copy Public Key**, get it onto the Mac's clipboard, and run this on the Mac:

   ```bash
   pbpaste | ssh comma@172.20.10.5 'python3 /data/openpilot/openpilot/selfdrive/navigation/send_destination.py --add-key'
   ```

The added key can run this one script and nothing else. Changing the GitHub user in the comma's Developer settings replaces every key, so add it again after that.

## Two commas

Each comma takes its own destination and holds its own keys.

- **Key:** run the command in step 6 once for each comma, with that comma's address. It is the same key.
- **Shortcut:** duplicate "Send to comma", name the copy "Send to 3X", and change only its Host.

## When the comma's address changes

The current address is in the comma's network settings. To give it a second address that stays the same on an iPhone hotspot, next to the one the phone hands out:

```bash
ssh comma@172.20.10.5 'sudo nmcli connection modify "$(nmcli -g GENERAL.CONNECTION device show wlan0)" +ipv4.addresses 172.20.10.14/28 && sudo ip address add 172.20.10.14/28 dev wlan0'
```

Then use `172.20.10.14` as the Host. With two commas on one hotspot, give the second one `172.20.10.13`. The same command with `-ipv4.addresses` and `ip address del` takes it back.

## Checking the route service

Between two public landmarks in San Francisco. It should answer with `"code":"Ok"` and `bannerInstructions`:

```bash
curl -sG -A openpilot-navd -H 'X-Client-Id: openpilot-navd' https://valhalla1.openstreetmap.de/route --data-urlencode 'json={"locations":[{"lat":37.7955,"lon":-122.3937},{"lat":37.8078,"lon":-122.4752}],"costing":"auto","format":"osrm","banner_instructions":true}' | head -c 600
```
