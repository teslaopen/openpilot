"""Where every setting is, and what it is called, on both commas. No drawing.

Eight groups in the driver's words. Inside a group the parts come in the order in which people need them, and what is changed
most comes first. The first page, "Most used", shows the same rows once more. The rows themselves (what they do, their limits,
their warnings) stay in the pages that build them: here they only get a name, one short line and a place.

A row without a place is shown last under "Developer", so it can never get lost, and test_settings_map.py fails until it has one.
"""
from dataclasses import dataclass

from opendbc.car.tesla.preap.nap_params import NAPParamKeys as K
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

SPEED = Group("Speed", "gap, limits, curves", (
  Part("Following", (
    Setting("Following gap", "Time to the car in front. Under 2 seconds it asks first.", "Following gap", "following gap", PARAM_FOLLOW_DISTANCE,
            asks=True, words="distance closer farther tailgate seconds"),
    Setting("Acceleration", "How eagerly it speeds up.", "Acceleration", "acceleration", PARAM_ACCEL_PROFILE, words="faster quick gentle brisk"),
    Setting("Braking feel", "How firmly it slows for traffic. Regen only.", "Braking feel", "braking feel", PARAM_DECEL_PROFILE,
            words="slow smooth firm deceleration"),
    Setting("Top speed", "Following never sets cruise above this.", "Top speed", "top speed", K.FOLLOW_MAX_SPEED, words="maximum max limit"),
    Setting("Follow the car in front", "Keeps the gap with cruise and regen. You brake to stop.", "Follow the car in front",
            "follow the car in front", K.FOLLOW_LEAD_ENABLED, words="adaptive cruise acc lead tacc"),
    Setting("Full stalk push", "What a full push of the cruise stalk does.", "Full stalk push", "full stalk push", K.STALK_PUSH, asks=True,
            words="lever 5 mph 1 mph step"),
    Setting("Initial max speed", "Your MAX when you switch it on.", "Initial Max Speed", "initial max speed", "InitialCruiseSpeedKph",
            words="start set speed"),
    Setting("Driving personality", "Only for openpilot speed control.", "Driving Personality", "driving personality", "LongitudinalPersonality",
            words="aggressive relaxed standard"),
  )),
  Part("Speed limits", (
    Setting("Speed limit assist", "Cruise follows the road's limit, never above your MAX.", "Speed limit assist", "speed limit assist",
            K.SPEED_LIMIT_ASSIST, words="sign map"),
    Setting("Speed limit offset", "Added to the road's limit.", "Speed limit offset", "speed limit offset", K.SPEED_LIMIT_OFFSET,
            needs="Speed limit assist", words="over under plus"),
    Setting("Where the limit isn't known", "Keep the last limit, or go by your MAX.", "Where the limit isn't known", "if the limit isn't known",
            K.SPEED_LIMIT_UNKNOWN, needs="Speed limit assist", words="hold held"),
    Setting("Speed limit map", "For the area around you.", "Speed limit map", "speed limit map", words="download openstreetmap"),
    Setting("Stop signs on the map", "Slows for them. You brake to stop.", "Stop signs on the map", "stop signs on the map", K.MAP_STOP_SIGNS,
            words="light traffic signal"),
  )),
  Part("Curves", (
    Setting("Curve speed", "Slows before a sharp curve, with regen only.", "Curve speed", "curve speed", K.CURVE_SPEED, words="bend turn slow"),
    Setting("Curve speed strength", "How firmly it slows for a curve.", "Curve speed strength", "curve strength", K.CURVE_SPEED_STRENGTH,
            needs="Curve speed"),
    Setting("Curve speed offset", "Faster through the curves on the map, up to +30%.", "Curve speed offset", "curve speed offset",
            K.CURVE_SPEED_OFFSET, needs="Curve speed", words="corner faster plus bend percent"),
  )),
  Part("Speed by the driving model", (
    Setting("Conditional experimental", "The driving model sets the speed, but only in the cases below.", "Conditional experimental",
            "conditional experimental", K.CONDITIONAL_EXPERIMENTAL, experimental=True, words="e2e end to end chill"),
    Setting("Experimental on curves", "While a sharp curve is ahead.", "Experimental on curves", "experimental on curves", K.COND_EXP_CURVE,
            needs="Conditional experimental"),
    Setting("Experimental with car in front", "While you follow a car.", "Experimental with car in front", "experimental with car in front",
            K.COND_EXP_LEAD, needs="Conditional experimental"),
    Setting("Experimental at stop signs/lights", "Only with a pedal box or iBooster.", "Experimental at stop signs/lights",
            "experimental at stop signs/lights", K.COND_EXP_STOP, needs="Conditional experimental", words="traffic light red"),
  )),
))

