"""What was changed, on both commas. No drawing."""
from opendbc.car.tesla.preap.nap_params import DEFAULTS


def installed_value(params, key: str):
  """What a new installation has. A switch that has no default is off."""
  default = DEFAULTS[key] if key in DEFAULTS else params.get_default_value(key)
  return False if default is None and isinstance(params.get(key), bool) else default


def is_changed(params, key: str | None) -> bool:
  if not key:
    return False
  value, default = params.get(key, return_default=True), installed_value(params, key)
  return value is not None and default is not None and value != default
