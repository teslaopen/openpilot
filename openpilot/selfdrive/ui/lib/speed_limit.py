"""What the screens say about speed limit assist, shared by both."""
import time

from openpilot.common.constants import CV
from openpilot.selfdrive.speedlimit import PARAM_ASSIST, PARAM_REQUEST, PARAM_STATUS

STALE_S = 5.0
WHY_NOT_KNOWN = {'noMap': ('no', 'map'), 'noGps': ('no', 'GPS')}
MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def road_limit(sm) -> tuple[float, tuple[str, str]]:
  """(limit in m/s or 0, why there is none, in two short lines). A held one counts: see is_held."""
  if not sm.seen['speedLimitMap'] or time.monotonic() - sm.recv_time['speedLimitMap'] > STALE_S:
    return 0.0, WHY_NOT_KNOWN['noMap']
  msg = sm['speedLimitMap']
  return msg.speedLimit, WHY_NOT_KNOWN.get(str(msg.status), ('not', 'known'))


def is_held(sm) -> bool:
  """The limit isn't this road's: it is the last one, or the speed the driver went on to."""
  return road_limit(sm)[0] > 0 and str(sm['speedLimitMap'].status) == 'held'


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


def read_map_status(params) -> dict | None:
  return params.get(PARAM_STATUS)


def can_request_map(status: dict | None, started: bool) -> bool:
  return not started and (status or {}).get('state') not in ('downloading', 'packing', 'area')


def request_map(params) -> None:
  params.put_bool(PARAM_REQUEST, True, block=True)
  params.remove(PARAM_STATUS)


def toggle_assist(params, on: bool) -> None:
  params.put_bool(PARAM_ASSIST, on, block=True)
