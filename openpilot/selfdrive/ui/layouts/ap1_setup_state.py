"""Plain-language Tesla AP1 setup guide: content and state only.

No UI, car, or messaging imports, so every string and safety rule here is
unit-testable off device. The widget in ap1_setup.py only draws this.

Engagement facts below were checked against this tree, not assumed:
- openpilot engages on the rising edge of the car's cruise control
  (selfdrive/car/car_events.py, pcmEnable) and disengages when cruise is
  off (pcmDisable) or the brake is pressed (selfdrived.py, pedalPressed).
- The wheel is not an off switch. A light hold does not pause steering:
  controlsd keeps latActive regardless of steeringPressed, and the Tesla
  carcontroller only stops commanding when the EPAS hands-on level reaches 3
  (opendbc car/tesla/carcontroller.py, lat_active). That hard hands-on level
  is a user disable in openpilot and an exit in panda.
- HW1 driver choice timing comes from opendbc safety/modes/tesla_legacy.h:
  a double stalk-down within 1 s arms comma for 10 s, and every cruise start
  waits 1.5 s in which neither system steers. Downs in that window count.
- Calibration only learns above 15 mph (locationd/calibrationd.py,
  MIN_SPEED_FILTER).
- A dirty radar shows no openpilot warning in the default steering-only
  mode (selfdrived.py gates radar errors on openpilot longitudinal); a
  missing radar faults as a communication issue instead.
- Regular stalk commands stay factory. Comma is chosen only by pressing
  the cruise stalk down twice starting disengaged; panda safety arbitrates
  in opendbc tesla_legacy.h and carstate mirrors it.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
  title: str
  body: str
  button: str = "Next"


@dataclass(frozen=True)
class Snapshot:
  """What the guide is allowed to know. Read-only, no car commands."""
  started: bool = False        # car on / driving screen active
  engaged: bool = False
  car_id: str | None = None    # last recognized car, if any
  brand: str | None = None
  unrecognized: bool = False   # last drive ended with an unknown car
  speed_control_on: bool = False


# First scene: one decision, one big blue button. Nothing advanced here.
FIRST_TITLE = "Tesla AP1 setup"
FIRST_BODY = ("AP1 is Tesla's first Autopilot hardware, in Model S and X cars " +
              "from about 2014 to 2016.\n\n" +
              "This guide takes you through setup one step at a time. " +
              "Read it with the car off.")
FIRST_BUTTON = "Set up my Tesla"

STEPS = (
  Step("The safest way to start",
       "Tesla's cruise control controls your speed and openpilot only steers. " +
       "Tesla cruise still slows for the car ahead, then speeds back up to the " +
       "speed you set. That is how you should start.\n\n" +
       "Letting openpilot control speed too is an experimental extra. " +
       "It is not proven on these cars, and you do not need it today."),
  Step("First, does Tesla cruise work?",
       "Before plugging anything in, drive the car as Tesla built it. " +
       "Tesla's cruise control (the kind that slows for the car ahead) " +
       "must work, and so must Tesla's own steering.\n\n" +
       "If the car never had those features, or they were turned off " +
       "later, stop here. openpilot starts from Tesla cruise, so there " +
       "is nothing for it to start from, and no setting fixes that."),
  Step("Plug everything in",
       "Model S: mount the device in the middle of the windshield, about 4 to 5 " +
       "fingers down. Mounted higher, the mirror can block its view. Connect the " +
       "harness behind the mirror and push every plug in until it clicks.\n\n" +
       "Model X: the harness goes behind the glovebox, and this build is untested " +
       "on Model X. Parked checks only. Do not drive a Model X with it."),
  Step("Turn the car on, in Park",
       "When you turn the car on, this guide closes by itself so it can never " +
       "cover the driving screen or a warning.\n\n" +
       "Sit in the car, keep it in Park, and watch the normal screen. " +
       "Give it a minute to start up."),
  Step("Does it know your car?",
       "openpilot checks the car's electronic ID (called a fingerprint) " +
       "against the cars it knows.\n\n" +
       "If the screen says \"Car Unrecognized\" or \"Dashcam Mode\", " +
       "stop there. Do not drive with it. The last step of this guide tells " +
       "you how to report it so your car can be added."),
  Step("Two checks, still parked",
       "The front sensor (the radar, which sees the car ahead) can take a " +
       "few seconds to wake up. Clean it first: in the safest mode a dirty " +
       "one may show no warning at all. A lasting \"Communication Issue " +
       "Between Processes\" can mean it is not seen, so stop and check " +
       "the plugs.\n\n" +
       "Autosteer is Tesla's own steering. It still works the normal way. " +
       "The next steps explain how to choose Tesla or openpilot."),
  Step("Let it learn the camera",
       "Calibration means openpilot learning exactly where the camera sits. " +
       "It only learns while you drive straight above 15 mph. Slow rolling in " +
       "a parking lot will not finish it, and openpilot will not steer until it does.\n\n" +
       "\"Calibration Invalid\" means the mount must move; the numbers on that " +
       "screen say how far off it is. If you moved the mount, reset calibration " +
       "in Settings, then Device, even if it looked finished."),
  Step("Your first drive",
       "Empty, straight road. Clear lane lines. Daylight, dry, and slow. " +
       "No passengers, no kids, no curves or intersections, no cars near you.\n\n" +
       "You are still the driver. It can steer wrong the first time, so keep " +
       "your hands on the wheel and be ready to brake."),
  Step("Choosing who drives",
       "Tesla, the normal way: pull the cruise lever (the stalk) once for " +
       "Tesla cruise, or twice for Tesla's own steering. openpilot stays out.\n\n" +
       "openpilot: with cruise off, press the stalk DOWN twice within 1 second. " +
       "That chooses openpilot for the next 10 seconds, with no sign on screen. " +
       "If cruise did not start, pull the stalk once within those 10 seconds."),
  Step("Who is steering right now",
       "Each time cruise starts, neither system steers for about 1.5 seconds " +
       "while the choice is made. Do not touch the stalk in those first 2 seconds: " +
       "two quick presses down can choose openpilot.\n\n" +
       "A green border and a green MAX on this screen mean openpilot steers. " +
       "Tesla's dashboard wheel means Tesla steers. If neither, you steer."),
  Step("How to turn it off",
       "Off: press the brake, or cancel cruise. To switch, cancel first.\n\n" +
       "Holding the wheel does not pause openpilot. It keeps steering and can " +
       "push back until you turn the wheel hard. Use the brake or cancel instead.\n\n" +
       "If cruise is on and nothing steers, or this screen freezes or restarts, " +
       "brake or cancel cruise right away."),
  Step("If something is wrong",
       "Turn it off and leave it off. Any warning you do not understand, " +
       "any steering that feels wrong, or a car that is not recognized " +
       "means stop, not try again.\n\n" +
       "Note the date and time, keep the device on Wi-Fi so the drive " +
       "uploads, and report it with that drive. That recording is what " +
       "lets someone fix it or add your car.",
       button="Done"),
)

# Step index that also shows what was last seen on this device.
CAR_STEP = 4


def should_close(snapshot: Snapshot) -> bool:
  """The guide must never cover the driving screen or a warning."""
  return snapshot.started or snapshot.engaged


def last_seen_text(snapshot: Snapshot) -> str:
  if snapshot.unrecognized:
    return "Last time, this device did not recognize the car."
  if snapshot.car_id:
    if "HW1" in snapshot.car_id:
      model = "Model X" if "MODEL_X" in snapshot.car_id else "Model S"
      return f"Last time, this device saw a Tesla {model} with AP1."
    return f"Last time, this device saw: {snapshot.car_id}"
  return "This device has not seen a car yet."


def speed_control_text(snapshot: Snapshot) -> str:
  if snapshot.speed_control_on:
    return ("STOP: right now the experimental speed control is ON. Turn it off " +
            "before you drive, with the button below or in Settings, then Developer.")
  return "Right now the experimental speed control is off. Good."


TESLA_HW1_FINGERPRINTS = ("TESLA_MODEL_S_HW1", "TESLA_MODEL_X_HW1")


def show_ap1_setup_entry(car_id: str | None, brand: str | None) -> bool:
  """Settings entry: fresh device, unrecognized (mock) boot, or an AP1 car. Hidden on any other recognized car."""
  if car_id is None or brand == "mock":
    return True
  return car_id in TESLA_HW1_FINGERPRINTS


def can_turn_off_speed_control(snapshot: Snapshot) -> bool:
  """The guide may offer one tap to turn speed control OFF, only while it is on and the car is off."""
  return snapshot.speed_control_on and not should_close(snapshot)


def alpha_long_toggle_visible(has_cp: bool, alpha_available: bool, is_release: bool, currently_on: bool) -> bool:
  """Developer toggle. A leftover ON must stay visible (so it can be turned off) even before the car
  is recognized; otherwise upstream rules: shown only when the car offers it, never on release builds."""
  if is_release:
    return False
  if currently_on:
    return True
  return has_cp and alpha_available


def alpha_long_toggle_enabled(is_offroad: bool, turning_on: bool) -> bool:
  """Turning speed control OFF is always allowed. Turning it ON only while the car is off."""
  return is_offroad or not turning_on


def step_body(index: int, snapshot: Snapshot) -> str:
  body = STEPS[index].body
  if index == 0:
    return f"{body}\n\n{speed_control_text(snapshot)}"
  if index == CAR_STEP:
    return f"{body}\n\n{last_seen_text(snapshot)}"
  return body


class GuideState:
  """First scene (-1), then one step at a time. Bounded, no skipping."""

  def __init__(self):
    self.index = -1

  @property
  def on_first_scene(self) -> bool:
    return self.index < 0

  @property
  def is_last_step(self) -> bool:
    return self.index == len(STEPS) - 1

  def start(self) -> None:
    self.index = 0

  def next(self) -> bool:
    """Advance one step. Returns False when the guide is finished."""
    if self.on_first_scene:
      self.start()
      return True
    if self.is_last_step:
      return False
    self.index += 1
    return True

  def back(self) -> None:
    self.index = max(-1, self.index - 1)
