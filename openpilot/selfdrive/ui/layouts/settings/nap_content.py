"""Shared NAP settings content.

Constants and user-facing text used by the NAP settings panels. Both UI trees
import from here so the safety-critical instruction strings (EPAS flash,
calibration, restore) have a single source.
"""
from opendbc.car.tesla.preap import nap_params
from opendbc.car.tesla.preap.nap_params import REGEN_ALARM_LOW, REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_NO_SOUND, STALK_PUSH_OFF, STALK_PUSH_ONE


# The step-by-step pages that lead up to the EPAS flash, then the pedal, following
# and first drive. Named for the flash, so nobody takes it for setting up the comma.
SETUP_NAME = "Pre-autopilot software flash"

# Preset values for float/int params exposed as multiple-button selectors.
BRAKE_FACTOR_PRESETS = [0.5, 1.0, 1.5, 2.0]
PEDAL_CAN_BUS_VALUES = [0, 2]

# Radar lateral offset bounds (meters). Added to radar yRel in
# radar_interface.py. Negative = shift toward left; positive = toward right.
# ~0.27 is typical for the 3D-printed factory-location mount.
RADAR_OFFSET_MIN = -2.0
RADAR_OFFSET_MAX = 2.0


CALIBRATE_PEDAL_INSTRUCTIONS = """\
Teach the comma pedal

This teaches the comma how far your gas pedal moves, so it can
control speed smoothly. Only do this if you installed the extra
comma pedal box.

BEFORE YOU START:
  1. Car on
  2. Shift to NEUTRAL
  3. Keep your foot on the brake
  4. Do NOT press the gas pedal

It will measure the pedal, check the numbers make sense, and
save them.

Press START when ready."""


CALIBRATE_RADAR_INSTRUCTIONS = """\
NAP Radar Calibrator

This script displays filtered radar points to help align the Bosch radar.

PRECONDITIONS:
  1. Vehicle must be safely parked
  2. Radar must be properly mounted and connected
  3. Place a calibration target 3-10m ahead, centered on the vehicle axis

The calibration display will show:
  - Radar points within 2.5-14.5m ahead
  - Lateral offset from center
  - Adjust radar aim until target shows ~0.0m lateral

Press START when ready to begin."""


TEST_RADAR_INSTRUCTIONS = """\
NAP Radar Test

This script displays live radar data for testing and verification.

The test will show:
  - All detected radar points
  - Distance and relative velocity
  - Track status and confidence

This is useful for:
  - Verifying radar installation
  - Checking radar alignment
  - Debugging radar issues

Press START to begin the radar test."""


FLASH_EPAS_INSTRUCTIONS = """\
Update the steering software

EPAS is your car's electric power steering - the motor that
helps turn the wheel. As built, it will not take steering
requests from openpilot.

WHAT THIS DOES:
  1. Reads the steering software in your car right now
  2. Saves a copy of the original and checks the copy is good
  3. Changes the software so openpilot can ask the wheel to turn
  4. Reads it back to prove the change landed correctly
You can undo this later with "Put the original software back".

KEEP THE CAR ON, IN PARK, FOOT ON THE BRAKE:
  - Key fob inside the car
  - Do not drive, shift, turn the car off, or unplug anything
    until it says it is finished
  - The small 12-volt battery must be healthy and charged.
    Do not start if the car has been sitting cold and weak.

THE RISK, PLAINLY:
  - This changes software inside your steering, not just the comma
  - Losing power partway through can leave the steering not
    working until someone who knows this system fixes it
  - It may void warranties

It checks the car again before changing anything, and stops if
anything is wrong. Press START only if you accept the risk above."""


BACKUP_EPAS_INSTRUCTIONS = """\
Save a copy of the steering software

EPAS is your car's electric power steering - the motor that
helps turn the wheel.

This step only reads that software and saves a copy on the
comma. It changes nothing in your car. The copy is what lets
you put the original software back later.

KEEP THE CAR ON, IN PARK, FOOT ON THE BRAKE:
  - Key fob inside the car
  - Do not drive or turn the car off until it finishes
  - The steering only answers while the car is on

Press START to save the copy."""


