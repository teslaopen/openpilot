import json
import os
import time

import numpy as np
import raylib_nb as rl
from openpilot.common import qrcode
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.layouts.settings.nap_tabs import default_of
from openpilot.selfdrive.ui.lib import settings_backup as sb
from openpilot.selfdrive.ui.mici.widgets.qr import CodeDialog
from openpilot.selfdrive.ui.widgets.code_page import CodePage
from openpilot.system.ui.lib.application import gui_app
from opendbc.car.tesla.preap.nap_params import NAPParamKeys as K

KEYS = sb.backup_keys(K, ["DrivingLaneOffsetCm"])


class TestCopy(OpenpilotTestCase):
  def setUp(self):
    super().setUp()
    self.params = Params()
    if os.path.exists(sb.copy_path()):
      os.remove(sb.copy_path())

  def test_the_file_brings_them_to_another_comma(self):
    self.params.put_bool(K.QUICK_CONTROLS, True, block=True)
    self.params.put("DrivingLaneOffsetCm", -20, block=True)
    assert sb.store_copy(self.params, sb.make_backup(self.params, KEYS))
    assert not sb.saved_copy(self.params)[2]
    for key in (K.QUICK_CONTROLS, "DrivingLaneOffsetCm", sb.BACKUP_PARAM):  # as after a reset, with the file put there again
      self.params.remove(key)
    backup, errors, from_file = sb.saved_copy(self.params)
    assert from_file and not errors
    sb.apply_backup(self.params, backup, KEYS)
    deadline = time.monotonic() + 5  # these writes are not blocking
    while (not self.params.get_bool(K.QUICK_CONTROLS) or self.params.get("DrivingLaneOffsetCm") != -20) and time.monotonic() < deadline:
      time.sleep(0.01)
    assert self.params.get_bool(K.QUICK_CONTROLS) and self.params.get("DrivingLaneOffsetCm") == -20

  def test_a_damaged_file_never_hides_a_good_copy(self):
    sb.store_copy(self.params, sb.make_backup(self.params, KEYS))
    for text in (b"{", b"\xff\xfe", b"x" * 100000, b""):
      with open(sb.copy_path(), "wb") as f:
        f.write(text)
      backup, _, from_file = sb.saved_copy(self.params)
      assert backup is not None and not from_file
    self.params.remove(sb.BACKUP_PARAM)
    with open(sb.copy_path(), "wb") as f:
      f.write(b"{")
    assert sb.saved_copy(self.params)[0] is None

  def test_the_code_holds_what_was_changed_and_no_warning(self):
    self.params.put_bool(K.QUICK_CONTROLS, True, block=True)
    self.params.put_bool(K.STATUS_LINE, False, block=True)  # as installed
    self.params.put_bool(K.SIGNAL_LANE_CHANGE, True, block=True)
    self.params.put_bool("DriverMonitoringEnabled", False, block=True)
    text = sb.share_text(self.params, KEYS, default_of(self.params))
    assert json.loads(text)["settings"] == {K.QUICK_CONTROLS: True}
    backup, errors = sb.parse_backup(text)
    assert backup is not None and not errors

  def test_all_of_them_still_fit_and_can_be_read(self):
    for key in KEYS:
      value = default_of(self.params)(key)
      if isinstance(value, bool):
        self.params.put_bool(key, not value, block=True)
      elif isinstance(value, int):
        self.params.put(key, value + 1, block=True)
    text = sb.share_text(self.params, KEYS, default_of(self.params))
    if not rl.is_window_ready():
      gui_app.init_window("test")
    page, dialog = CodePage("My settings", ["words"], text), CodeDialog("my settings", "scan", text)
    assert page._texture is not None and dialog._texture is not None
    raw = text.encode()
    version = next(v for v in range(1, 41) if 20 + len(raw) * 8 <= qrcode._capacity(v) * 8)
    assert qrcode.decode_matrix(np.array(qrcode._Qr(version, raw).modules, dtype=bool)) == text
