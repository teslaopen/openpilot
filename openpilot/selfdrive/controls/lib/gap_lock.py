"""Hold the gap that the driver chose, with single 1 mph steps of the car's own cruise (pre-AP, no brakes).

The planner answers a gap error with an acceleration. Stalk following can't send one: it has whole mph, so it ignored
small requests until they had added up. A gap went from 2 to 4 seconds and back, and sometimes the car ahead was lost
(driver, 2026-12-27: hold what is set, adjust more often). Here the gap gives a speed instead: the speed of the car
ahead, a little more while the gap is too long, a little less while it is too short. A speed is what cruise takes, and
between two whole mph it goes back and forth in single steps.

What a wrong distance can do is bounded: from the car ahead's speed it adds no more than FASTER and takes off no more than
SLOWER. An exact gap from the planner gave drops of 4 to 11 mph (video, 2026-12-23). Real slowing stays with the planner:
update() gives None while the gap closes fast, the car ahead brakes or is much too near, and beside the lock the planner's
own request to slow down always counts (stalk_acc.py). Its request comes from the floating gap (float_gap.py), so that it
stays out of the way as long as nothing happens.
"""
import math

import numpy as np

PER_S = 0.055         # m/s for every metre that the gap is off: an error halves in 13 s
FASTER = 2.5          # m/s, at most so much faster than the car ahead
SLOWER = 1.6          # and slower
LASTS_S = 45.0        # an error that stays (speedometer, hill, camera) is worked off over so many seconds
LASTS_MOST = 1.8      # m/s
LASTS_WITHIN_S = 0.6  # counted only near the chosen gap
LEAD_ACCEL_S = 1.0    # aim at the speed that the car ahead will have by then
LEAD_BRAKE_S = 2.0    # the same while it slows down
LEAD_ACCEL_IGNORE = 0.4  # m/s^2, the camera's own noise
LEAD_ACCEL_MOST = 1.2
GAP_FILTER_S = 2.0
LEAD_FAST_S = 0.8     # the speed of the car ahead, when it really changes
LEAD_CALM_S = 2.0     # and while it only seems to
LEAD_MOVES = (0.3, 0.8)  # m/s
SEEN_S = 1.0
LOST_S = 1.5          # hold on so long when the camera loses the car
JUMP_M = 12.0
V_MIN = 9.0           # m/s
# Leaves it to the planner, and takes it back once it is well inside: closing speed (m/s), braking of the car ahead (m/s^2),
# share of the chosen gap that is left
CLOSING = (1.5, 1.0)
LEAD_BRAKES = (-0.6, -0.4)
LEFT = (0.6, 0.72)


class GapLock:
  def __init__(self, dt):
    self.dt = dt
    self.reset()

  def reset(self):
    self.on = False
    self.lasts = self.wanted = 0.0
    self._new_lead()

  def _new_lead(self):
    self.seen = self.lost = 0.0
    self.d = self.d_prev = self.v_lead = self.v_fast = None
    self.a_lead = 0.0

  def update(self, seconds: float, v_ego: float, leads) -> float | None:
    """The speed (m/s) that holds this gap, None to leave it to the planner."""
    leads = [x for x in leads if x.present and all(map(math.isfinite, (x.dRel, x.vRel, x.vLead, x.aLeadK)))]
    if not leads or v_ego < V_MIN or not math.isfinite(v_ego):
      self.lost += self.dt
      if self.d is None or self.lost > LOST_S or v_ego < V_MIN:
        self.on = False
        self._new_lead()
        return None
      return min(self.wanted, v_ego) if self.on else None  # no speeding up without seeing it
    self.lost = 0.0
    lead = min(leads, key=lambda x: x.dRel)
    if self.d is None or abs(lead.dRel - self.d_prev) > JUMP_M:
      self._new_lead()
      self.d, self.v_lead, self.v_fast, self.a_lead = lead.dRel, lead.vLead, lead.vLead, 0.0
    self.d_prev = lead.dRel
    self.seen += self.dt
    self.d += lead.vRel * self.dt  # keep up with it, so that filtering makes nothing late
    self.d += (lead.dRel - self.d) * self.dt / (GAP_FILTER_S + self.dt)
    self.v_fast += (lead.vLead - self.v_fast) * self.dt / (LEAD_FAST_S + self.dt)
    slow = float(np.interp(abs(self.v_fast - self.v_lead), LEAD_MOVES, (LEAD_CALM_S, LEAD_FAST_S)))
    self.v_lead += (self.v_fast - self.v_lead) * self.dt / (slow + self.dt)
    self.a_lead += (lead.aLeadK - self.a_lead) * self.dt / (LEAD_FAST_S + self.dt)

    chosen = seconds * v_ego
    i = 0 if self.on else 1
    closing = v_ego - self.v_lead
    self.on = (self.seen > SEEN_S and closing < CLOSING[i] and self.a_lead > LEAD_BRAKES[i] and
               self.d > LEFT[i] * chosen)
    off = self.d - chosen
    if self.on and abs(off) < LASTS_WITHIN_S * v_ego:
      self.lasts = float(np.clip(self.lasts + PER_S * off * self.dt / LASTS_S, -LASTS_MOST, LASTS_MOST))
    accel = math.copysign(min(max(abs(self.a_lead) - LEAD_ACCEL_IGNORE, 0.0), LEAD_ACCEL_MOST), self.a_lead)
    soon = accel * (LEAD_ACCEL_S if accel > 0 else LEAD_BRAKE_S)
    self.wanted = max(self.v_lead + soon + float(np.clip(PER_S * off + self.lasts, -SLOWER, FASTER)), 0.0)
    return self.wanted if self.on else None