STEERING = Group("Steering", "lane, signal, turns", (
  Part("In the lane", (
    Setting("Lane position", "Where the car aims in the lane.", "Lane position", "lane position", PARAM_LANE_OFFSET_CM,
            words="left right center offset"),
    Setting("Steering stays on", "The brake ends speed control only, steering stays.", "Steering stays on", "steering stays on",
            K.STEERING_STAYS_ON, asks=True, words="always on lateral aol mads brake"),
    Setting("When you brake", "What the brake does to steering.", "When you brake", "when you brake", K.STEERING_BRAKE_BEHAVIOR,
            needs="Steering stays on", words="keep pause off"),
    Setting("Pause below", "Brake held below this speed ends steering too. For \"Pause low\".", "Pause below", "pause below",
            K.STEERING_PAUSE_SPEED, needs="Steering stays on"),
    Setting("Disengage on accelerator", "Pressing the accelerator switches openpilot off.", "Disengage on Accelerator Pedal", "",
            "DisengageOnAccelerator", words="gas pedal cancel"),
  )),
  Part("Turn signal", (
    Setting("Lane changes on the signal alone", "Changes lanes by itself. Nothing checks the blind spot.", "Lane changes on the signal alone",
            "lane change on signal alone", K.SIGNAL_LANE_CHANGE, asks=True, words="blinker nudgeless automatic"),
    Setting("Wait after the signal", "Your time to cancel before it changes lanes.", "Wait after the signal", "wait after signal",
            K.SIGNAL_LANE_CHANGE_DELAY, needs="Lane changes on the signal alone", words="delay blinker seconds"),
    Setting("Pause steering while signalling", "At low speed, for turning by hand.", "Pause steering while signalling",
            "pause steering while signalling", K.SIGNAL_PAUSE, experimental=True, asks=True, words="blinker"),
    Setting("Signalling pause below", "Steering waits below this speed.", "Signalling pause below", "signalling pause below",
            K.SIGNAL_PAUSE_SPEED, needs="Pause steering while signalling", words="blinker"),
    Setting("Steer turns", "Below 20 mph a signal means a turn. It can run wide.", "Steer turns", "steer turns", K.TURN_STEERING,
            experimental=True, asks=True, words="corner intersection blinker"),
  )),
))

