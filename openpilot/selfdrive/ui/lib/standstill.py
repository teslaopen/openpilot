"""How long the car has been standing (NAPStandstillTimer, off by default). It takes the place of the 0 on the driving screen."""
STANDING_SPEED = 0.3  # m/s
SHOW_AFTER_S = 3.0


class StandstillTimer:
  def __init__(self):
    self._since: float | None = None

  def update(self, now: float, known: bool, v_ego: float, standstill: bool) -> None:
    """known: the car's messages are fresh. What nobody saw is not counted, so a gap in them starts it anew."""
    if not (known and standstill and v_ego < STANDING_SPEED):
      self._since = None
    elif self._since is None:
      self._since = now

  def text(self, now: float) -> str | None:
    if self._since is None or now - self._since < SHOW_AFTER_S:
      return None
    minutes, seconds = divmod(int(now - self._since), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"