RESTORE_EPAS_INSTRUCTIONS = """\
Put the original steering software back

EPAS is your car's electric power steering. This undoes the
openpilot steering change and puts the original software back.
Openpilot will no longer
be able to turn the wheel.

KEEP THE CAR ON, IN PARK, FOOT ON THE BRAKE:
  - Key fob inside the car
  - Do not drive, shift, turn the car off, or unplug anything
    until it says it is finished
  - The small 12-volt battery must be healthy and charged

It reads your car first and stops if the software is not one it
knows. This may take several minutes. Losing power partway
through can leave the steering not working until someone who
knows this system fixes it.

Press START only if you accept that risk."""


ACKNOWLEDGMENTS_INTRO = "Special thanks to the following members. This project wouldn't be possible without you:"

ACKNOWLEDGMENTS_NAMES = [
  "Boggyver and the Tinkla Project",
  "Lukas Loetkolben",
  "Johnmr1",
  "SeriouslySerious",
  "Pod042",
  "1FrostlySlime",
]


def acknowledgments_html() -> str:
  """Render the acknowledgments block as HTML for HtmlRenderer."""
  names_html = "<br>".join(f"<b>{n}</b>" for n in ACKNOWLEDGMENTS_NAMES)
  return f"<p>{ACKNOWLEDGMENTS_INTRO}</p><p>{names_html}</p>"


def acknowledgments_text() -> str:
  """Render the acknowledgments block as plain text."""
  bullets = "\n".join(f"  {n}" for n in ACKNOWLEDGMENTS_NAMES)
  return f"{ACKNOWLEDGMENTS_INTRO}\n\n{bullets}"


def find_preset_index(presets: list, value, default: int = 0) -> int:
  """Find the closest matching preset index for a given value."""
  try:
    return presets.index(value)
  except ValueError:
    return min(range(len(presets)), key=lambda i: abs(presets[i] - value))

# Lane changes on the turn signal alone (pre-AP). Both screens show the warning, and
# the switch only goes on once the driver has accepted it. Signal, then a push on the
# wheel, always works.
LANE_CHANGE_WARNING = "You will crash if you do not ensure a clear lane."
LANE_CHANGE_WARNING_WHY = "Nothing checks your blind spot."
LANE_CHANGE_DESCRIPTION = " ".join((
  "Off: signal, then push the wheel gently toward the lane. On: at any speed the car also changes lanes by itself",
  "after you signal, even for an exit or a turn. A push on the wheel starts it sooner. Where the camera sees the edge of the road",
  "right beside you, it waits for that push. Nothing checks your blind spot.",
))
LANE_CHANGE_DELAY_DESCRIPTION = " ".join((
  "How long the signal is on before the car changes lanes by itself. Turn the signal off within that time to cancel.",
  "At 0 there is no time to cancel. Light taps flash three times, about 2 seconds: for a longer wait, use the full lever.",
))


def lane_change_delay_label(tenths: int) -> str:
  return f"{tenths / 10:.1f} s"


# Turns steered by the car (pre-AP, turn_helper.py). Experimental, with its own warning.
TURN_WARNING = "Experimental: it can run wide or go straight."
TURN_WARNING_WHY = "It never checks for cars, people or lights."
TURN_DESCRIPTION = " ".join((
  "Experimental. Below 20 mph the turn signal then means a turn, not a lane change. Signal, then push the wheel gently toward",
  "the turn while the car is moving. It never starts from a stop. It can run wide or go straight, and it never checks for cars,",
  "people or lights. Push the wheel or press the brake and you are steering at once. You control the speed.",
))


