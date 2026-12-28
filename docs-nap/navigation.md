# Navigation from a phone, without comma prime

Directions only: nothing here steers, slows or changes lanes. `navInstruction` and `navRoute` are read by the screen, the map picture and the alerts, not by the driving model or controls.

## What it does

- **Route:** with prime, comma's service. With `MAPBOX_TOKEN` set, Mapbox. Otherwise (`PrimeType` 0, below, or unknown) `navigation/osm.py` asks [FOSSGIS's public Valhalla server](https://github.com/valhalla/valhalla#demo-server), which uses OpenStreetMap data.
- **Destination:** from a phone, with the comma's own page, its app or a shortcut (`navigation/phone_page.py`, below), or over SSH (`navigation/send_destination.py`).
- **Comma 4:** the next turn, its distance, the road, and the time and distance left. The map picture comes from comma's servers; without it the road's name takes its place.
- **3X:** the same in a box under the lane position control, without a map. Alerts are drawn over it, and a full screen alert hides it.

## The lane for an exit

Before a freeway exit, or where a freeway splits, the screen says which side or lane the route needs. **The driver changes lanes**, by hand or with the turn signal and the lane change openpilot already has. The car never starts one because of the route.

- **When:** a sound and a message with 30 s plus 20 s for each lane there may be to cross (1 to 2.2 miles, 1.6 miles at 65 mph with three lanes), and once more at about half of that. In the last 8 seconds it says nothing about changing lanes: missing the exit is the safer way then, and the comma finds a new route.
- **What the map knows:** the side comes with nearly every exit. The lanes are drawn on the map for about half of the exits of US interstates (a random third of OpenStreetMap, December 2026: 2,459 of 4,756). Then the box shows an arrow for each lane, green where the route goes. Without them it says **Keep right, lane not on the map**. If the route, the angle of the roads and the lanes contradict each other, two of them decide, and with one against one it says that the map doesn't say.
- **More than one lane to cross:** "Up to 3 lanes right" counts from the lane that is farthest away, because the comma doesn't know which lane the car is in. One signal is one lane.
- **The right lane leaves earlier:** where the map shows that the outer lane goes off at an exit before, the message waits until that exit is passed, and the box says **Not the next exit**. While the route stays on the freeway, a lane that leaves is shown as **Right lane exits**.
- **No route, no message:** off the route, 5 s without GPS, or without navd there is no message. The same exit on a new route is not announced twice.
- **Already in the outer lane:** if the camera sees the edge of the road right there, it doesn't ask for a signal and leaves out the second message.

`navigation/lanes.py` reads the lanes and times the message, `navigation/lane_words.py` has the words, `selfdrived/lane_call.py` the alert (`navLaneCall`, lowest priority, volume with the routine sounds). A phone that sends its own route has to send `maneuver` and `intersections` of each step too, else only the side is known.

### Changing lanes without the driver's signal: not built

`navInstruction.laneCall` has all that `DesireHelper` would need: side, distance, lanes to cross, and whether the outermost lane is right. What is missing isn't code:

- **Nothing sees the lane beside the car.** This car has no blind spot sensor that openpilot can read, and in a simulation the driving model moved into a lane with a car and a caravan alongside. The road cameras look forward.
- **The comma doesn't know its own lane**, only whether an edge of the road is close. It could count one change too many.
- **Nothing here can switch on the car's turn signal**, so nobody around would be warned.

It would need a confirmation by the driver for each change, or a sensor to the side.

## After a missed turn

- **It notices** within about 4 seconds: 25 m off the route, or driving along it the wrong way. The screen then says **Finding new route** instead of the old next turn.
- **Without internet** it keeps the old route and asks again every 5 seconds. If the car gets back onto any later part of the route, the directions go on from there.
- **Near the destination** it finds a new way too. The directions end when the car drives away after it stood there, or when it is switched off. Driving slowly within 150 m, to park, asks for nothing.
- **With the iPhone app** the phone works out the route and each new one, and sends them (`navigation/phone_route.py`). If it stays quiet for 8 seconds after a missed turn, the comma finds its own route.

## Who sees what

- The Valhalla server gets the car's position, its heading when it moves, and the destination, for every new route.
- A place that arrives without coordinates, as Google Maps links often do, is looked up at OpenStreetMap's address search (Nominatim).

Both services allow light use: at most one request a second, a client name (`openpilot-navd`), and credit to OpenStreetMap, whose map can be corrected at [openstreetmap.org/fixthemap](https://www.openstreetmap.org/fixthemap). navd asks once per route, and waits 10 s, then 20, 40 and 80 s between tries that the server refused. Valhalla asks whoever publishes an app that uses its server to say so in its GitHub Discussions first.

## Destinations and stops

`NavDestination` is cleared when the car is switched off and when openpilot starts. The script also writes `NavDestinationSaved`, and navd brings the destination back at the start of the next drive if it was sent, or still being driven to, in the last 4 hours. It is dropped within 200 m of the destination, or by sending `stop`.

So a place can be sent while the car is off, as long as the comma is on and reachable.

## Phone page

Off by default. On the comma: Settings, Screen, Directions. Turn on **Navigation** and **Send places from a phone**, and scan the code it shows with the phone's camera. The comma has to be on the phone's hotspot or on the same Wi-Fi.

- **Page:** search a place or paste a map link, Home, Work, saved and recent places, the next turn, and **End directions**. In Safari, Share and then **Add to Home Screen** makes it open like an app.
- **Address:** `comma-4.local:8080` and `comma-3x.local:8080`, whatever number the network hands out. `navigation/local_name.py` answers for that name (multicast DNS). If something else has the name, the comma takes `comma-4-2.local` and so on. The code opens the page by number, and the page moves to the name if the phone can reach it.
- **Two commas:** each has its own page, places and phones. The icons are green for the comma 4 and blue for the 3X.

### On the driving screen

While Navigation is on and there is no route yet, the driving screen has a key for the same code:

- **3X:** the **Waiting for route** box, or **Send a place** at the top while no destination is set. The code comes up over the right part of the screen.
- **comma 4:** **Connect a phone** under Waiting for route, or the small code sign at the top while no destination is set. The code takes the place of the directions.

A tap on the code closes it, and it goes away by itself after 2 minutes or once a phone is connected. An alert always comes first and hides it. If **Send places from a phone** is off, it says so and asks before it switches that on. Let a passenger scan it, or do it while you stand.

### Who gets in

- Only devices on the Wi-Fi network the comma is on. Nothing over a SIM card, nothing from beyond the network.
- Only phones connected with the 6 digits on the comma's screen. A code ends after 10 minutes, after 10 wrong tries, or when the screen closes. The comma keeps only hashes of the phones' keys, at most 8 phones.
- A connected phone can search, set or end the destination, send the route to it, keep places and read the directions. A route is checked, and only what the directions on the screen need is kept. The page imports nothing that reaches the car, the settings, files or a shell, and a test compares all settings before and after.
- Other web pages open on the phone can't use it: it only answers to its own address, only to its own page, and the key isn't sent along from other sites.
- Switching **Send places from a phone** off forgets every phone.
- Not encrypted: phones only accept a certificate for a public name. Somebody who knows the Wi-Fi's password and records its traffic could read places and a phone's key, and with that send places. Use it on your own hotspot or home Wi-Fi.

It runs on the slow cores behind everything that drives, also while the car is off. If it dies, the drive goes on and it starts again.

### iPhone app

[To comma](../tools/phone_app/README.md) uses the same connection: Apple's place search, a share button in Apple Maps and Google Maps, and both commas in one app. A Mac with Xcode puts it on the phone with a free Apple account.

### Share button in Maps, with a shortcut

On the page, tap **Send from Maps with the share button** and **Copy the link**. Then in the Shortcuts app:

1. Tap **+**, add **Get Contents of URL**, and paste the link as its URL.
2. Open that action's arrow. Method **POST**, Request Body **JSON**, and a Text field named `place` with **Shortcut Input** as its value.
3. Add **Show Notification** with **Contents of URL** as its text.
4. Open the details, turn on **Show in Share Sheet**, and name it "Send to comma 4".

Sharing the text `stop` ends the directions. The link can send places to that one comma and nothing else, and **Disconnect this phone** on the page ends it.

### For another program

`POST /api/pair` with `{"code": "123456", "app": true}` answers with a key. Send it as `X-Phone-Key`. `GET /hello` says which comma it is, `GET /api/status` what it is doing. `POST /api/go`, `route`, `share`, `stop`, `search`, `save` and `forget` take JSON; `ACTIONS` in `phone_page.py` is the whole list.

## iPhone Shortcut over SSH

The older way. It keeps working and needs no phone page. On the comma, turn on SSH and navigation (alpha) in Settings, Developer. The phone's hotspot must be on, with the comma connected to it.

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

## Two commas over SSH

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
