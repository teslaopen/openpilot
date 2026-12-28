"""Let the gap float while following with stock-cruise taps (pre-AP, no brakes).

Since 2026-12-27 gap_lock.py holds the chosen gap. This is for what the planner asks for beside it: real slowing, and
following where the lock is off.

Holding an exact gap needs constant speed changes, and at 60 m and more the
camera's distance wanders by several metres: both came out as sudden 4 to 11 mph
drops on the highway (video, 2026-12-23). So inside a band around the chosen gap
the planner is told that the present gap is nearly the wanted one. It then
answers the lead's speed, and drifts back to the chosen gap slowly.

Over the chosen gap the band is narrow, because a longer gap does not go away by itself:
with a second there too, 2.0 s stood at 2.9 s behind a steady car, and the car started late
and ended up 5 s back when the car ahead sped up (simulated, 2026-12-27, after the driver's
report that 2 s often turns into 4). Sudden drops came from the other side, a gap that
looked too short.

The float ends as soon as the gap is closing, the lead brakes, the gap is under
the band or a new lead appears: then the planner works towards the full chosen
gap, exactly as without the float.
"""
import numpy as np

UNDER_S = 1.0         # seconds the gap may be shorter than chosen
OVER_S = 0.5          # and longer
STAYS_OVER_S = 0.4    # a gap this much longer than chosen
STAYS_BP = (5.0, 15.0)       # that lasts so many seconds is no shaky camera: less and less of the float,
STAYS_KEEPS = 0.5            # down to this share. With none of it left the car hurried up by 4 mph and more, and overshot
MIN_GAP_S = 2.0       # never float below this. A chosen gap that is shorter does not float below itself
PULL = 0.25           # share of the gap error still shown to the planner
STOP_DISTANCE = 6.0   # m, the planner adds this to the time gap (long_mpc.py)
# Those metres made every gap 0.2 s longer than chosen on the highway. From the second speed (m/s) on only half of them
# stay: the car settles up to 0.2 s nearer than asked, and that must not go under the chosen gap. A chosen gap under 2 s
# keeps them all: whole mph let the car wander, and without them 0.7 s came down to 0.46 s (with them 0.56 s, simulated).
EXACT_BP = (12.0, 20.0)
EXACT_SHARE = 0.5
CLOSING_BP = (0.9, 2.0)      # m/s, gap closing at this speed: float on, off
LEAD_BRAKE_BP = (-0.7, -0.35)  # m/s^2, lead slowing: float off, on
UNDER_BP = (0.3, 0.0)        # s under the band: float off, on
V_MIN = 8.0           # m/s, below this follow normally
SPEED_FILTER_S = 0.7
GAP_FILTER_S = 2.0
SETTLE_S = 2.0        # a new lead must be seen this long
JUMP_M = 12.0         # a distance jump this large is another car
LOST_S = 2.5          # the camera may lose the lead this long: no speeding up meanwhile


def metres_out(v_ego: float, seconds: float) -> float:
  """How much of the planner's extra distance to take out again. In town all of it stays, and always under a short gap."""
  return STOP_DISTANCE * float(np.interp(v_ego, EXACT_BP, (0.0, EXACT_SHARE))) if seconds >= MIN_GAP_S else 0.0


def planner_seconds(seconds: float, v_ego: float) -> float:
  return seconds - metres_out(v_ego, seconds) / max(v_ego, 1.0)


class FloatGap:
  def __init__(self, dt):
    self.dt = dt
    self.reset()

  def reset(self):
    self.seen = 0.0
    self.lost = LOST_S  # seconds since a lead was last seen
    self.d = self.d_prev = self.closing = 0.0
    self.weight = 0.0
    self.over = 0.0    # seconds that the gap has been too long, minus those it has not

  @property
  def just_lost(self) -> bool:
    return self.lost < LOST_S and self.seen > 0.0

  def update(self, t_chosen: float, v_ego: float, leads) -> float:
    """The time gap to give the planner, in seconds."""
    leads = [x for x in leads if x.present]
    if not leads or v_ego < V_MIN:
      self.lost = min(self.lost + self.dt, LOST_S)
      self.weight = 0.0
      if self.lost >= LOST_S or v_ego < V_MIN:
        self.reset()
      return planner_seconds(t_chosen, v_ego)
    self.lost = 0.0
    lead = min(leads, key=lambda x: x.dRel)
    # what the distance does tells a new, nearer car from a shaky reading
    if self.seen == 0.0 or lead.dRel < self.d_prev - JUMP_M:
      self.seen, self.d, self.closing = 0.0, lead.dRel, -lead.vRel
    self.d_prev = lead.dRel
    self.seen += self.dt
    self.d += (lead.dRel - self.d) * self.dt / (GAP_FILTER_S + self.dt)
    self.closing += (-lead.vRel - self.closing) * self.dt / (SPEED_FILTER_S + self.dt)

    lo, hi = min(t_chosen, max(MIN_GAP_S, t_chosen - UNDER_S)), t_chosen + OVER_S
    # the planner's gap also counts the speed difference; around zero it drops out
    gap = (self.d - STOP_DISTANCE + metres_out(v_ego, t_chosen)) / v_ego
    self.weight = float(np.interp(self.closing, CLOSING_BP, (1.0, 0.0)) *
                        np.interp(lead.aLeadK, LEAD_BRAKE_BP, (0.0, 1.0)) *
                        np.interp(lo - gap, UNDER_BP[::-1], (1.0, 0.0)) *
                        np.interp(self.seen, (0.0, SETTLE_S), (0.0, 1.0)))
    self.over = min(max(self.over + (self.dt if gap > t_chosen + STAYS_OVER_S else -self.dt), 0.0), STAYS_BP[1])
    if gap > t_chosen:
      self.weight *= float(np.interp(self.over, STAYS_BP, (1.0, STAYS_KEEPS)))
    floated = float(np.clip(gap, lo, hi))
    return planner_seconds(t_chosen + self.weight * (1.0 - PULL) * (floated - t_chosen), v_ego)
