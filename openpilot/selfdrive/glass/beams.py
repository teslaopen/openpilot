"""High or low beams at night, from what is ahead. Low whenever it is not sure."""

# Percent of the camera's longest exposure. To be checked against logged drives.
DARK = 30.0           # an unlit road
DAYLIGHT = 5.0        # nothing to do for headlights

MIN_SPEED = 9.0       # m/s, 20 mph: low beams below this
CLEAR_SPEED = 11.0    # m/s, 25 mph: and high ones allowed above this
LEAD_PROB = 0.3       # the driving model needs 0.5 to follow a car

SEEN = 2              # of the last three pictures: a lamp is real
OF = 3
CLEAR_TIME = 3.0      # s without a reason before the high beams come back
# A sign or a post reflects our own high beams and is gone with low ones.
# Coming back soon every time would look like flashing.
SHORT_CLEAR = 15.0    # s of high beams that count as too short
LONG_CLEAR = 60.0     # s that forget about it
MAX_CLEAR_TIME = 48.0


def beams_for_car(beams, ever_seen, alive):
  """The camera process stopped while it was dark: low beams."""
  if not ever_seen:
    return "none"
  if not alive:
    return "none" if beams == "none" else "dip"
  return beams


class BeamJudge:
  def __init__(self):
    self.beams, self.reason = "none", "none"
    self.pictures = []
    self.free_since = None
    self.clear_since = None
    self.wait = CLEAR_TIME
    self.fast = False

  def _why_low(self, exposure, lamps, lead, v_ego, raining, camera_ok):
    if not camera_ok:
      return "camera"
    self.pictures = (self.pictures + [lamps])[-OF:]
    self.fast = v_ego > (MIN_SPEED if self.fast else CLEAR_SPEED)
    if exposure < DARK:
      return "notDark"
    if sum(self.pictures) >= SEEN:
      return "lamps"
    if lead:
      return "lead"
    if not self.fast:
      return "slow"
    if raining:
      return "rain"  # smeared lamps can't be told apart
    return None

  def update(self, t, exposure, lamps, lead, v_ego, raining=False, camera_ok=True):
    """lamps: any in this picture. Returns (beams, reason)."""
    if camera_ok and exposure < DAYLIGHT:
      self.__init__()
      self.reason = "notDark"
      return self.beams, self.reason
    why = self._why_low(exposure, lamps, lead, v_ego, raining, camera_ok)
    if why is not None:
      self.free_since = None
      if self.clear_since is not None:
        lasted = t - self.clear_since
        if lasted < SHORT_CLEAR:
          self.wait = min(self.wait * 2, MAX_CLEAR_TIME)
        elif lasted > LONG_CLEAR:
          self.wait = CLEAR_TIME
        self.clear_since = None
      self.beams, self.reason = "dip", why
      return self.beams, self.reason
    if self.free_since is None:
      self.free_since = t
    if t - self.free_since < self.wait:
      self.beams, self.reason = "dip", "wait"
    else:
      if self.clear_since is None:
        self.clear_since = t
      self.beams, self.reason = "clear", "none"
    return self.beams, self.reason
