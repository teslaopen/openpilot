"""The comma 4's page for the options that Tesla Open adds (common/options.py). The 3X's: layouts/settings/options.py."""

from openpilot.common.options import (
  OptionKeys as K,
)
from openpilot.selfdrive.ui.mici.widgets.button import BigParamControl
from openpilot.system.ui.widgets.scroller import NavScroller


class OptionsLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()
    self._scroller.add_widgets([
      BigParamControl("new menus", K.NEW_MENUS, description="On by default. All settings\nin eight groups.\nOff: the old settings pages."),
    ])
