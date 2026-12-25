"""Why the car goes slower than the driver's MAX, for the small text under it (NAPWhySlower, only while openpilot controls the speed).

Only says what the planner already chose, nothing here changes the speed. One word, because the driver reads it at a glance.
"""
from collections.abc import Iterable

from openpilot.cereal import log

Reason = log.LongitudinalPlan.PreapSlower

CHANGE_S = 0.5   # another reason counts after this long
NONE_S = 1.5     # and no reason at all after this
LIMIT_MARGIN = 0.3  # m/s
MODEL_MARGIN = 0.2  # m/s^2: the driving model has to ask for this much less than the rest before it is worth a word
MODEL_SPEEDS_UP = 0.3  # m/s^2: with more than this it is only on its way up to MAX


class SlowerReason:
  def __init__(self, dt: float):
    self.dt = dt
    self.enabled = False
    self.reset()

  def reset(self) -> None:
    self.reason = self.next = Reason.none
    self.next_s = 0.0

  def update(self, requests: Iterable[tuple[float | None, int]]) -> None:
    """requests: an acceleration and its reason, None where nothing is asked for. The lowest one decides the speed."""
    if not self.enabled:
      if self.reason != Reason.none:
        self.reset()
      return
    now = min((a, reason) for a, reason in requests if a is not None)[1]
    if now != self.next:
      self.next, self.next_s = now, 0.0
    if now == self.reason:
      self.next_s = 0.0
      return
    self.next_s += self.dt
    if self.next_s >= (NONE_S if now == Reason.none else CHANGE_S):
      self.reason = now