# Wipers and high beams from the road camera (pre-AP). Off until switched on.
AUTO_WIPERS_DESCRIPTION = " ".join((
  "In Drive, the comma wipes once when it sees enough water on the glass, the same as a tap on the wiper button.",
  "It can be late in drizzle, in very heavy rain and at night: wipe once yourself and it keeps going.",
  "The wiper switch always works. New: not yet proven on a car. Starts the next time you turn the car on.",
))
AUTO_BEAMS_DESCRIPTION = " ".join((
  "At night, push the lever away for high beams as usual. The comma then asks the car for low beams while it sees headlights,",
  "tail lights or a car in front, and below 20 mph. It never turns high beams on with the lever at low.",
  "It can miss a car: stay ready to pull the lever. If the high beams stay on, a message says so. New: not yet proven on a car. Starts the next time you turn the car on.",
))


# "Steering stays on" (always-on lateral). On by default: the brake drops
# speed control and steering stays, subject to the brake behaviour choice
# below it. Off: the brake turns steering and speed control off. Switching
# it back on shows its warning.
# Service commands through the comma (parked diagnostics, toolbox_commands.py).
# Owner-directed 2026-12-29: unblock the diagnostic addresses after this warning.
DIAGNOSTIC_WARNING = "Service commands can clear latched fault limits, including the battery charge limit (BMS_u029)."
DIAGNOSTIC_WARNING_WHY = ("Clearing without repairing the cause re-latches and can hide a weak battery group; "
                          "charging hard after a clear can overheat it. Parked only: the safety board blocks "
                          "these frames unless the gear is Park, the car is stopped and driving control is off. "
                          "To stop: turn this setting off. The stalk does nothing here. "
                          "Starts the next time you turn the car on.")
DIAGNOSTIC_DESCRIPTION = " ".join((
  "Experimental, off by default. Lets the Service commands page (Settings, Developer) send parked diagnostic",
  "requests to the battery and steering units: open a session, read fault codes, clear fault codes.",
  "Each command still needs its own confirmation, parked, gear in Park. Routines and the BMS_u029 clear",
  "cannot send until their exact bytes are proven by capturing a real Toolbox clear.",
  "The safety board learns this setting the next time you turn the car on. Turning it off stops sends at once.",
))


STEERING_STAYS_ON_WARNING = "The brake will not turn steering off."
STEERING_STAYS_ON_WARNING_WHY = "The stalk or firm steering turns it off."
STEERING_STAYS_ON_DESCRIPTION = " ".join((
  "On is normal: pressing the brake drops speed control only and steering stays on.",
  "Off: pressing the brake turns steering and speed control off.",
  "The brake behaviour below chooses keep steering, pause steering below a speed, or brake turns steering off anyway.",
  "Push the stalk away or steer firmly to turn steering off at any time. You are always responsible for braking.",
))
STEERING_BRAKE_BEHAVIOR_DESCRIPTION = " ".join((
  "Only counts while Steering stays on is on. Keep steering: brake drops speed control, steering stays at any speed.",
  "Pause low: brake above the pause speed keeps steering; brake held at or below the pause speed turns steering off too.",
  "Brake off: brake turns steering and speed control off, same as Steering stays on being off.",
))
STEERING_BRAKE_BEHAVIOR_LABELS = ["Keep steering", "Pause low", "Brake off"]
# In the order of the REGEN_ALARM_* values. The comma 4 has room for more words
REGEN_ALARM_LABELS = ["Loudest", "Low first", "Low only", "No sound"]
REGEN_ALARM_LABELS_MICI = ["loudest", "low, then loudest", "low sound only", "no sound"]
# What the driver gives up with each softer choice, shown with REGEN_ALARM_WARNING_WHY before it counts.
# Two lines and one line on a comma 4
REGEN_ALARM_WARNINGS = {
  REGEN_ALARM_LOW_THEN_LOUD: "The loud alarm comes later. You lose time to brake.",
  REGEN_ALARM_LOW: "No loud alarm. It's easy to miss a soft beep.",
  REGEN_ALARM_NO_SOUND: "You hear nothing. Look away and you can crash.",
}
REGEN_ALARM_WARNING_WHY = "This car can't brake by itself. You must."
REGEN_ALARM_DESCRIPTION = " ".join((
  "When regen can't stop the car in time, a red banner tells you to brake. The banner is the same with every choice, this picks what you hear.",
  "Loudest: a low beep at Get Ready To Brake, and the loudest sound as soon as it says Brake Now. The other three are softer and ask you to accept a safety warning first.",
  "Low first: a low beep at Brake Now too, and the loudest sound half a second later.",
  "Low only: low beeps, never the loud sound.",
  "No sound: you hear nothing. If you are not looking at the screen, you miss the warning.",
  "Other alerts keep their sounds.",
))
# Following closer than 2 s. The numbers are simulated: a car ahead at the same speed brakes with 7 m/s2, this one keeps its
# speed or slows by regen, then the driver brakes as hard. Seconds until that brake has to be on, by the chosen gap
SHORT_GAP_BRAKE_IN = {1.8: 1.6, 1.5: 1.3, 1.2: 1.0, 1.0: 0.8, 0.7: 0.5}
SHORT_GAP_MPH = 65
SHORT_GAP_WARNING = "Regen and the alarm won't save you."
SHORT_GAP_WARNING_WHY = "0.7 s at 65 mph: 67 ft, 0.5 s to brake."


