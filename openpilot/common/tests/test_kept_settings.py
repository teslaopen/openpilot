import json
import os

from openpilot.common import kept_settings
from openpilot.common.kept_settings import ASK_AGAIN, PUT_BACK, K, SettingsKeeper, alert_text, behind_a_warning, put_back, save
from openpilot.common.params import ParamKeyFlag, ParamKeyType, Params
from openpilot.common.test import OpenpilotTestCase

RESTART = ParamKeyFlag.CLEAR_ON_MANAGER_START


def other_value(params, key):
  """Something else than what a new installation has"""
  default = params.get_default_value(key)
  return {
    ParamKeyType.BOOL: lambda: not default, ParamKeyType.INT: lambda: (default or 0) + 1, ParamKeyType.FLOAT: lambda: (default or 0.) + 1.,
    ParamKeyType.STRING: lambda: f"{default}x", ParamKeyType.JSON: lambda: {"a": 1},
  }[params.get_type(key)]()


class TestKeptSettings(OpenpilotTestCase):
  def setup_method(self):
    self.params = Params()
    self.params.clear_all()
    self.file = kept_settings._path(self.params)
    if os.path.exists(self.file):
      os.unlink(self.file)

  def teardown_method(self):
    if os.path.exists(self.file):
      os.unlink(self.file)

  def older_version(self, *unknown):
    """What its start does with settings it has never heard of (Params::clearAll)"""
    for key in unknown:
      os.unlink(self.params.get_param_path(key))

  def start(self):
    """This version starts, as in manager_init"""
    self.params.clear_all(RESTART)
    return put_back(self.params)

  def test_a_start_deletes_what_it_does_not_know(self):
    path = self.params.get_param_path("NAPSomethingNewer")
    with open(path, "w") as f:
      f.write("1")
    self.params.clear_all(RESTART)
    assert not os.path.exists(path)
    self.params.put("DrivingAccelProfile", 1, block=True)
    save(self.params)
    self.params.clear_all(RESTART)
    assert os.path.exists(self.file)  # and not this

  def test_every_setting_has_its_place(self):
    all_keys = {v for name, v in vars(K).items() if not name.startswith("_")}
    assert not set(PUT_BACK) & set(ASK_AGAIN)
    assert all_keys <= {*PUT_BACK, *ASK_AGAIN}, all_keys - {*PUT_BACK, *ASK_AGAIN}
    assert set(ASK_AGAIN) == {k for k in all_keys if behind_a_warning(k)}

  def test_every_setting_survives(self):
    """A restart, an update, and an older version that knows none of them"""
    values = {key: other_value(self.params, key) for key in (*PUT_BACK, *ASK_AGAIN)}
    for key, value in values.items():
      self.params.put(key, value, block=True)
    save(self.params)
    assert self.start() == ([], [])
    assert {key: self.params.get(key) for key in values} == values

    self.older_version(*values)
    back, again = self.start()
    assert set(back) == set(PUT_BACK) and set(again) == set(ASK_AGAIN)
    for key, value in values.items():
      assert self.params.get(key) == (value if key in PUT_BACK else None), key

  def test_only_what_is_missing(self):
    self.params.put("DrivingAccelProfile", 2, block=True)
    self.params.put("NAPFollowDistance", 3, block=True)
    save(self.params)
    self.older_version("DrivingAccelProfile")
    self.params.put("NAPFollowDistance", 7, block=True)  # changed there
    assert self.start() == (["DrivingAccelProfile"], [])
    assert (self.params.get("DrivingAccelProfile"), self.params.get("NAPFollowDistance")) == (2, 7)

  def test_nothing_to_say_when_all_was_as_installed(self):
    for key in (*PUT_BACK, *ASK_AGAIN):
      if (default := self.params.get_default_value(key)) is not None:
        self.params.put(key, default, block=True)
    save(self.params)
    self.older_version("DrivingAccelProfile", K.NEW_MENUS)
    assert self.start() == ([], [])

  def test_an_older_version_with_this_keeps_what_it_does_not_know(self):
    with open(self.file, "w") as f:
      json.dump({"NAPSomethingNewer": 3, "DrivingAccelProfile": 1}, f)
    self.params.put("DrivingAccelProfile", 2, block=True)
    assert save(self.params) == {"NAPSomethingNewer": 3, "DrivingAccelProfile": 2}

  def test_another_form_and_a_damaged_file(self):
    for text, back, again in ((json.dumps({"DrivingAccelProfile": "two", K.NEW_MENUS: 3}), [], {"DrivingAccelProfile", K.NEW_MENUS}),
                              ("{", [], set()), ("[1]", [], set()),
                              ("\xff\x00", [], set()), (json.dumps({"NAPSomethingNewer": 1}), [], set())):
      self.params.clear_all()
      with open(self.file, "w") as f:
        f.write(text)
      result = put_back(self.params)
      assert (result[0], set(result[1])) == (back, again)

  def test_written_only_when_something_changed(self):
    self.params.put("DrivingAccelProfile", 2, block=True)
    keeper = SettingsKeeper(self.params)
    keeper.update(100.)
    first = os.stat(self.file).st_ino
    for t in range(101, 300):
      keeper.update(float(t))
    assert os.stat(self.file).st_ino == first
    self.params.put("DrivingAccelProfile", 1, block=True)
    keeper.update(301.)
    assert json.load(open(self.file))["DrivingAccelProfile"] == 1

  def test_never_stops_the_start(self):
    os.mkdir(self.file)
    try:
      keeper = SettingsKeeper(self.params)
      keeper.start()
      keeper.save()
    finally:
      os.rmdir(self.file)

  def test_the_home_screen_says_it(self):
    warned = next(iter(ASK_AGAIN), None)
    self.params.put("DrivingAccelProfile", 2, block=True)
    if warned:
      self.params.put_bool(warned, True, block=True)
    save(self.params)
    self.older_version("DrivingAccelProfile", *ASK_AGAIN and [warned])
    SettingsKeeper(self.params).start()
    extra = self.params.get(kept_settings.ALERT)["extra"]
    assert extra == "One of your settings came back." + (f" As installed again, choose anew: {ASK_AGAIN[warned]}." if warned else "")
    assert not warned or not self.params.get_bool(warned)
    assert alert_text(["DrivingAccelProfile", K.NEW_MENUS], []) == "2 of your settings came back."
