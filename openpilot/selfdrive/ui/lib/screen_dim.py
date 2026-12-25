"""Darker screen at night while driving, off by default. Anything the comma has to say gets the normal brightness."""
import numpy as np

NIGHT_DIM = (1.0, 0.7, 0.45)  # off, darker, darkest
NIGHT_DIM_LABELS = ("Normal", "Darker", "Darkest")
# ui_state.light_sensor, see calm.py: a lit street at night is 85 to 95, daylight above 99
DARK, LIGHT = 93.0, 98.0


def clamp_night_dim(value) -> int:
  return value if value in range(len(NIGHT_DIM)) else 0


def night_dim_factor(setting: int, light_sensor: float) -> float:
  """What to multiply the brightness with: full effect in the dark, none in daylight or without a camera."""
  if light_sensor < 0:
    return 1.0
  return float(np.interp(light_sensor, [DARK, LIGHT], [NIGHT_DIM[clamp_night_dim(setting)], 1.0]))