def gap_feet(seconds: float, mph: float = SHORT_GAP_MPH) -> int:
  return round(seconds * mph * 5280 / 3600)


def gap_distance_label(seconds: float, metric: bool) -> str:
  return f"{round(seconds * 100 / 3.6)} m at 100 km/h" if metric else f"{gap_feet(seconds)} feet at {SHORT_GAP_MPH} mph"


# For the 3X's settings page, all of it in view above its buttons
_IN = [f"{seconds:.1f} s gap ({gap_feet(seconds)} ft): {left:.1f} s" for seconds, left in SHORT_GAP_BRAKE_IN.items()]
SHORT_GAP_WARNING_LONG = "<br>".join((
  f"This car can't brake by itself. If the car ahead brakes hard at {SHORT_GAP_MPH} mph, your foot must be on the brake within:",
  ",  ".join(_IN[:3]),
  ",  ".join(_IN[3:]),
  "Don't wait for the alarm. At 1.2 s or less you can hit a car that only slows down. The gap can dip 0.15 s lower. Simulated, not measured.",
))
FOLLOWING_GAP_DESCRIPTION = " ".join((
  "Time gap to the car in front while following. The car holds it with single 1 mph steps,",
  "about a quarter second either way. Under 2 seconds only after you accept a safety warning.",
  "Following only has regen, so you still brake to stop, and it ends below about 18 mph.",
))
SIGNAL_PAUSE_WARNING = "The car will not steer while you signal."
SIGNAL_PAUSE_WARNING_WHY = "Only at low speed. Hands on the wheel."
SIGNAL_PAUSE_DESCRIPTION = " ".join((
  "Off by default. For turning by hand: while the turn signal is on at low speed, the car does not steer and the screen says so.",
  "Cruise stays as it is. Steering returns about a second after the signal is off and the wheel is straight.",
  "Hazard lights do not count. No effect while Steer turns is on.",
))
SIGNAL_PAUSE_SPEED_DESCRIPTION = "Steering waits while you signal below this speed."
# What a full push of the cruise stalk can do: the name, a few words, and for an experimental choice what its
# warning says. The warning has two lines on a comma 4, STALK_PUSH_WARNING_WHY one. In the order of the lists.
STALK_PUSH_TEXT = {
  STALK_PUSH_ONE: ("Only 1 mph", "like a small click", ""),
  # slow and go
  nap_params.STALK_PUSH_HELD: ("Short or held", "down slows, up goes to MAX", "Experimental. Held down, it slows until you let go."),
  # by speed
  nap_params.STALK_PUSH_FAST: ("By speed", "the same at once, above 35 mph only", "Experimental. Above 35 mph a push slows at once."),
  # match traffic
  nap_params.STALK_PUSH_MATCH: ("Match traffic", "down holds this speed, up ends it", "Experimental. A push up speeds up to your old MAX."),
  # calm traffic
  nap_params.STALK_PUSH_CALM: ("Calm traffic", "35 mph at most, down on, up off", "Experimental. A push down slows you to 35 mph."),
  # gap
  nap_params.STALK_PUSH_GAP: ("Following gap", "up is closer, down is farther", "Experimental. A push up takes you closer to a car."),
  # ramp
  nap_params.STALK_PUSH_RAMP: ("Hold to ramp", "MAX moves until you let go", "Experimental. Held up, your MAX climbs fast."),
  # pass
  nap_params.STALK_PUSH_PASS: ("Pass and return", "faster while held up", "Experimental. Held up, it goes faster than your MAX."),
  STALK_PUSH_OFF: ("Car's own 5", "every full push jumps by 5", ""),
}
STALK_PUSH_WARNING_WHY = "Never tried on a car. Be ready to brake."
STALK_PUSH_DESCRIPTION = " ".join((
  "What a full push of the cruise stalk does while following. Counts from the next time the car is turned on.",
  "The car itself always jumps to the next 5 first. The comma takes that back within about two seconds.",
  "Small clicks are the same with every choice: held, they keep counting, about three steps a second, until you let go. With the car's own 5 they count once.",
  "All but the first and the last are experimental and ask for a warning.",
  # slow and go
  "Short or held: a short push is 1 mph. Held down, the car slows with full regen until you let go, then keeps that speed. Held up, it goes back to your MAX.",
  # by speed
  "By speed: the same without waiting, above 35 mph. Below that a push is 1 mph.",
  # match traffic
  "Match traffic: a push down makes the speed you have your MAX. A push up brings the earlier MAX back.",
  # calm traffic
  "Calm traffic: a push down means 35 mph at most, one step more distance and gentle starts, until a push up or Park. TRAFFIC of the quick controls goes off.",
  # gap
  "Following gap: a push up is one step closer, a push down one step farther. The screen shows it.",
  # ramp
  "Hold to ramp: held, MAX moves 1 mph at a time, slowly, then faster. The car follows once you let go.",
  # pass
  "Pass and return: held up, the car speeds up by its own 5 until you let go, then goes back. Held down, it slows as with Short or held.",
))


