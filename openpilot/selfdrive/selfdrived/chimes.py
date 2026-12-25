"""Two chimes for standing at a light, experimental and off by default. Sound and text only.

"Car Ahead Moved": the car we stand behind drove off.
"Check The Light": the driving model planned to stay stopped and now plans to go. The model
has no traffic light output, so this never says that the light is green.

At most one chime per stop, the next one only after the car has driven again.
"""

STOP_SPEED = 0.5  # m/s, slower is standing
DRIVE_SPEED = 2.0  # m/s, faster ends the stop
ARM_TIME = 2.0  # s of standing before anything can chime

LEAD_STOPPED = 0.5  # m/s
LEAD_MOVING = 1.5  # m/s
LEAD_MAX_DIST = 30.0  # m, farther is not "the car ahead"
LEAD_PULL_AWAY = 4.0  # m
LEAD_JUMP = 2.0  # m between two looks: another car, not the one we stood behind
LEAD_TIME = 0.3  # s

# fastest speed in the model's 10 s plan
PLAN_STOP = 1.0  # m/s
PLAN_GO = 2.5  # m/s
PLAN_TIME = 0.5  # s


class ChimeDetector:
  def __init__(self):
    self.reset()

  def reset(self):
    self.standing = 0.0
    self.done = False
    self._forget_lead()
    self.waiting_for_plan = False
    self.plan_go_time = 0.0

  def _forget_lead(self):
    self.lead_stood = False
    self.lead_dist = self.lead_min_dist = None
    self.lead_go_time = 0.0

  def update(self, dt: float, v_ego: float, lead: tuple[float, float] | None, plan_speed: float | None) -> tuple[bool, bool]:
    """lead: (distance, speed), None without one. plan_speed: None without a fresh plan. Returns (car moved, check the light)."""
    if v_ego > DRIVE_SPEED:
      self.reset()
      return False, False
    if v_ego < STOP_SPEED:
      self.standing += dt

    lead_go = self._lead(dt, lead)
    plan_go = self._plan(dt, lead, plan_speed)
    if self.done or v_ego >= STOP_SPEED or self.standing < ARM_TIME:
      return False, False
    return lead_go, plan_go

  def _lead(self, dt, lead) -> bool:
    # a lead that vanishes can be a turn, a crossing car or lost tracking: not proof that it drove off
    if lead is None or (self.lead_dist is not None and abs(lead[0] - self.lead_dist) > LEAD_JUMP):
      self._forget_lead()
    if lead is None:
      return False
    dist, speed = lead
    self.lead_dist = dist
    if speed < LEAD_STOPPED and dist < LEAD_MAX_DIST:
      self.lead_stood = True
    if not self.lead_stood:
      return False
    self.lead_min_dist = dist if self.lead_min_dist is None else min(dist, self.lead_min_dist)
    moved = speed > LEAD_MOVING or dist - self.lead_min_dist > LEAD_PULL_AWAY
    self.lead_go_time = self.lead_go_time + dt if moved else 0.0
    return self.lead_go_time >= LEAD_TIME

  def _plan(self, dt, lead, plan_speed) -> bool:
    if plan_speed is None:
      self.waiting_for_plan = False
      self.plan_go_time = 0.0
      return False
    if plan_speed < PLAN_STOP:
      self.waiting_for_plan = True
    # behind a standing car we wait for that car, not for the light
    blocked = lead is not None and lead[0] < LEAD_MAX_DIST and lead[1] < LEAD_STOPPED
    self.plan_go_time = self.plan_go_time + dt if plan_speed > PLAN_GO and not blocked else 0.0
    return self.waiting_for_plan and self.plan_go_time >= PLAN_TIME
