"""What the settings pages of both commas say about the options of common/options.py."""
from openpilot.common.options import DEFAULTS, OptionKeys as K

RESET_WARNING = "Every option that Tesla Open adds goes back to how it was installed. This can't be undone."


def default_of(params):
  """key -> the value a new installation has."""
  return lambda key: DEFAULTS[key] if key in DEFAULTS else params.get_default_value(key)


NEW_MENUS = " ".join((
  "On by default. All settings in eight groups, with the ones that people change most on the first page and a search.",
  "Off: the old settings pages. The settings themselves are the same in both, and so are their warnings.",
))


RESET_KEYS = tuple(k for k in DEFAULTS if k != K.NEW_MENUS)  # the page the driver is on stays
