"""Holds the last speed limit where the map has none, so that cruise doesn't climb back to the driver's maximum by itself.

It never ends by speeding up on its own: not after a time, a distance, a stop at a light or a lost GPS. It ends when
- the map knows a limit again, higher or lower,
- the driver takes the car up to the maximum with the accelerator,
- speed limit assist or this choice is switched off, or the car is put in Park.
The accelerator doesn't end it: the speed that the driver took the car to is held from then on.
Nor does the stalk. The car takes a tap itself: its set speed and the driver's maximum both move by it, so the held speed moves
along. If it stayed, the set speed would walk back after a few seconds; if the tap ended the hold, one tap was full speed."""
from dataclasses import dataclass

from openpilot.selfdrive.speedlimit.matcher import Status

PAST_IT = 0.45     # m/s, 1 mph: faster than the hold by this much with the foot down counts as pressing past it
SAME_AS_MAX = 0.2  # m/s
A_TAP = 0.1        # m/s, less than any tap of the stalk (1 km/h is 0.28)
SLOWEST = 8.05     # m/s, 18 mph or 29 km/h: the car's cruise goes no lower, so a tap doesn't either


@dataclass(frozen=True)
class Driver:
  v_ego: float = 0.0     # m/s
  gas: bool = False
  maximum: float = 0.0   # m/s, 0 = none set
  park: bool = False
  stalk: float | None = 0.0  # m/s, all taps so far added up, up positive (carState.preapDriverMoved). None: no word from the car


class Hold:
  def __init__(self):
    self.limit = 0.0       # what would be held, 0 = nothing
    self.maximum = 0.0     # the last one the driver had set
    self.stalk = 0.0       # the taps that are already in
    self.gas = False
    self.past = False      # this press of the accelerator went past the hold

  def update(self, status: Status, limit: float, enabled: bool, offset: float, driver: Driver) -> tuple[Status, float]:
    """The map's (status, limit), or (held, limit). enabled: assist on, and this choice. offset: m/s, added to every limit."""
    before = self.maximum or driver.maximum
    if driver.maximum > 0:
      self.maximum = driver.maximum
    tapped = 0.0
    if driver.stalk is not None:
      tapped, self.stalk = driver.stalk - self.stalk, driver.stalk
    # one more look after the foot is off: the car gained speed until then
    pressing, self.gas = driver.gas or self.gas, driver.gas
    if not enabled or driver.park:
      self.limit = 0.0
    elif status == Status.known:
      self.limit = limit
    elif self.limit > 0:
      if abs(tapped) > A_TAP and driver.maximum > 0:  # 0: cruise is off, or the count started over
        self._tap(tapped, offset, before, driver.maximum)
      self.past = pressing and (self.past or driver.v_ego > self.limit + offset + PAST_IT)
      if self.past:
        self.limit = max(self.limit, driver.v_ego - offset)
      if 0 < driver.maximum <= self.limit + offset + SAME_AS_MAX and pressing:
        self.limit = 0.0
    if status == Status.known or self.limit <= 0:
      return status, limit
    return Status.held, self.limit

  def _tap(self, step: float, offset: float, before: float, maximum: float) -> None:
    """From the speed that cruise goes by, which is the maximum where that is lower. Never above the maximum."""
    held = self.limit + offset
    if step > 0:
      held = max(held, min(min(before, held) + step, maximum))
    elif held <= before + SAME_AS_MAX:
      held = max(held + step, min(held, SLOWEST))
    self.limit = held - offset
