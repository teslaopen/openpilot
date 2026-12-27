#!/bin/bash
# Builds the iPhone app on this Mac and puts it on your iPhone, with a free Apple account. Run it again any time.
#   install.sh           build and install now, and renew it every few days from then on
#   install.sh --renew   what the Mac runs by itself: installs again when the app has 2 days left
#   install.sh --stop    end the renewing
# A free account's apps stop opening after 7 days. Installing again gives another 7 and keeps your places.
set -u
cd "$(dirname "$0")" || exit 1
HERE=$PWD
KEEP="$HOME/Library/Application Support/To comma"
AGENT="$HOME/Library/LaunchAgents/org.teslaopen.tocomma.renew.plist"
LOG="$KEEP/log.txt"
RENEW=; [ "${1:-}" = --renew ] && RENEW=1
mkdir -p "$KEEP"

stop() {
  echo; echo "STOP: $1"
  if [ -n "$RENEW" ] && [ -n "$(find "$KEEP/installed" -mtime +5 2>/dev/null)" ]; then
    osascript -e 'display notification "Unlock the iPhone near this Mac, or connect it by cable." with title "The To comma app runs out soon"' >/dev/null 2>&1
  fi
  exit 1
}

if [ "${1:-}" = --stop ]; then
  launchctl bootout "gui/$(id -u)" "$AGENT" 2>/dev/null; rm -f "$AGENT"
  echo "It no longer renews by itself."; exit 0
fi
# More than 2 days left: nothing to do yet
[ -n "$RENEW" ] && [ -z "$(find "$KEEP/installed" -mtime +4 2>/dev/null)" ] && exit 0

xcodebuild -version >/dev/null 2>&1 || {
  [ -d /Applications/Xcode.app ] || stop "Xcode isn't in Applications."
  stop "Run this once, then this command again:  sudo xcode-select -s /Applications/Xcode.app && sudo xcodebuild -runFirstLaunch"
}

# --- The account: Xcode makes a certificate for it, and the certificate names the team
teams() {
  security find-certificate -a -p -c "Apple Development" 2>/dev/null | awk -v to="$KEEP/cert" '/BEGIN/{file = to (++n) ".pem"} {print > file}'
  local c
  for c in "$KEEP"/cert*.pem; do
    [ -f "$c" ] || continue
    openssl x509 -in "$c" -noout -checkend 0 >/dev/null 2>&1 && openssl x509 -in "$c" -noout -subject 2>/dev/null | sed -nE 's/.*OU ?= ?([A-Z0-9]{10}).*/\1/p'
    rm -f "$c"
  done | sort -u
}
TEAM=${TEAM:-$(cat "$KEEP/team" 2>/dev/null)}
[ -n "$TEAM" ] || TEAM=$(teams)
if [ -z "$TEAM" ]; then
  [ -n "$RENEW" ] && stop "Xcode has no Apple account."
  echo "Xcode needs your Apple account once. It opens now:"
  echo "  1. In the menu bar: Xcode, Settings, then Accounts. Add your Apple account with +."
  echo "  2. Choose it, then Manage Certificates, +, Apple Development, Done."
  echo "This goes on by itself after that."
  open -a Xcode
  for _ in $(seq 180); do sleep 5; TEAM=$(teams); [ -n "$TEAM" ] && break; done
  [ -n "$TEAM" ] || stop "No certificate yet. Do the two steps, then run this again."
fi
if [ "$(echo "$TEAM" | wc -l)" -gt 1 ]; then
  stop "This Mac has more than one team: ${TEAM//$'\n'/ }. Run it with the right one:  TEAM=XXXXXXXXXX bash $HERE/install.sh"
fi

# --- The iPhone
phones() {
  xcrun devicectl list devices --json-output "$KEEP/devices.json" >/dev/null 2>&1
  python3 - "$KEEP/devices.json" <<'XX' 2>/dev/null
import json, sys
for d in json.load(open(sys.argv[1]))["result"]["devices"]:
  h, c, p = d.get("hardwareProperties", {}), d.get("connectionProperties", {}), d.get("deviceProperties", {})
  if h.get("deviceType") == "iPhone" and c.get("pairingState") == "paired" and c.get("tunnelState") != "unavailable":
    print(h["udid"], p.get("developerModeStatus") or "?", p.get("osVersionNumber") or "?", p.get("name", "iPhone"), sep="\t")
XX
}
FOUND=$(phones)
if [ -z "$FOUND" ] && [ -z "$RENEW" ]; then
  echo "Connect the iPhone with its cable, unlock it, and tap Trust if it asks. Waiting."
  for _ in $(seq 60); do sleep 5; FOUND=$(phones); [ -n "$FOUND" ] && break; done
fi
[ -n "$FOUND" ] || stop "No iPhone found."
ALL=$FOUND
if [ -n "${IPHONE:-}" ]; then
  FOUND=$(echo "$ALL" | awk -F '\t' -v name="$IPHONE" 'index(tolower($4), tolower(name))')
  [ -n "$FOUND" ] || { echo "$ALL" | cut -f4; stop "None of these iPhones has \"$IPHONE\" in its name."; }
