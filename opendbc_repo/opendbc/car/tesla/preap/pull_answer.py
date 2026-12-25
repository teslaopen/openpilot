"""Why a pull of the cruise stalk gave steering alone, or nothing (the NAPPullAnswer option).

A pull gives steering, a second one within the window speed control too (engagement.py).
What is said here is only what the driver cannot see: everything else has its own alert.
"""
from opendbc.car.tesla.preap.gears import GearShifter, gear_is_known

NOTHING, TOO_LATE, NOT_IN_DRIVE, TOO_SLOW, GEAR_UNKNOWN = "none", "tooLate", "notInDrive", "tooSlow", "gearUnknown"  # carState.preapPullAnswer
LATE_MS = 1500     # a second pull up to this late was meant as a double pull
CHECK_MS = 700     # the car's cruise shows by then
SHOW_MS = 3000


class PullAnswer:
  def __init__(self):
    self.pull_ms = -10**9
    self.check_ms = None
    self.text, self.until_ms = NOTHING, -1

  def update(self, *, pulled, cancelled, now_ms, window_ms, gear, steering, speed_control, cruise_on, too_slow, brake):
    """One control frame, after engagement.py. pulled, cancelled: the driver did it in this frame.
    speed_control: a double pull was taken. Returns what to say."""
    if pulled:
      since, self.pull_ms = now_ms - self.pull_ms, now_ms
      self.text, self.check_ms = NOTHING, None
      if not gear_is_known(gear):
        self._say(GEAR_UNKNOWN, now_ms)
      elif steering and since < window_ms:
        if gear != GearShifter.drive:
          self._say(NOT_IN_DRIVE, now_ms)
        elif speed_control and too_slow and not brake:
          self.check_ms = now_ms + CHECK_MS
      elif steering and since < LATE_MS and gear == GearShifter.drive:
        self._say(TOO_LATE, now_ms)
    elif cancelled or not steering and self.text != GEAR_UNKNOWN:
      self.pull_ms = -10**9
      self.text, self.check_ms = NOTHING, None
    if self.check_ms is not None and now_ms >= self.check_ms:
      self.check_ms = None
      if not cruise_on:
        self._say(TOO_SLOW, now_ms)
    if now_ms >= self.until_ms or cruise_on:
      self.text = NOTHING
    return self.text

  def _say(self, text, now_ms):
    self.text, self.until_ms = text, now_ms + SHOW_MS