def stalk_push_warning(choice: int) -> str:
  return STALK_PUSH_TEXT[choice][2]


STEERING_PAUSE_SPEED_DESCRIPTION = "Only counts for Pause low. Brake held at or below this speed turns steering off too."


def steering_pause_speed_label(mph: int, is_metric: bool) -> str:
  return f"{round(mph * 1.609344)} km/h" if is_metric else f"{mph} mph"


# Curve speed / speed limit assist / conditional experimental.
# All off by default, never above the driver's set maximum. Stalk
# following slows with cruise taps and regen only: it cannot use the
# friction brakes, stop, or hold the car, and the wording says so.
CURVE_SPEED_DESCRIPTION = " ".join((
  "Off by default. On: when the camera model sees a sharp curve ahead, speed control asks to slow before it.",
  "While Speed limit assist is on it also goes by the shape of the road on the map, so it sees a corner that the camera can't see yet.",
  "On this car that means cruise taps down and regen only - it cannot use the brakes, so you still brake for tight turns.",
  "Never speeds the car up and never goes above your set maximum.",
))
CURVE_STRENGTH_LABELS = ["Gentle", "Standard", "Firm"]
CURVE_STRENGTH_DESCRIPTION = "How firmly Curve speed asks to slow for a sharp curve. Only counts while Curve speed is on."
CURVE_OFFSET_DESCRIPTION = " ".join((
  "Added to the speed for a curve on the map, as a share of it: +10% makes 25 mph 27 and 45 mph 50. Only counts while Curve speed and Speed limit assist are on.",
  "openpilot's steering ends at +10% with Standard, and at +0% with Gentle, on a flat road. Past that the car can run wide, and you steer. A banked curve holds more.",
  "It counts up to +20% with Standard, +10% with Gentle and +30% with Firm. The camera still slows the car where a curve gets too fast.",
))
SPEED_LIMIT_DESCRIPTION = " ".join((
  "Off by default. On: cruise follows the speed limit of the road, plus your offset, down and back up. Never above your set maximum.",
  "The limits come from a free map kept on the comma, so it needs no route and no internet while driving.",
  "The map can be wrong or out of date, and it doesn't know school zones, road works or signs that change.",
  "On this car slowing is cruise taps and regen only - it cannot use the brakes. It slows before a lower limit, to be at the new speed at the sign, as far as regen can.",
  "On the comma 3X a tap on the LIMIT box on the driving screen switches this on. While it is on, a tap opens a panel to correct a wrong limit or switch it off.",
  "On the comma 4 the quick controls have a row to correct the limit. Your limits stay on the comma and outlast new maps.",
))
SPEED_LIMIT_OFFSET_DESCRIPTION = "Added to the road's speed limit. Never above your set maximum."
SPEED_LIMIT_UNKNOWN_LABELS = ["Hold last limit", "Go to my MAX"]
SPEED_LIMIT_UNKNOWN_DESCRIPTION = " ".join((
  "Hold last limit: cruise keeps the last limit until the map knows one again, and never speeds up by itself.",
  "Want another speed? Tap the stalk up or down, or press the accelerator to the speed you want and let go: it holds that. To go by MAX, switch the assist off.",
  "The LIMIT box on the comma 3X turns blue and says HELD.",
  "Go to my MAX: cruise climbs back up to your set maximum, also on a small street the map has no limit for.",
))
SPEED_LIMIT_MAP_DESCRIPTION = " ".join((
  "The speed limits around you, in small parts. They come by themselves once Speed limit assist is on, also while driving, over Wi-Fi or your phone's hotspot.",
  "Around a big city that is up to 10 MB, elsewhere mostly under 2 MB, and a little more as you drive on.",
  "Outside the US, or if the small parts can't be reached, it gets the whole state while parked: 20 MB to 1.2 GB, on Wi-Fi by itself, over a hotspot after your tap.",
  "Map data: OpenStreetMap contributors (openstreetmap.org/copyright), extracts by Geofabrik.",
))
MAP_STOP_SIGNS_DESCRIPTION = " ".join((
  "Off by default. On: cruise slows for the stop signs on the map, down to about 18 mph at the sign, also where the camera hasn't seen it. You brake to stop.",
  "If the camera hasn't seen the sign shortly before it, the comma says so with a chime.",
  "The map can miss a sign or have one that is gone. Then the car is slow there for a moment, or drives on as without this. Press the accelerator to go over a sign that isn't there.",
  "It knows where traffic lights are, but not their color: the car doesn't slow for a light on the map, only for one that the camera sees.",
  "Works with Speed limit assist on or off, and gets the same map by itself, over Wi-Fi or your phone's hotspot. In the US only.",
))
CONDITIONAL_EXPERIMENTAL_DESCRIPTION = " ".join((
  "Off by default. On: normal calm speed control, except the experimental model speed behaviour switches on only for the triggers you choose below, then back to calm.",
  "Never above your set maximum.",
  "Stop sign/light trigger only counts with a pedal box or iBooster (real brake control).",
  "With the stock vacuum brake booster there is no stopping promise: following slows with regen only and you brake to stop.",
))
COND_EXP_CURVE_DESCRIPTION = "Experimental speed behaviour while a sharp curve is ahead. Only counts while Conditional experimental is on."
COND_EXP_LEAD_DESCRIPTION = "Experimental speed behaviour while a car is in front. Only counts while Conditional experimental is on."
COND_EXP_STOP_DESCRIPTION = " ".join((
  "Experimental speed behaviour for a stop sign or light ahead. Only counts while Conditional experimental is on,",
  "and only with a pedal box or iBooster. Stock vacuum booster: no effect, you brake to stop.",
))


def speed_limit_offset_label(mph: int, is_metric: bool) -> str:
  return f"{round(mph * 1.609344):+d} km/h" if is_metric else f"{mph:+d} mph"