elif [ -s "$KEEP/phone" ]; then  # the one it was installed on
  FOUND=$(echo "$ALL" | grep -F -- "$(cat "$KEEP/phone")")
  [ -n "$FOUND" ] || [ -z "$RENEW" ] || stop "The iPhone with the app isn't near."
  [ -n "$FOUND" ] || FOUND=$ALL
fi
if [ "$(echo "$FOUND" | wc -l)" -gt 1 ]; then
  echo "$FOUND" | cut -f4; stop "More than one iPhone. Run it with the name of the right one, like this:  IPHONE=\"$(echo "$FOUND" | cut -f4 | head -1)\" bash $HERE/install.sh"
fi
UDID=$(echo "$FOUND" | cut -f1); MODE=$(echo "$FOUND" | cut -f2); NAME=$(echo "$FOUND" | cut -f4)
echo "iPhone: $NAME, iOS $(echo "$FOUND" | cut -f3)"

# --- Build. Without the old permission files Xcode asks Apple for new ones, which last 7 days from now
for d in "$HOME/Library/Developer/Xcode/UserData/Provisioning Profiles" "$HOME/Library/MobileDevice/Provisioning Profiles"; do
  for f in "$d"/*.mobileprovision; do
    [ -f "$f" ] && security cms -D -i "$f" 2>/dev/null | grep -q "org.teslaopen.tocomma" && rm -f "$f"
  done
done
build() {
  xcodebuild build -project ToComma.xcodeproj -scheme ToComma -configuration Release -destination "id=$UDID" -derivedDataPath "$KEEP/build" \
    -allowProvisioningUpdates -allowProvisioningDeviceRegistration DEVELOPMENT_TEAM="$TEAM" > "$LOG" 2>&1
}
echo "Building. If the Mac asks for its password to use a key, type it and choose Always Allow."
if ! build; then
  if grep -qiE "is not installed|download and install the platform" "$LOG" && [ -z "$RENEW" ]; then
    echo "Xcode is missing its iOS part. Downloading it from Apple, several GB."
    xcodebuild -downloadPlatform iOS && build
  fi
fi
APP="$KEEP/build/Build/Products/Release-iphoneos/ToComma.app"
if ! grep -q "BUILD SUCCEEDED" "$LOG"; then
  grep -E "error:|requires|Developer Mode" "$LOG" | sort -u | head -8
  grep -q "Developer Mode" "$LOG" && stop "On the iPhone: Settings, Privacy & Security, Developer Mode, on. It restarts. Then run this again."
  stop "It didn't build. The lines above say why, the whole log is in $LOG"
fi

# --- Install
if ! xcrun devicectl device install app --device "$UDID" "$APP" > "$LOG.install" 2>&1; then
  grep -iE "error|reason" "$LOG.install" | head -5
  [ "$MODE" = disabled ] && stop "On the iPhone: Settings, Privacy & Security, Developer Mode, on. It restarts. Then run this again."
  stop "The iPhone didn't take it. Unlock it and run this again."
fi
# The permission file in the app says when it runs out. The renewing goes by that: 7 days before it counts as the day of the install
END=$(security cms -D -i "$APP/embedded.mobileprovision" 2>/dev/null | plutil -extract ExpirationDate raw -o - - 2>/dev/null)
END=$(date -juf '%Y-%m-%dT%H:%M:%SZ' "$END" +%s 2>/dev/null || date -v+7d +%s)
echo "$TEAM" > "$KEEP/team"; echo "$UDID" > "$KEEP/phone"; touch -t "$(date -r $((END - 7 * 86400)) +%Y%m%d%H%M)" "$KEEP/installed"
echo "INSTALLED: \"To comma\" is on $NAME until $(date -r "$END" '+%A, %B %d')."
[ -n "$RENEW" ] && exit 0

[ "$MODE" = enabled ] || echo "If it doesn't open: Settings, Privacy & Security, Developer Mode, on."
echo "The first time, also: Settings, General, VPN & Device Management, your Apple account, Trust."

# --- Renew by itself: a look every 4 hours, and at the next chance when the Mac was asleep
mkdir -p "$(dirname "$AGENT")"
cat > "$AGENT" <<XX
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>org.teslaopen.tocomma.renew</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$HERE/install.sh</string><string>--renew</string></array>
  <key>StartInterval</key><integer>14400</integer>
  <key>StandardOutPath</key><string>$KEEP/renew.txt</string>
  <key>StandardErrorPath</key><string>$KEEP/renew.txt</string>
</dict></plist>
XX
launchctl bootout "gui/$(id -u)" "$AGENT" 2>/dev/null
launchctl bootstrap "gui/$(id -u)" "$AGENT" && echo "This Mac now renews it by itself when the iPhone is near. To end that: bash $HERE/install.sh --stop"
