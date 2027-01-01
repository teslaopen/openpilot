"""What the settings pages of both commas say about the options of common/options.py."""
from openpilot.common.options import DEFAULTS, OptionKeys as K
from openpilot.selfdrive.ui.lib.settings_backup import COPY_FILE

RESET_WARNING = "Every option that Tesla Open adds goes back to how it was installed. This can't be undone."


def default_of(params):
  """key -> the value a new installation has."""
  return lambda key: DEFAULTS[key] if key in DEFAULTS else params.get_default_value(key)


NEW_MENUS = " ".join((
  "On by default. All settings in eight groups, with the ones that people change most on the first page and a search.",
  "Off: the old settings pages. The settings themselves are the same in both, and so are their warnings.",
))


MAVERICK = " ".join((
  "Off by default, for a comma that says it doesn't recognize the car. The truck is normally recognized by its VIN, which comes over the",
  "OBD port: plug in the comma power first. Counts from the truck's next start. If the camera's messages are not a 2025-26 Ford's,",
  "the comma still only records.",
))
MAVERICK_WARNING = "Only in a 2025-26 Ford Maverick."
MAVERICK_WARNING_WHY = "The comma takes your word for it, and switch it off before you move the comma to another car."


# Both screens show the warning, and the switch goes on only once the driver has accepted it. Signal, then a push on the
# wheel, always works
LANE_CHANGE_WARNING = "You will crash if you do not ensure a clear lane."
LANE_CHANGE_WARNING_WHY = "Check your blind spot yourself."
LANE_CHANGE = " ".join((
  "Off: signal, then push the wheel gently toward the lane. On: above 20 mph the car also changes lanes by itself after you signal,",
  "even for an exit or a turn. A push on the wheel starts it sooner. Where the camera sees the edge of the road right beside you,",
  "it waits for that push. Check your blind spot yourself: Ford's own warning (BLIS) holds a change back, but only if your truck has it.",
))
LANE_CHANGE_DELAY = " ".join((
  "How long the signal is on before the car changes lanes by itself. Turn the signal off within that time to cancel.",
  "At 0 there is no time to cancel. The truck most likely reports the lever and not the lights, so a light tap is over before the wait is:",
  "use the full lever.",
))


def lane_change_delay_label(tenths: int) -> str:
  return f"{tenths / 10:.1f} s"


STEER_CHECK = " ".join((
  "Off by default. The car's steering can stop obeying without telling the comma, and then nothing warns you. With this on,",
  "\"Take control immediately\" comes when the wheel stays away from where it was sent for about a second while you don't hold it.",
  "It can be wrong: say so if it comes while the car steers well.",
))


SPEED_LIMIT = " ".join((
  "Off by default. The LIMIT box on the driving screen shows the road's limit. Nothing follows it: Ford's cruise keeps the speed that",
  "you set. The limits come from a free map kept on the comma, so it needs no internet while driving.",
  "The map can be wrong or out of date, and it doesn't know school zones, road works or signs that change.",
))
SPEED_LIMIT_OFFSET = "Added to the road's speed limit. Never above your MAX."
SPEED_LIMIT_UNKNOWN_LABELS = ["Hold last limit", "Go to my MAX"]
SPEED_LIMIT_UNKNOWN = " ".join((
  "Hold last limit: the car keeps the last limit until the map knows one again, and never speeds up by itself. The LIMIT box says HELD.",
  "To go by MAX, switch the assist off. Go to my MAX: the car climbs back up to your MAX, also on a small street the map has no limit for.",
))
SPEED_LIMIT_MAP = " ".join((
  "The speed limits around you, in small parts. They come by themselves once Speed limit assist is on, also while driving, over Wi-Fi",
  "or your phone's hotspot. Around a big city that is up to 10 MB, elsewhere mostly under 2 MB, and a little more as you drive on.",
  "Outside the US, or if the small parts can't be reached, it gets the whole state while parked: 20 MB to 1.2 GB, on Wi-Fi by itself,",
  "over a hotspot after your tap. Map data: OpenStreetMap contributors (openstreetmap.org/copyright), extracts by Geofabrik.",
))
SPEED_LIMIT_OFFSETS = (-10, 15)  # mph


def speed_limit_offset_label(mph: int, is_metric: bool) -> str:
  return f"{round(mph * 1.609344):+d} km/h" if is_metric else f"{mph:+d} mph"


WHY_SLOWER = " ".join((
  "Off by default. Under MAX, while openpilot controls the speed: \"traffic\", \"curve\", \"limit\" or \"stop\", whichever holds the car",
  "back. Text only, the speed stays the same. It can't tell you what Ford's own cruise is doing.",
))


