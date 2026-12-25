from openpilot.common.kept_settings import ASK_AGAIN, PUT_BACK
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import TABS
from openpilot.selfdrive.ui.lib.settings_backup import WARNED_KEYS


def test_every_row_is_kept_and_a_warning_is_never_skipped():
  rows = {key: title for tab in TABS.values() for title, key in tab.items() if key}
  assert set(rows) <= {*PUT_BACK, *ASK_AGAIN}, set(rows) - {*PUT_BACK, *ASK_AGAIN}
  assert not WARNED_KEYS & set(PUT_BACK)
  for key, name in ASK_AGAIN.items():
    assert rows.get(key, name) == name
