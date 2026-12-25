"""Where every setting is, and what it is called, on both commas. No drawing.

Eight groups in the driver's words. Inside a group the parts come in the order in which people need them, and what is changed
most comes first. The first page, "Most used", shows the same rows once more. The rows themselves (what they do, their limits,
their warnings) stay in the pages that build them: here they only get a name, one short line and a place.

A row without a place is shown last under "Developer", so it can never get lost, and test_settings_map.py fails until it has one.
"""
from dataclasses import dataclass

from openpilot.common.options import OptionKeys as K
from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_ACCEL_PROFILE, PARAM_DECEL_PROFILE, PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM

EXPERIMENTAL_ENDS = (" (experimental)", " (alpha)", " (testing off switch)")


@dataclass(frozen=True)
class Setting:
  name: str                  # what it is called on both screens
  line: str                  # one short line under the name: what it does
  big: str = ""              # what the comma 3X's own page calls it. Empty: only on the comma 4
  small: str = ""            # what the comma 4's own page calls it, without line breaks. Empty: only on the 3X
  key: str | None = None     # the saved setting behind it
  experimental: bool = False
  asks: bool = False         # shows a safety warning before it counts
  needs: str = ""            # only counts while this other setting is on
  words: str = ""            # what else somebody may search for
  icon: str = ""             # comma 4: round buttons have no text, see find_name in the comma 4's menu


@dataclass(frozen=True)
class Part:
  name: str
  settings: tuple[Setting, ...]


@dataclass(frozen=True)
class Group:
  name: str
  small_line: str            # what is in it, on the comma 4's card
  parts: tuple[Part, ...]

  @property
  def settings(self) -> tuple[Setting, ...]:
    return tuple(s for part in self.parts for s in part.settings)


MOST_USED = "Most used"
DEVELOPER = "Developer"
OTHER = "Not sorted yet"

SPEED = Group("Speed", "gap, limits", (
  Part("Following", (
    Setting("Speed control with gas and brake", "Off: Tesla's own cruise sets the speed.", "openpilot Speed Control (gas + brake)",
            "alpha longitudinal", "AlphaLongitudinalEnabled", experimental=True, asks=True, words="longitudinal alpha tacc autospeed"),
    Setting("Tesla emergency braking", "On is normal. Only counts while openpilot controls speed.", "Tesla Emergency Braking (AEB)", "",
            "TeslaStockAebEnabled", asks=True, needs="Speed control with gas and brake", words="aeb automatic stop collision"),
    Setting("Following gap", "Time to the car in front.", "Following Gap", "following gap", PARAM_FOLLOW_DISTANCE,
            needs="Speed control with gas and brake", words="distance closer farther tailgate seconds"),
    Setting("Acceleration", "How eagerly it speeds up.", "Acceleration", "acceleration", PARAM_ACCEL_PROFILE,
            needs="Speed control with gas and brake", words="faster quick gentle brisk"),
    Setting("Braking feel", "How firmly it slows for traffic.", "Braking Feel", "braking feel", PARAM_DECEL_PROFILE,
            needs="Speed control with gas and brake", words="slow smooth firm deceleration"),
    Setting("Initial max speed", "Your MAX when you switch it on.", "Initial Max Speed", "initial max speed", "InitialCruiseSpeedKph",
            needs="Speed control with gas and brake", words="start set speed"),
    Setting("Driving personality", "How close and how firm, in one step.", "Driving Personality", "driving personality", "LongitudinalPersonality",
            needs="Speed control with gas and brake", words="aggressive relaxed standard"),
  )),
  Part("Speed limits", (
    Setting("Speed limit map", "For the area around you.", "Speed limit map", "speed limit map", words="download openstreetmap"),
    Setting("Speed limit assist", "openpilot slows to the road's limit. Not with Tesla's own cruise.", "Speed limit assist", "speed limit assist",
            K.SPEED_LIMIT_ASSIST, words="sign map"),
    Setting("Speed limit offset", "Added to the road's limit.", "Speed limit offset", "speed limit offset", K.SPEED_LIMIT_OFFSET,
            needs="Speed limit assist", words="over under plus"),
    Setting("Where the limit isn't known", "Keep the last limit, or go by your MAX.", "Where the limit isn't known", "if the limit isn't known",
            K.SPEED_LIMIT_UNKNOWN, needs="Speed limit assist", words="hold held"),
  )),
))

