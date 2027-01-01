"""Why the car goes slower than the driver's MAX, in one word, for the driving screens of both commas (NAPWhySlower)."""
import time

PLAN_MAX_AGE_S = 0.5
WHY = {"traffic": "traffic", "curve": "curve", "limit": "limit", "stop": "stop", "model": "slower"}


def why_slower(sm) -> str:
  """What holds the car back, "" for nothing, a silent planner, the truck's own cruise or NAPWhySlower off."""
  fresh = 0 <= time.monotonic() - sm.recv_time['longitudinalPlan'] <= PLAN_MAX_AGE_S
  return WHY.get(str(sm['longitudinalPlan'].preapSlower), "") if fresh else ""
