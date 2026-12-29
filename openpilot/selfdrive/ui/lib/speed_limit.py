"""What the screens say about speed limit assist, shared by both."""
import time

from openpilot.common.constants import CV
from openpilot.selfdrive.speedlimit import PARAM_ASSIST, PARAM_CORRECT, PARAM_REQUEST, PARAM_STATUS

STALE_S = 5.0
SIGN_NEAR = 1.0  # m/s
WHY_NOT_KNOWN = {'noMap': ('no', 'map'), 'noGps': ('no', 'GPS')}
MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def _fresh(sm) -> bool:
  return sm.seen['speedLimitMap'] and time.monotonic() - sm.recv_time['speedLimitMap'] <= STALE_S


def road_limit(sm) -> tuple[float, tuple[str, str]]:
  """(limit in m/s or 0, why there is none, in two short lines). A held one counts: see is_held."""
  if not _fresh(sm):
    return 0.0, WHY_NOT_KNOWN['noMap']
  msg = sm['speedLimitMap']
  return msg.roadLimit, WHY_NOT_KNOWN.get(str(msg.status), ('not', 'known'))


def is_held(sm) -> bool:
  """The limit isn't this road's: it is the last one, or the speed the driver went on to."""
  return road_limit(sm)[0] > 0 and str(sm['speedLimitMap'].status) == 'held'


def is_corrected(sm) -> bool:
  """The driver's own number for this road."""
  return road_limit(sm)[0] > 0 and str(sm['speedLimitMap'].status) == 'known' and sm['speedLimitMap'].corrected


def can_correct(sm) -> bool:
  """It is sure which road the car is on."""
  return _fresh(sm) and sm['speedLimitMap'].canCorrect


def slowing_for(sm) -> tuple[str, float] | None:
  """('limit' or 'curve', its speed in m/s) while the car slows down before it gets there."""
  if not _fresh(sm):
    return None
  msg = sm['speedLimitMap']
  what = str(msg.aheadFor)
  return None if what == 'nothing' else (what, msg.aheadSpeed)


def slowing_for_sign(sm) -> bool:
  """Cruise is held back by a stop sign on the map."""
  return _fresh(sm) and 0 < sm['speedLimitMap'].stopSpeed < sm['carState'].vEgo + SIGN_NEAR


class LimitEditor:
  """The driver's own limit for the road the car is on now. The number is for the road where begin() was called, also when it is saved
  a little later: speedlimitd remembers that place."""

  def __init__(self, params):
    self.params = params
    self.number = 0  # in the units of the screen
    self.is_metric = False

  @property
  def step_size(self) -> int:
    return 10 if self.is_metric else 5

  @property
  def ends(self) -> tuple[int, int]:
    return (30, 130) if self.is_metric else (15, 85)

  def begin(self, limit_ms: float, v_ego: float, is_metric: bool) -> None:
    """From the limit on the screen, or without one from the car's speed."""
    self.is_metric = is_metric
    start = (limit_ms if limit_ms > 0 else v_ego) * (CV.MS_TO_KPH if is_metric else CV.MS_TO_MPH)
    size, (least, most) = self.step_size, self.ends
    self.number = max(least, min(most, round(start) if limit_ms > 0 else round(start / size) * size))
    self.params.put(PARAM_CORRECT, {'do': 'mark'})

  def can_step(self, way: int) -> bool:
    return self.number > self.ends[0] if way < 0 else self.number < self.ends[1]

  def step(self, way: int) -> None:
    size, (least, most) = self.step_size, self.ends
    new = (self.number // size + 1) * size if way > 0 else -(-self.number // size + 1) * size
    self.number = max(least, min(most, new))

  def save(self) -> None:
    self.params.put(PARAM_CORRECT, {'do': 'save', 'limit': self.number * (CV.KPH_TO_MS if self.is_metric else CV.MPH_TO_MS)})

  def use_map(self) -> None:
    self.params.put(PARAM_CORRECT, {'do': 'map'})


def limit_number(limit_ms: float, is_metric: bool) -> str:
  return str(round(limit_ms * (CV.MS_TO_KPH if is_metric else CV.MS_TO_MPH)))


def offset_text(offset_mph: int, is_metric: bool) -> str:
  offset = round(offset_mph * CV.MPH_TO_KPH) if is_metric else offset_mph
  return f"{offset:+d}" if offset else ""


def _size(size: int) -> str:
  return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.0f} MB"


def map_status_text(status: dict | None, assist_on: bool, started: bool, small: bool = False) -> str:
  """One short line for the settings. small: the comma 4 has room for about 19 letters."""
  state = (status or {}).get('state')
  if small and not started:
    if state == 'downloading':
      return f"{status['percent']}% of {_size(status['size'])}"
    if state == 'packing':
      return f"unpacking {status['percent']}%"
    if state == 'waiting' and status['phone']:
      return "tap: use hotspot"
    if state == 'waiting':
      return "no connection yet"
    if state in ('noPosition', 'failed'):
      return "drive once first" if state == 'noPosition' else "failed, tap: retry"
  name = (status or {}).get('name', '')
  if state == 'ready':
    made = time.localtime(status['made'])
    return f"{name}, {MONTHS[made.tm_mon - 1]} {made.tm_mday}"
  if state == 'area':
    return f"{'' if small else 'Getting this area: '}{status['done'] / 1e6:.1f} of {status['size'] / 1e6:.1f} MB"
  if state == 'phoneLimit':
    return "tap: use hotspot" if small else "A lot of phone data used: tap to go on"
  if state == 'parked':
    return "Comes when parked"
  if state in ('downloading', 'packing') and started:
    return "Goes on when parked"
  if state == 'downloading':
    return f"{name}: {status['percent']}% of {_size(status['size'])}"
  if state == 'packing':
    return f"{name}: unpacking {status['percent']}%"
  if state == 'waiting':
    return "Phone hotspot: tap to use it" if status['phone'] else "Waiting for a connection"
  if state == 'noPosition':
    return "Drive once with GPS first"
  if state == 'failed':
    return status['why']
  if started:
    return "Checked when parked"
  return "Looking" if assist_on else "Not on this comma"


def can_request_map(status: dict | None, started: bool) -> bool:
  return not started and (status or {}).get('state') not in ('downloading', 'packing', 'area')


def request_map(params) -> None:
  params.put_bool(PARAM_REQUEST, True, block=True)
  params.remove(PARAM_STATUS)


def toggle_assist(params, on: bool) -> None:
  params.put_bool(PARAM_ASSIST, on, block=True)
