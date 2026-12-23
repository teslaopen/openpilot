"""Let the gap float while following with stock-cruise taps (pre-AP, no brakes).

Holding an exact gap needs constant speed changes, and at 60 m and more the
camera's distance wanders by several metres: both came out as sudden 4 to 11 mph
drops on the highway (video, 2026-12-23). So inside a band around the chosen gap
the planner is told that the present gap is nearly the wanted one. It then
answers the lead's speed, and drifts back to the chosen gap slowly.

The float ends as soon as the gap is closing, the lead brakes, the gap is under
the band or a new lead appears: then the planner works towards the full chosen
gap, exactly as without the float.
"""
import numpy as np

BAND_S = 1.0          # seconds either side of the chosen gap
MIN_GAP_S = 2.0       # never float below this
PULL = 0.25           # share of the gap error still shown to the planner
STOP_DISTANCE = 6.0   # m, the planner adds this to the time gap (long_mpc.py)
CLOSING_BP = (0.9, 2.0)      # m/s, gap closing at this speed: float on, off
LEAD_BRAKE_BP = (-0.7, -0.35)  # m/s^2, lead slowing: float off, on
UNDER_BP = (0.3, 0.0)        # s under the band: float off, on
V_MIN = 8.0           # m/s, below this follow normally
SPEED_FILTER_S = 0.7
GAP_FILTER_S = 2.0
SETTLE_S = 2.0        # a new lead must be seen this long
JUMP_M = 12.0         # a distance jump this large is another car
LOST_S = 2.5          # the camera may lose the lead this long: no speeding up meanwhile


class FloatGap:
  def __init__(self, dt):
    self.dt = dt
    self.reset()

  def reset(self):
    self.seen = 0.0
    self.lost = LOST_S  # seconds since a lead was last seen
    self.d = self.d_prev = self.closing = 0.0
    self.weight = 0.0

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
      return t_chosen
    self.lost = 0.0
    lead = min(leads, key=lambda x: x.dRel)
    # what the distance does tells a new, nearer car from a shaky reading
    if self.seen == 0.0 or lead.dRel < self.d_prev - JUMP_M:
      self.seen, self.d, self.closing = 0.0, lead.dRel, -lead.vRel
    self.d_prev = lead.dRel
    self.seen += self.dt
    self.d += (lead.dRel - self.d) * self.dt / (GAP_FILTER_S + self.dt)
    self.closing += (-lead.vRel - self.closing) * self.dt / (SPEED_FILTER_S + self.dt)

    lo, hi = max(MIN_GAP_S, t_chosen - BAND_S), t_chosen + BAND_S
    # the planner's gap also counts the speed difference; around zero it drops out
    gap = (self.d - STOP_DISTANCE) / v_ego
    self.weight = float(np.interp(self.closing, CLOSING_BP, (1.0, 0.0)) *
                        np.interp(lead.aLeadK, LEAD_BRAKE_BP, (0.0, 1.0)) *
                        np.interp(lo - gap, UNDER_BP[::-1], (1.0, 0.0)) *
                        np.interp(self.seen, (0.0, SETTLE_S), (0.0, 1.0)))
    floated = float(np.clip(gap, lo, hi))
    return t_chosen + self.weight * (1.0 - PULL) * (floated - t_chosen)
