import copy
import json
import os
import random

from openpilot.common.test import OpenpilotTestCase
from openpilot.cereal import log
from opendbc.car.structs import car
from openpilot.cereal.messaging import SubMaster
from openpilot.common.basedir import BASEDIR
from openpilot.common.params import Params
from openpilot.selfdrive.selfdrived.events import Alert, EVENTS, ET
from openpilot.selfdrive.selfdrived.alertmanager import set_offroad_alert
from openpilot.selfdrive.test.process_replay.process_replay import CONFIGS

AlertSize = log.SelfdriveState.AlertSize

OFFROAD_ALERTS_PATH = os.path.join(BASEDIR, "openpilot/selfdrive/selfdrived/alerts_offroad.json")

# TODO: add callback alerts
ALERTS = []
for event_types in EVENTS.values():
  for alert in event_types.values():
    ALERTS.append(alert)


class TestAlerts(OpenpilotTestCase):

  @classmethod
  def setup_class(cls):
    with open(OFFROAD_ALERTS_PATH) as f:
      cls.offroad_alerts = json.loads(f.read())

      # Create fake objects for callback
      cls.CS = car.CarState.new_message()
      cls.CP = car.CarParams.new_message()
      cfg = [c for c in CONFIGS if c.proc_name == 'selfdrived'][0]
      cls.sm = SubMaster(cfg.pubs)

  def test_events_defined(self):
    # Ensure all events in capnp schema are defined in events.py
    events = log.OnroadEvent.EventName.schema.enumerants

    for name, e in events.items():
      if not name.endswith("DEPRECATED"):
        fail_msg = f"{name} @{e} not in EVENTS"
        assert e in EVENTS.keys(), fail_msg

  def test_alert_sanity_check(self):
    for event_types in EVENTS.values():
      for event_type, a in event_types.items():
        # TODO: add callback alerts
        if not isinstance(a, Alert):
          continue

        if a.alert_size == AlertSize.none:
          assert len(a.alert_text_1) == 0
          assert len(a.alert_text_2) == 0
        elif a.alert_size == AlertSize.small:
          assert len(a.alert_text_1) > 0
          assert len(a.alert_text_2) == 0
        elif a.alert_size == AlertSize.mid:
          assert len(a.alert_text_1) > 0
          assert len(a.alert_text_2) > 0
        else:
          assert len(a.alert_text_1) > 0

        assert a.duration >= 0.

        if event_type not in (ET.WARNING, ET.PERMANENT, ET.PRE_ENABLE):
          assert a.creation_delay == 0.

  def test_tesla_hw1_blocked_alert(self):
    # On AP1 this event means neither system is steering while cruise still runs
    # (Tesla's steering request came after openpilot was chosen); every other car keeps upstream wording
    event = EVENTS[log.OnroadEvent.EventName.invalidLkasSetting]

    def texts(brand, fingerprint):
      CP = car.CarParams.new_message()
      CP.brand = brand
      CP.carFingerprint = fingerprint
      callbacks = [event[et] for et in (ET.PERMANENT, ET.NO_ENTRY)]
      alerts = [c(CP, self.CS, self.sm, False, 0, None) for c in callbacks if not isinstance(c, Alert)]
      assert len(alerts) == 2
      return [(a.alert_text_1, a.alert_text_2) for a in alerts]

    for fingerprint in ("TESLA_MODEL_S_HW1", "TESLA_MODEL_X_HW1"):
      permanent, no_entry = texts("tesla", fingerprint)
      assert permanent == ("Nothing Is Steering", "Cancel cruise now")
      assert set(no_entry) == set(permanent)  # mici swaps the two lines
      assert len(permanent[0]) + len(permanent[1]) <= 40  # one glance: hazard, then the one action

    permanent, no_entry = texts("tesla", "TESLA_MODEL_3")
    assert permanent == ("Invalid LKAS setting", "Switch to Traffic-Aware Cruise Control to engage")
    assert "Invalid LKAS setting" in no_entry

    permanent, _ = texts("mazda", "MAZDA_CX5")
    assert permanent == ("Invalid LKAS setting", "Enable your car's LKAS to engage")

  def test_offroad_alerts(self):
    params = Params()
    for a in self.offroad_alerts:
      # set the alert
      alert = copy.copy(self.offroad_alerts[a])
      set_offroad_alert(a, True)
      alert['extra'] = ''
      assert alert == params.get(a)

      # then delete it
      set_offroad_alert(a, False)
      assert params.get(a) is None

  def test_offroad_alerts_extra_text(self):
    params = Params()
    for i in range(50):
      # set the alert
      a = random.choice(list(self.offroad_alerts))
      alert = self.offroad_alerts[a]
      set_offroad_alert(a, True, extra_text="a"*i)

      written_alert = params.get(a)
      assert "a"*i == written_alert['extra']
      assert alert["text"] == written_alert['text']