STEERING = Group("Steering", "lane, signal", (
  Part("In the lane", (
    Setting("Lane position", "Where the car aims in the lane.", "Lane Position", "lane position", PARAM_LANE_OFFSET_CM,
            words="left right center offset"),
    Setting("Disengage on accelerator", "Pressing the accelerator switches openpilot off.", "Disengage on Accelerator Pedal", "",
            "DisengageOnAccelerator", words="gas pedal cancel"),
  )),
  Part("Turn signal", (
    Setting("Lane changes on the signal alone", "Changes lanes by itself. Nothing checks the blind spot.", "Lane changes on the signal alone",
            "lane change on signal alone", K.SIGNAL_LANE_CHANGE, asks=True, words="blinker nudgeless automatic"),
    Setting("Wait after the signal", "Your time to cancel before it changes lanes.", "Wait after the signal", "wait after signal",
            K.SIGNAL_LANE_CHANGE_DELAY, needs="Lane changes on the signal alone", words="delay blinker seconds"),
  )),
))

WARNINGS = Group("Warnings", "alarms, sounds", (
  Part("Alarms", (
    Setting("Warn when the car isn't steering", "\"Take control\" when the wheel doesn't go where it was sent.",
            "Warn when the car isn't steering", "warn when the car isn't steering", K.STEER_CHECK, experimental=True, words="alarm fault"),
    Setting("Lane departure warnings", "When you drift over a line without signalling.", "Enable Lane Departure Warnings",
            "lane departure warnings", "IsLdwEnabled", words="ldw drift"),
    Setting("Always-on driver monitoring", "It also watches while openpilot is off.", "Always-On Driver Monitoring", "always-on driver monitor",
            "AlwaysOnDM", words="face camera"),
  )),
  Part("Chimes", (
    Setting("Chime when the car ahead drives off", "While you stand. Your car does nothing by itself.", "Chime when the car ahead drives off",
            "car ahead moved chime", K.LEAD_DEPARTED_ALERT, experimental=True, words="sound lead departed"),
    Setting("Chime to check the light", "While you stand. It doesn't see the color.", "Chime to check the light", "check the light chime",
            K.GREEN_LIGHT_ALERT, experimental=True, words="sound green traffic light"),
    Setting("Volume of routine sounds", "Engaging and chimes. No warning.", "Volume of routine sounds", "volume of routine sounds",
            K.ROUTINE_ALERT_VOLUME, words="loud quiet sound"),
  )),
))

SCREEN = Group("Screen", "view, colors, units", (
  Part("Driving view", (
    Setting("Numbers at the sides", "The road in the middle, your speed left, controls right.", "New driving screen, numbers at the sides", "",
            K.NEW_LOOK, words="new look layout design"),
    Setting("Quick controls", "One-tap keys beside the road.", "Quick controls on the driving screen", "quick controls beside the road",
            K.QUICK_CONTROLS, words="buttons keys shortcuts"),
    Setting("Say what is on", "Steering, cruise and the real gap in one line.", "Say what is on", "say what is on", K.STATUS_LINE,
            words="status line"),
    Setting("Say why it goes slower than MAX", "Traffic, curve, limit or stop.", "Say why it goes slower than MAX",
            "say why it's slower than MAX", K.WHY_SLOWER, words="reason"),
    Setting("Show your speed", "In the upper right corner. An alert comes instead of it.", "", "show your speed", K.OWN_SPEED, words="mph km/h"),
    Setting("How long you have been standing", "Minutes and seconds, after 3 seconds at a stop.", "How long you have been standing",
            "how long you've been standing", K.STANDSTILL_TIMER, words="timer standstill stop"),
    Setting("MARK key for the drive log", "One tap marks a moment in the drive log.", "MARK key for the drive log", "", K.MARK_KEY,
            words="bookmark flag"),
    Setting("Developer display", "Steering, cruise, the car ahead and what is wrong, in words.", "Developer heads-up display (HUD)",
            "developer heads-up display", K.DEVELOPER_HUD, words="hud debug"),
  )),
  Part("Directions", (
    Setting("Navigation", "Directions to a place you send from your phone.", "Navigation", "navigation", "NavigationEnabled",
            experimental=True, words="map route directions"),
    Setting("Send places from a phone", "With the phone app, or a page the phone opens.", "Send places from a phone", "send places from a phone",
            "NavPhonePage", needs="Navigation", words="iphone app destination address route"),
    Setting("Connect a phone", "Shows a code to scan or type, once for each phone.", "Connect a phone", "connect a phone", needs="Navigation",
            words="iphone app pair code qr destination"),
  )),
  Part("Colors and light", (
    Setting("Screen at night", "Darker than normal when it is dark outside.", "Screen at night", "screen at night", K.SCREEN_NIGHT_DIM,
            words="brightness dim dark"),
    Setting("Screen colors", "Calm shows more of the camera picture.", "Screen colors", "screen colors", K.SCREEN_COLORS, words="bright calm"),
    Setting("Color of the driving path", "A fixed color hides that it turns red as you slow.", "Color of the driving path", "driving path color",
            K.THEME, words="theme green"),
    Setting("Rainbow driving path", "Wins over the color above.", "Rainbow driving path", "rainbow path", K.RAINBOW_PATH, experimental=True,
            words="theme fun"),
  )),
  Part("Units, language, menus", (
    Setting("Metric units", "Speed in km/h instead of mph.", "Use Metric System", "use metric units", "IsMetric", words="kilometers mph"),
    Setting("Language", "The language of this screen.", "Change Language", "", words="english"),
    Setting("New menus", "Off brings the old settings pages back.", "New menus", "new menus", K.NEW_MENUS, words="old layout classic"),
  )),
))