WARNINGS = Group("Warnings", "alarms, chimes", (
  Part("Alarms", (
    Setting("When regen isn't enough", "The sound that tells you to brake.", "When regen isn't enough", "when regen isn't enough",
            K.REGEN_ALARM, asks=True, words="brake alarm loud volume"),
    Setting("Warn when the car isn't steering", "\"Take control\" when the wheel doesn't go where it was sent.",
            "Warn when the car isn't steering", "warn when the car isn't steering", K.STEER_CHECK, experimental=True, words="alarm fault"),
    Setting("Lane departure warnings", "When you drift over a line without signalling.", "Enable Lane Departure Warnings",
            "lane departure warnings", "IsLdwEnabled", words="ldw drift"),
  )),
  Part("Driver monitoring", (
    Setting("Driver monitoring", "On is normal. Off is for testing only.", "Driver Monitoring", "driver monitoring", "DriverMonitoringEnabled",
            asks=True, words="face camera eyes attention"),
    Setting("Ask again before turning it off", "Driver monitoring shows its safety warning once more.",
            "Ask again before turning driver monitoring off", "ask again before turning monitor off", words="driver monitoring warning"),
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
    Setting("Say what is on", "Steering, following and the real gap in one line.", "Say what is on", "say what is on", K.STATUS_LINE,
            words="status line"),
    Setting("Say why it goes slower than MAX", "Traffic, curve, limit or stop.", "Say why it goes slower than MAX",
            "say why it's slower than max", K.WHY_SLOWER, words="reason"),
    Setting("Say what a stalk pull did", "Why a double pull gave steering alone.", "Say what a stalk pull did", "say what a stalk pull did",
            K.PULL_ANSWER, words="lever engage"),
    Setting("Show your speed", "In the upper right corner. An alert comes instead of it.", "", "show your speed", K.OWN_SPEED, words="mph km/h"),
    Setting("How long you have been standing", "Minutes and seconds, after 3 seconds at a stop.", "How long you have been standing",
            "how long you've been standing", K.STANDSTILL_TIMER, words="timer standstill stop"),
    Setting("MARK key for the drive log", "One tap marks a moment in the drive log.", "MARK key for the drive log", "", K.MARK_KEY,
            words="bookmark flag"),
    Setting("Developer display", "Lead car, gaps and what blocks speed control, in words.", "Developer heads-up display (HUD)",
            "developer heads-up display (HUD)", K.DEVELOPER_HUD, words="hud debug"),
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
    Setting("The comma thinks that the car is on", "When it is parked, you can still press Check.",
            "By itself the comma only updates while the car is off.", ""),
    Setting("Check for updates", "Looks for a new version and downloads it.", "Check for updates", "check for updates", words="software version new"),
    Setting("Install update", "The comma restarts.", "Install Update", "install update", words="software"),
    Setting("Current version", "Tap for what is new in it.", "Current Version", "version", words="software release notes"),
    Setting("Update history", "The last few updates in short.", "Update history", "", words="release notes changes"),
    Setting("Branch", "Which software it downloads.", "Branch", "branch", words="software preapone"),
    Setting("Driving model files", "Were the driving models really downloaded?", "Driving model files", "driving model files",
            words="check path missing"),
  )),
  Part("Setup", (
    Setting("Pre-autopilot software flash", "Step by step: steering, pedal, following, first drive.", "Pre-autopilot software flash",
            "pre-autopilot software flash", words="guided setup epas start"),
    Setting("Reset calibration", "After you moved the comma on the windshield.", "Reset Calibration", "reset calibration",
            words="camera mount angle"),
    Setting("Cabin camera", "See what driver monitoring sees. Car off.", "Cabin Camera", "driver camera preview", words="face preview driver"),
    Setting("Extra cameras", "Can this comma use a backup or mirror camera?", "Extra cameras", "extra cameras", words="usb reverse rear"),
    Setting("Enable openpilot", "Off: only the car's own driver assistance.", "Enable openpilot", "enable openpilot", "OpenpilotEnabledToggle",
            words="on off stock"),
  )),
  Part("Wipers and lights", (
    Setting("Automatic wipers", "Wipes when the camera sees water. Not yet proven on a car.", "Automatic wipers", "automatic wipers",
            K.AUTO_WIPERS, experimental=True, words="rain"),
    Setting("Dip high beams for other cars", "Can miss a car. Not yet proven on a car.", "Dip high beams for other cars",
            "dip high beams for other cars", K.AUTO_BEAMS, experimental=True, words="headlights lights night"),
  )),
  Part("Steering software and pedal box", (
    Setting("Save steering copy (EPAS)", "Reads the power steering's software. Changes nothing.", "Save steering copy (EPAS)", "save steering copy",
            words="backup power steering"),
    Setting("Update steering software (EPAS)", "So that openpilot can turn the wheel.", "Update steering software (EPAS)", "update steering",
            words="flash power steering"),
    Setting("Put the original software back", "openpilot will no longer steer.", "Put the original software back", "undo steering",
            words="restore epas power steering"),
    Setting("Speed control with gas and brake", "Needs a pedal box or iBooster.", "openpilot Speed Control (gas + brake)",
            "speed control (gas + brake)", "AlphaLongitudinalEnabled", experimental=True, asks=True, words="longitudinal alpha aeb"),
    Setting("Emergency disable", "Switches the extra pedal box off.", "Emergency Disable", "emergency disable", words="pedal box off"),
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
    Setting("Thanks to", "", "Acknowledgments", "", words="credits"),
  )),
))

