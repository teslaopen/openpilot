"""Plain-language Tesla AP1 setup guide: content and state only.

No UI, car, or messaging imports, so every string and safety rule here is
unit-testable off device. The widget in ap1_setup.py only draws this.

Engagement facts below were checked against this tree, not assumed:
- openpilot engages on the rising edge of the car's cruise control
  (selfdrive/car/car_events.py, pcmEnable) and disengages when cruise is
  off (pcmDisable) or the brake is pressed (selfdrived.py, pedalPressed).
- The wheel has two tiers, neither a reliable off switch: a light hold is
  an override (steeringPressed, OVERRIDE_LATERAL in selfdrived/events.py)
  and steering can come back, but a hard hands-on level is a user disable
  in openpilot and an exit in panda, off until cruise is engaged again.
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
       "By default, Tesla's cruise control controls your speed and openpilot " +
       "only steers. Tesla cruise still slows for the car ahead, then speeds " +
       "back up to the speed you set. That is how you should start.\n\n" +
       "Letting openpilot control speed too is an experimental extra. " +
       "It is off, it is not proven on these cars, and you do not need it today."),
  Step("First, does Tesla cruise work?",
       "Before plugging anything in, drive the car as Tesla built it. " +
       "Tesla's cruise control — the kind that slows for the car ahead — " +
       "must work, and so must Tesla's own steering.\n\n" +
       "If the car never had those features, or they were turned off " +
       "later, stop here. openpilot starts from Tesla cruise, so there " +
       "is nothing for it to start from, and no setting fixes that."),
  Step("Plug everything in",
       "Mount the device high in the middle of the windshield, where it can " +
       "see the road clearly.\n\n" +
       "Connect the harness behind the mirror and the cable to the device. " +
       "Push every plug in until it clicks. A loose plug is the most common " +
       "reason a car is not seen at all."),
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
       "It happens by itself while you drive straight.\n\n" +
       "Until it finishes, openpilot will not steer. That is normal on the " +
       "first drive. \"Calibration Invalid\" means the mount must move; " +
       "the numbers on that screen say how far off it is."),
  Step("Your first drive",
       "Empty, straight road. Clear lane lines. Daylight, dry, and slow. " +
       "No passengers, no kids, no curves or intersections, no cars near you.\n\n" +
       "You are still the driver. It can steer wrong the first time, so keep " +
       "your hands on the wheel and be ready to brake."),
  Step("Choosing who drives",
       "Tesla, the normal way: pull the cruise lever (the stalk) once for " +
       "Tesla cruise, or twice for Tesla's own steering. openpilot stays out.\n\n" +
       "openpilot: with cruise off, press the stalk DOWN twice, then pull " +
       "it once if cruise has not started. Give it about two " +
       "seconds; openpilot's screen on means openpilot, Tesla's " +
       "dashboard wheel means Tesla.\n\n" +
       "Off: press the brake, or cancel cruise. To switch, cancel first. " +
       "A light hold only pauses steering and it can come back; a firm " +
       "takeover turns it off until cruise restarts."),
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
    return ("Right now the experimental speed control is ON. For a first " +
            "drive, turn it off in Settings, then Developer.")
  return "Right now the experimental speed control is off. Good."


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