CAR = Group("Car and updates", "updates, faults, setup", (
  Part("Faults and updates", (
    Setting("Faults and notices", "What the comma reports while parked.", "Faults and notices", "faults and notices", words="alert error problem"),
    Setting("Updates only download while the car is off", "Switch the car off to check or to install.",
            "Updates are only downloaded while the car is off.", ""),
    Setting("Check for updates", "Downloads only while the car is off.", "Check for updates", "check for updates", words="software version new"),
    Setting("Install update", "The comma restarts.", "Install Update", "install update", words="software"),
    Setting("Current version", "Tap for what is new in it.", "Current Version", "version", words="software release notes"),
    Setting("Update history", "The last few updates in short.", "Update history", "", words="release notes changes"),
    Setting("Branch", "Which software it downloads.", "Branch", "branch", words="software ap1 apone"),
    Setting("Driving model files", "Were the driving models really downloaded?", "Driving model files", "driving model files",
            words="check path missing"),
  )),
  Part("Setup", (
    Setting("Reset calibration", "After you moved the comma on the windshield.", "Reset Calibration", "reset calibration",
            words="camera mount angle"),
    Setting("Cabin camera", "See what driver monitoring sees. Car off.", "Cabin Camera", "driver camera preview", words="face preview driver"),
    Setting("Extra cameras", "Can this comma use a backup or mirror camera?", "Extra Cameras", "", words="usb reverse rear"),
    Setting("Enable openpilot", "Off: only the car's own driver assistance.", "Enable openpilot", "enable openpilot", "OpenpilotEnabledToggle",
            words="on off stock"),
  )),
))

DEVICE = Group("Wi-Fi and device", "network, recording, power", (
  Part("Connection", (
    Setting("Wi-Fi and network", "Choose a network, or share this one.", "Wi-Fi and network", "network",
            words="wifi internet hotspot tethering cellular sim apn roaming password ip"),
    Setting("Pair with comma connect", "See your drives at connect.comma.ai.", "Pair Device", "pair to connect", words="prime account phone"),
  )),
  Part("Recording", (
    Setting("Record and upload the cabin camera", "Helps improve driver monitoring.", "Record and Upload Cabin Camera",
            "record & upload cabin camera", "RecordFront", words="privacy driver video"),
    Setting("Record and upload the microphone", "Adds sound to your drive videos.", "Record and Upload Microphone Audio",
            "record & upload mic audio", "RecordAudio", words="privacy audio sound"),
    Setting("Share drives for training", "Firehose Mode: what it uploads and when.", "Share drives for training", "firehose",
            words="firehose data upload"),
  )),
  Part("My settings", (
    Setting("Save a copy of my settings", "One copy, kept on this comma.", "Save a copy of my settings", "save settings copy",
            experimental=True, words="backup export"),
    Setting("Put my saved settings back", "Parked only. Warnings are asked again.", "Put my saved settings back", "put settings back",
            experimental=True, words="restore import"),
    Setting("Show my settings as a code", "For a phone. Nothing about you or your car is in it.", "Show my settings as a code",
            "show settings as a code", words="qr share scan"),
    Setting("Reset to defaults", "Driving and screen settings as installed.", "Reset to Defaults", "", words="factory standard"),
  )),
  Part("Power", (
    Setting("Restart or power off", "", "Reboot | Power Off", "reboot", words="reboot shut down restart power off turn off"),
    Setting("Power off", "", "", "power off"),
  )),
  Part("About", (
    Setting("Training guide", "Rules, features and limits of openpilot. Car off.", "Review Training Guide", "review training guide",
            words="help manual learn"),
    Setting("Dongle ID", "The comma's name at comma.ai.", "Dongle ID", "device ID", words="number"),
    Setting("Serial number", "", "Serial", "", words="number"),
    Setting("Terms and conditions", "", "", "terms & conditions"),
    Setting("Regulatory information", "Car off.", "Regulatory", "regulatory info", words="fcc"),
    Setting("Uninstall openpilot", "Takes the software off this comma.", "Uninstall", "uninstall openpilot", words="remove delete"),
  )),
))

