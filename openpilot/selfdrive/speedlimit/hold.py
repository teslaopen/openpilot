"""Holds the last speed limit where the map has none, so that cruise doesn't climb back to the driver's maximum by itself.

It never ends by speeding up on its own: not after a time, a distance, a stop at a light or a lost GPS. It ends when
- the map knows a limit again, higher or lower,
- the driver raises the maximum, or the car reaches it,
- speed limit assist or this choice is switched off, or the car is put in Park.
The accelerator doesn't end it: the speed that the driver took the car to is held from then on."""
from dataclasses import dataclass

from openpilot.selfdrive.speedlimit.matcher import Status

PAST_IT = 0.45     # m/s, 1 mph: faster than the hold by this much with the foot down counts as pressing past it
RAISED = 0.3       # m/s, less than one tap of the stalk (1 mph or 1 km/h is more after rounding)
SAME_AS_MAX = 0.2  # m/s


@dataclass(frozen=True)
class Driver:
  v_ego: float = 0.0     # m/s
  gas: bool = False
  maximum: float = 0.0   # m/s, 0 = none set
  park: bool = False


class Hold:
  def __init__(self):
    self.limit = 0.0       # what would be held, 0 = nothing
    self.maximum = 0.0     # the last one the driver had set
    self.gas = False
    self.past = False      # this press of the accelerator went past the hold

  def update(self, status: Status, limit: float, enabled: bool, offset: float, driver: Driver) -> tuple[Status, float]:
    """The map's (status, limit), or (held, limit). enabled: assist on, and this choice. offset: m/s, added to every limit."""
    raised = 0 < self.maximum < driver.maximum - RAISED
    # one more look after the foot is off: the car gained speed until then
    pressing, self.gas = driver.gas or self.gas, driver.gas
    if driver.maximum > 0:
      self.maximum = driver.maximum
    if not enabled or driver.park:
      self.limit = 0.0
    elif status == Status.known:
      self.limit = limit
    elif self.limit > 0:
      if raised:
        self.limit = 0.0
      else:
        self.past = pressing and (self.past or driver.v_ego > self.limit + offset + PAST_IT)
        if self.past:
          self.limit = max(self.limit, driver.v_ego - offset)
        if 0 < driver.maximum <= self.limit + offset + SAME_AS_MAX and pressing:
          self.limit = 0.0
    if status == Status.known or self.limit <= 0:
      return status, limit
    return Status.held, self.limit
