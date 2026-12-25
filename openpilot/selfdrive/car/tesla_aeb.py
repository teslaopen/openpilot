"""Tesla Model S HW1 stock AEB option (teslaopen ap1-1.0).

Verified mechanism (opendbc, JackStromberg HW1 port):
  * The Autopilot camera sends DAS_control (0x2b9, bus 2). Its
    DAS_aebEvent field is 1 while stock AEB is active
    (opendbc/dbc/tesla_can.dbc, VAL_ 697).
  * Panda safety (opendbc/safety/modes/tesla.h, tesla_fwd_hook) blocks the
    camera's DAS_control only when openpilot longitudinal control is on
    AND stock AEB is not active. During an AEB event the camera frame is
    forwarded to the car, and tesla_tx_hook refuses openpilot's own
    DAS_control. That forwarding is what keeps stock AEB working in
    alpha longitudinal; in stock-TACC mode DAS_control is always
    forwarded, so AEB is naturally untouched.
  * Turning this option OFF therefore means: set the
    TeslaSafetyFlags.STOCK_AEB_DISABLED safety-param bit so panda blocks
    the camera's DAS_control even during an AEB event. Panda still
    refuses any openpilot DAS_control with a non-zero aebEvent and still
    refuses openpilot longitudinal TX while the camera reports
    AEB_ACTIVE, so this never lets openpilot command AEB and never
    weakens the TX checks; it only stops forwarding the camera's AEB
    request. Whether that fully disables Tesla-side AEB on HW1 (e.g. any
    parallel path) is NOT proven on a car; see AP1.md.

Default is AEB ON (stock behaviour). The bit is only ever set for the
HW1 Model S with openpilot longitudinal control actually active, and is
cleared in every other case so a stale cached CarParams cannot carry it
into a stock-TACC or non-HW1 drive.
"""
from opendbc.car.tesla.values import TeslaSafetyFlags

# From opendbc, so an opendbc without this bit fails at import instead of setting some other safety bit.
STOCK_AEB_DISABLED_FLAG = int(TeslaSafetyFlags.STOCK_AEB_DISABLED)
HW1_FINGERPRINT = "TESLA_MODEL_S_HW1"
PARAM_TESLA_STOCK_AEB_ENABLED = "TeslaStockAebEnabled"


def stock_aeb_enabled(params) -> bool:
  """The setting, on if it was never saved or can't be read. Params.get_bool
  returns False for a setting that isn't there, which would turn AEB off."""
  try:
    return params.get(PARAM_TESLA_STOCK_AEB_ENABLED, return_default=True) is not False
  except Exception:
    return True


def apply_stock_aeb_option(cp, aeb_enabled: bool) -> bool:
  """Set/clear the AEB-disabled safety bit on CarParams `cp` in place.

  Returns True if the bit ended up set (AEB forwarding disabled).
  Duck-typed on purpose so it is unit-testable without cereal.
  """
  disable = (not aeb_enabled
             and getattr(cp, "carFingerprint", None) == HW1_FINGERPRINT
             and bool(getattr(cp, "openpilotLongitudinalControl", False))
             and not bool(getattr(cp, "dashcamOnly", False)))
  configs = list(getattr(cp, "safetyConfigs", []) or [])
  for cfg in configs:
    if disable:
      cfg.safetyParam = int(cfg.safetyParam) | STOCK_AEB_DISABLED_FLAG
    else:
      cfg.safetyParam = int(cfg.safetyParam) & ~STOCK_AEB_DISABLED_FLAG
  return bool(disable and configs)