DEVELOPERS = Group(DEVELOPER, "access, signals, tests", (
  Part("Car signals", (
    Setting("Car signals while driving", "Up to six in small text on the driving screen. Listens only.", "Car signals on the driving screen",
            "car signals while driving", K.CAN_SIGNALS, words="can bus battery bms current voltage torque diagnostic"),
    Setting("Choose the car signals", "Motor, battery current, CAC, cells, isolation.", "Choose the car signals", "choose the car signals",
            needs="Car signals while driving", words="can bus battery bms cac cell isolation torque diagnostic"),
  )),
  Part("Trying out", (
    Setting("Corner steering", "Makes up for a car that turns too much or too little.", "Corner steering", "corner steering", K.CORNER_STEERING,
            experimental=True, asks=True, words="understeer oversteer wide tight curve bend ratio"),
    Setting("Stop and go", "Pulls away again after you braked to a stop. Needs a pedal box.", "Stop and go", "stop and go", K.STOP_AND_GO,
            experimental=True, asks=True, words="traffic resume standstill creep queue jam hold 0 mph"),
  )),
  Part("Access", (
    Setting("Enable SSH", "Log in to the comma with your key.", "Enable SSH", "enable SSH", "SshEnabled", words="remote terminal"),
    Setting("SSH keys", "Whose GitHub keys may log in. Only ever your own.", "SSH Keys", "ssh keys", words="github username"),
    Setting("Enable ADB", "Android Debug Bridge over USB or the network.", "Enable ADB", "enable ADB", "AdbEnabled", words="usb"),
    Setting("UI debug mode", "Shows touches and the frame rate.", "UI Debug Mode", "ui debug mode", "ShowDebugInfo", words="fps"),
  )),
  Part("Test drives", (
    Setting("Speed tests and tuning", "Short drives that measure how cruise answers.", "Speed tests and tuning", "speed tests and tuning",
            words="tune measure"),
    Setting("Joystick debug mode", "Steer with a joystick. Closed course only.", "Joystick Debug Mode", "joystick debug mode", "JoystickDebugMode"),
    Setting("Longitudinal maneuver mode", "Scripted speed tests on a test track.", "Longitudinal Maneuver Mode", "longitudinal maneuver mode",
            "LongitudinalManeuverMode"),
    Setting("Lateral maneuver mode", "Scripted steering tests on a test track.", "Lateral Maneuver Mode", "lateral maneuver mode",
            "LateralManeuverMode"),
  )),
  Part("Brake recordings, listen only", (
    Setting("ABS brake-signal test, 1-5 mph", "In stages, starting parked.", "ABS brake-signal sniff test (1-5 mph)", "abs sniff test 1-5 mph"),
    Setting("Disc wipe log, wet highway", "At steady speed with the wipers on.", "Disc wipe passive log (wet highway)", "disc wipe log wet highway"),
    Setting("Hill hold test", "On a private slope.", "Hill hold event test", "hill hold test"),
    Setting("Traction control test", "On a closed, slippery surface.", "Traction control event test (sloppy surface)",
            "traction test sloppy surface"),
    Setting("Diagnostic bleed log", "While a service tool runs the bleed.", "Diagnostic bleed sniff (passive only)", "bleed sniff passive only"),
    Setting("True ABS stop test", "Optional. Closed area only.", "True ABS stop test (optional)", "true abs stop optional"),
  )),
))

# The ten things people change most: what drivers of three forks ask to have at hand (docs/tesla-open/MENUS.md).
# In a fixed order, so that a finger learns where they are.
MOST_USED_NAMES = (
  "Following gap", "Acceleration", "Braking feel", "Lane position", "Speed limit assist", "Speed limit offset",
  "Lane changes on the signal alone", "Driver monitoring", "Screen at night", "Check for updates",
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