DEVELOPERS = Group(DEVELOPER, "access, tests, logs", (
  Part("Access", (
    Setting("Enable SSH", "Log in to the comma with your key.", "Enable SSH", "enable SSH", "SshEnabled", words="remote terminal"),
    Setting("SSH keys", "Whose GitHub keys may log in. Only ever your own.", "SSH Keys", "ssh keys", words="github username"),
    Setting("Enable ADB", "Android Debug Bridge over USB or the network.", "Enable ADB", "enable ADB", "AdbEnabled", words="usb"),
    Setting("UI debug mode", "Shows touches and the frame rate.", "UI Debug Mode", "ui debug mode", "ShowDebugInfo", words="fps"),
  )),
  Part("Test drives", (
    Setting("Joystick debug mode", "Steer with a joystick. Closed course only.", "Joystick Debug Mode", "joystick debug mode", "JoystickDebugMode"),
    Setting("Longitudinal maneuver mode", "Scripted speed tests on a test track.", "Longitudinal Maneuver Mode", "longitudinal maneuver mode",
            "LongitudinalManeuverMode"),
    Setting("Lateral maneuver mode", "Scripted steering tests on a test track.", "Lateral Maneuver Mode", "lateral maneuver mode",
            "LateralManeuverMode"),
  )),
))

# The things people change most, first what counts with Tesla's own cruise too. In a fixed order, so that a finger learns where they are.
MOST_USED_NAMES = (
  "Lane position",
  "Lane changes on the signal alone",
  "Quick controls",
  "Screen at night",
  "Speed limit map",
  "Wi-Fi and network", "Check for updates", "Speed control with gas and brake", "Following gap",
)

GROUPS: tuple[Group, ...] = (SPEED, STEERING, WARNINGS, SCREEN, CAR, DEVICE, DEVELOPERS)
SETTINGS: tuple[Setting, ...] = tuple(s for group in GROUPS for s in group.settings)
BY_NAME = {s.name: s for s in SETTINGS}
MOST_USED_GROUP = Group(MOST_USED, "gap, lane, limits", (Part("", tuple(BY_NAME[name] for name in MOST_USED_NAMES)),))
MENU: tuple[Group, ...] = (MOST_USED_GROUP, *GROUPS)
GROUP_OF = {s.name: group for group in GROUPS for s in group.settings}
_BY_BIG = {s.big: s for s in SETTINGS if s.big}
_BY_SMALL = {s.small: s for s in SETTINGS if s.small}


def plain(title: str) -> str:
  """A title without its line breaks and without the marks that the new menus draw beside the name."""
  title = " ".join(title.split())
  for end in EXPERIMENTAL_ENDS:
    title = title.removesuffix(end)
  return title


def for_big(title: str) -> Setting | None:
  return _BY_BIG.get(plain(title))


def for_small(title: str) -> Setting | None:
  return _BY_SMALL.get(plain(title))


def search(query: str) -> list[Setting]:
  """Every word has to be somewhere. In the name counts more than in the line, and that more than in the other words."""
  words = query.lower().replace("-", " ").split()
  if not words:
    return []
  found = []
  for i, s in enumerate(SETTINGS):
    name, line = f" {s.name} ".lower().replace("-", " "), f" {s.line} ".lower()
    rest = f" {GROUP_OF[s.name].name} {s.big} {s.small} {s.words} ".lower().replace("-", " ")
    score = 0
    for word in words:
      if f" {word}" in name:
        score += 0
      elif word in name:
        score += 1
      elif f" {word}" in rest:
        score += 2
      elif word in line:
        score += 3
      elif len(word) > 3 and word in rest:
        score += 4
      else:
        break
    else:
      found.append((score, i, s))
  return [s for _, _, s in sorted(found, key=lambda f: f[:2])]
