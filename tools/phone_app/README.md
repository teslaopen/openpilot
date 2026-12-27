# To comma, an iPhone app that sends places to the comma

Search a place, or tap **Share** in Apple Maps or Google Maps and then **To comma**. The app shows the comma's next turn, keeps Home, Work and recent places on the phone, and switches between a comma 4 and a comma 3X. It can set or end the destination and send the route, and nothing else.

**While you drive** the phone finds the route, notices a missed turn within a few seconds, and sends the comma a new route. That goes on with the screen locked or another app open. Swiping the app away ends it, and then the comma finds its own routes.

- **After Share** open the app once: the share button only sends the place, and iOS starts the position only for an open app.
- **It stops by itself** when the directions end, 3 minutes after you stopped at the place, after 30 minutes without moving, or when the comma hasn't answered for 15 minutes.
- **No live traffic:** the route comes from the same OpenStreetMap service that the comma asks.
- **To switch it off:** **This phone finds the route**, under the sign.
- YOUR USE OF THIS REAL TIME ROUTE GUIDANCE APPLICATION IS AT YOUR SOLE RISK. LOCATION DATA MAY NOT BE ACCURATE.

It talks to the comma's own [phone page](../../docs-nap/navigation.md#phone-page), so that has to be on.

## Put it on your iPhone

You need a Mac with Xcode and an Apple account. A free one is enough.

1. Connect the iPhone with its cable, and run this in Terminal:

   ```bash
   cd ~ && git clone --depth 1 --filter=blob:none --sparse -b preapone https://github.com/teslaopen/openpilot to-comma; cd ~/to-comma && git sparse-checkout set tools/phone_app && git pull -q && bash tools/phone_app/install.sh
   ```

2. If Xcode has no account yet, the command opens it and says what to add.
3. On the iPhone, once: Settings, Privacy & Security, **Developer Mode**. Later: Settings, General, VPN & Device Management, your account, **Trust**.
4. Open the app, tap **Connect a comma**, allow the local network, and type the six numbers from the comma's screen.

**Every 7 days** a free account's apps stop opening. The Mac installs the app again by itself when 2 days are left, with the iPhone near and unlocked. Your places and commas stay. `install.sh --stop` ends that, and running the command again renews it by hand. When it has run out, the phone page in Safari still works.

## What goes where

- **The comma** gets the place, over your hotspot or Wi-Fi, not encrypted.
- **Apple** gets what you search in the app and the area to search in (where the car last was), and links from Google Maps that hold only a name.
- **The route server** (FOSSGIS, OpenStreetMap data) gets the phone's position and the place, once per route.
- **Google** is asked where a short Google Maps link leads.
- Everything else stays on the phone.

## Work on it

`pretend_comma.py` is a pretend comma: `python3 pretend_comma.py 8080 mici`. The workflow `phone_app.yaml` builds the app on a Mac at GitHub, goes through it in a simulated iPhone, and keeps pictures of the screens for a week.