LEAD_DEPARTED = " ".join((
  "Off by default. When you stand behind a car while openpilot steers, a soft chime and \"Car Ahead Moved\" tell you",
  "that it drove off. Your car does nothing by itself: look, then go. It can be late or stay silent.",
))
GREEN_LIGHT = " ".join((
  "Off by default. When you stand still while openpilot steers and the driving model no longer expects to wait, a soft",
  "chime and \"Check The Light\" ask you to look. It does not see the color of the light and it can be wrong.",
  "Your car does nothing by itself.",
))
ROUTINE_VOLUME = "Only the sound when you engage and the two chimes above. Every other sound, like the one for steering off, keeps its volume."


QUICK_CONTROLS = " ".join((
  "Off by default. One-tap keys on the right side while driving: colors, sounds, speed limits and more. They change the same",
  "settings as here, and what needs a safety warning asks for it first.",
))


STATUS_LINE = " ".join((
  "Off by default. One line on the driving screen: is it steering, is the cruise on, and the real gap to the car ahead.",
  "The real gap may be up to a second more or less. Text only.",
))


MARK_KEY = " ".join((
  "Off by default. A key in the lower right corner of the driving screen. When the car does something odd, tap it once: the moment",
  "is marked in the drive log and that part of the log is kept. The flag in the side bar does the same with two taps.",
))
STANDSTILL_TIMER = "Off by default. After 3 seconds at a stop, minutes and seconds take the place of the 0. A display only."


NEW_LOOK = " ".join((
  "Off by default. The road in the middle. Left: your speed and MAX. Right: the quick controls, the car ahead and",
  "whether steering and cruise are on. Warnings look the same as before.",
))


SCREEN_COLORS = " ".join((
  "Calm: the path, lines, buttons and numbers on the driving screen are softer, more so at night, so you see more of the camera",
  "picture. The buttons fade after 5 seconds without a touch, a tap still works at once. Bright: the strong colors from before.",
  "Warnings that need you always come at full strength.",
))
NIGHT_DIM = " ".join((
  "Makes the driving screen darker than normal when it is dark outside. While an alert shows, it is as bright as normal.",
  "Daylight does not change.",
))
THEME = " ".join((
  "Only the path on the driving screen changes. The normal path turns from green to red as the car slows, a fixed color hides that.",
  "Rainbow path wins over this.",
))
RAINBOW = " ".join((
  "Display only: the path on the driving screen becomes a fixed rainbow instead of green. It changes nothing about steering or speed,",
  "and every warning keeps its normal color. The normal path turns from green to red as the car slows, and the rainbow hides that.",
))


DEVELOPER_HUD = " ".join((
  "Off by default. In the upper right corner of the driving screen: steering, cruise, the car ahead and what is wrong, in words.",
  "For finding faults. Text only.",
))


NAVIGATION = " ".join((
  "Off by default. Directions on the driving screen to a place you set from a phone. Only a display: the car doesn't follow the route.",
  "Without comma prime, OpenStreetMap's public servers find the route and see where the car is and where it's going.",
))
PHONE_PAGE = " ".join((
  "Off by default. A phone on the same Wi-Fi or hotspot can set or end the destination and see the next turn, nothing else.",
  "Each phone is connected once, with a code shown here. Off forgets every phone.",
))


MODEL_FILES = "Shows whether the driving models were really downloaded to this comma. If not, it starts but never shows a path."


SAVE_COPY = " ".join((
  "Saves one copy of your settings on this comma, so a reset or a bad experiment can be undone. What you chose behind a safety",
  "warning, driver monitoring and calibration are never copied: you accept warnings again in person.",
  "Saving changes nothing about how the car drives.",
))
PUT_BACK = " ".join((
  "Parked only. Puts the saved settings back, also experimental ones that were on when you saved. It can't switch on what stands",
  "behind a safety warning. Check every option afterwards before driving.",
))
SHOW_CODE = " ".join((
  "Everything you changed, as a code to photograph or scan with a phone. It holds settings and nothing about you, your car or your",
  f"drives. To use it on another comma, save the text as {COPY_FILE} beside the drives there, then put it back.",
))
CODE_PAGE_LINES = (
  "Scan this with a phone, or take a photo of it. The text holds every setting you changed.",
  "Not in it: driver monitoring, calibration, and options with a safety warning. Those are chosen again in person.",
)


RESET_KEYS = tuple(k for k in DEFAULTS if k != K.NEW_MENUS)  # the page the driver is on stays
