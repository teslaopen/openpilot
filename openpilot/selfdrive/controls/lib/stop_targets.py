"""What a pre-AP car that follows by regen has to slow for: for preap/regen_stop.py.

The planner's request says how it wants to slow. Whether regen will do needs the
distances themselves.
"""
STOPPED = 0.5  # m/s
LEAD_AHEAD_T = 4.0  # s, how far to believe the model about what the car ahead will do


def model_stop_distance(model) -> float | None:
  """Where the model plans to stand, or how far its plan reaches if it is still rolling there."""
  x, v = model.position.x, model.velocity.x
  if len(x) == 0 or len(x) != len(v):
    return None
  return float(next((xi for xi, vi in zip(x, v, strict=True) if vi < STOPPED), x[-1]))


def model_lead_accel(model, i: int) -> float:
  """What the model expects of this car ahead over the next seconds."""
  if i >= len(model.leadsV3) or model.leadsV3[i].prob < 0.5:
    return 0.0
  lead = model.leadsV3[i]
  last = next((k for k, t in enumerate(lead.t) if t >= LEAD_AHEAD_T), None)
  if last is None or len(lead.v) <= last:
    return 0.0
  return min(0.0, float((lead.v[last] - lead.v[0]) / (lead.t[last] - lead.t[0])))


def stop_targets(model, radar, planned_stop: bool) -> list[float]:
  """Flat list of gap (m), speed (m/s), acceleration (m/s^2) and its time constant (1/s^2)."""
  targets = []
  for i, lead in enumerate((radar.leadOne, radar.leadTwo)):
    if lead.present:
      targets += [float(lead.dRel), float(lead.vLead), float(min(lead.aLeadK, 0.0)), float(lead.aLeadTau)]
      ahead = model_lead_accel(model, i)
      if ahead < min(lead.aLeadK, 0.0):  # the model sees it brake, or brake harder, soon
        targets += [float(lead.dRel), float(lead.vLead), ahead, 1 / LEAD_AHEAD_T ** 2]
  if planned_stop:
    distance = model_stop_distance(model)
    if distance is not None:
      targets += [distance, 0.0, 0.0, 0.0]
  return targets
