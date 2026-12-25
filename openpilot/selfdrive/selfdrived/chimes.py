"""Lead-departed and check-the-light chimes (experimental, off by default).

Pure state machine, no car-network or schema imports, so it can be tested
standalone. It never claims a light is green: this car has no traffic-light
state in code. "Check the light" only means the driving model's planned
stop cleared while we were stopped. "Car ahead moved" only means the lead
car we were stopped behind started moving or pulled away.

The detector only arms after we have been stopped for a while, fires at
most once per stop, and will not re-arm until we have moved again. That
keeps creep-and-stop traffic and flickering model output from chiming
repeatedly.
"""

STOP_SPEED = 0.5        # m/s, below this we count as stopped
MOVE_SPEED = 2.0        # m/s, above this the stop is over and we can re-arm
ARM_TIME = 2.0          # s stopped before a chime can fire
LEAD_STOP_SPEED = 0.5   # m/s, lead counts as stopped below this
LEAD_MOVE_SPEED = 1.5   # m/s, lead counts as departed above this
LEAD_MAX_DIST = 30.0    # m, farther than this is not "the car in front"
LEAD_PULL_AWAY = 4.0    # m of gap growth that also counts as departed
STOP_CLEAR_TIME = 0.5   # s the planned stop must stay cleared


class ChimeDetector:
  def __init__(self):
    self._stopped_for = 0.0
    self._armed_lead = False    # stopped behind a stopped lead car
    self._armed_stop = False    # stopped with a planned stop ahead
    self._lead_min_dist = None
    self._stop_cleared_for = 0.0
    self._fired_this_stop = False

  def reset(self):
    self.__init__()

  def update(self, dt, *, lead_enabled, light_enabled, v_ego,
             lead_present, lead_dist, lead_speed, stop_planned):
    """Return "lead", "light" or None. dt is seconds since the last call."""
    if not (lead_enabled or light_enabled):
      self.reset()
      return None

    if v_ego > MOVE_SPEED:
      # We are moving again: this stop is over, next stop can chime.
      self._stopped_for = 0.0
      self._armed_lead = False
      self._armed_stop = False
      self._lead_min_dist = None
      self._stop_cleared_for = 0.0
      self._fired_this_stop = False
      return None

    if v_ego >= STOP_SPEED:
      # Creeping: neither stopped nor clearly moving. Hold state, no fire.
      return None

    self._stopped_for += dt
    if self._stopped_for < ARM_TIME or self._fired_this_stop:
      # Still arming. Track the closest gap so pull-away can be measured.
      if lead_present and lead_dist is not None and lead_dist <= LEAD_MAX_DIST:
        if self._lead_min_dist is None or lead_dist < self._lead_min_dist:
          self._lead_min_dist = lead_dist
      if self._stopped_for >= ARM_TIME:
        pass
      else:
        # Arm flags are set from what is true once ARM_TIME is reached,
        # below; before that, remember the situation we stopped in.
        if lead_present and lead_speed is not None and lead_speed < LEAD_STOP_SPEED \
           and lead_dist is not None and lead_dist <= LEAD_MAX_DIST:
          self._armed_lead = True
        if stop_planned:
          self._armed_stop = True
        return None
      if self._fired_this_stop:
        return None

    # Stopped long enough. Keep arming flags current for late arrivals
    # (a lead car that stops in front of us after we already stopped).
    if lead_present and lead_speed is not None and lead_speed < LEAD_STOP_SPEED \
       and lead_dist is not None and lead_dist <= LEAD_MAX_DIST:
      self._armed_lead = True
      if self._lead_min_dist is None or lead_dist < self._lead_min_dist:
        self._lead_min_dist = lead_dist
    if stop_planned:
      self._armed_stop = True
      self._stop_cleared_for = 0.0

    # Lead departed: it is moving, or the gap grew a lot while we sat still.
    if lead_enabled and self._armed_lead and lead_present:
      departed = (lead_speed is not None and lead_speed > LEAD_MOVE_SPEED) or \
                 (lead_dist is not None and self._lead_min_dist is not None
                  and lead_dist - self._lead_min_dist >= LEAD_PULL_AWAY)
      if departed:
        self._fired_this_stop = True
        return "lead"
    if lead_enabled and self._armed_lead and not lead_present:
      # Lead vanished from tracking while we sat still. That can be a
      # cut-out, a turn, or lost tracking, not proof it drove off.
      # Do not chime; disarm the lead half so a new lead can arm cleanly.
      self._armed_lead = False
      self._lead_min_dist = None

    # Planned stop cleared and stayed cleared: say "check the light",
    # never "the light is green" (no traffic-light state exists here).
    if light_enabled and self._armed_stop and not stop_planned:
      self._stop_cleared_for += dt
      if self._stop_cleared_for >= STOP_CLEAR_TIME:
        self._fired_this_stop = True
        return "light"
    elif stop_planned:
      self._stop_cleared_for = 0.0

    return None
