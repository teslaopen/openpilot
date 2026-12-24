import threading

from openpilot.common.test import OpenpilotTestCase
from openpilot.cereal import log, messaging
from openpilot.cereal.messaging import SubMaster, PubMaster
from openpilot.selfdrive.ui.soundd import SELFDRIVE_STATE_TIMEOUT, check_selfdrive_timeout_alert

AudibleAlert = log.SelfdriveState.AudibleAlert


class TestSoundd(OpenpilotTestCase):
  def test_check_selfdrive_timeout_alert(self, mocker):
    sm = SubMaster(['selfdriveState'])
    pm = PubMaster(['selfdriveState'])

    cs = messaging.new_message('selfdriveState')
    cs.selfdriveState.enabled = True
    threading.Timer(0.01, pm.send, args=("selfdriveState", cs)).start()
    sm.update(100)
    assert sm.updated['selfdriveState']

    sm.recv_time['selfdriveState'] = 0
    clock = mocker.patch("openpilot.selfdrive.ui.soundd.time.monotonic", return_value=SELFDRIVE_STATE_TIMEOUT)
    assert not check_selfdrive_timeout_alert(sm)

    clock.return_value = SELFDRIVE_STATE_TIMEOUT + 0.1
    assert check_selfdrive_timeout_alert(sm)

    clock.return_value = SELFDRIVE_STATE_TIMEOUT + 10
    assert not check_selfdrive_timeout_alert(sm)

  # TODO: add test with micd for checking that soundd actually outputs sounds

  def test_brake_now_starts_at_full_volume(self):
    from openpilot.selfdrive.selfdrived.events import EVENTS, ET, EventName
    from openpilot.selfdrive.ui.soundd import CRITICAL_MAX, INSTANT_MAX_ALERT_TYPES, MAX_VOLUME, MIN_VOLUME, Soundd
    assert "preapBrakeNow/permanent" in INSTANT_MAX_ALERT_TYPES
    sound = EVENTS[EventName.preapBrakeNow][ET.PERMANENT].audible_alert

    s = Soundd()
    s.update_alert(sound)
    assert s.current_volume == MIN_VOLUME  # other critical alerts still ramp up

    s = Soundd()
    s.update_alert(sound, instant_max=True)
    assert s.current_volume == MAX_VOLUME and s.current_sound == CRITICAL_MAX
    first = s.get_sound_data(4096)
    s.update_alert(sound, instant_max=True)  # repeats must not restart the sound
    assert s.current_sound_frame == 4096 and abs(first).max() > 0

  def test_brake_now_is_not_interrupted_when_cruise_drops(self):
    # beep, then the loudest sound. Cruise being cancelled only adds alerts of
    # lower priority, so selfdrived keeps publishing the same one.
    from openpilot.selfdrive.selfdrived.events import EVENTS, ET, EventName
    from openpilot.selfdrive.ui.soundd import CRITICAL_MAX, MAX_VOLUME, Soundd
    beep, loud = (EVENTS[EventName.preapBrakeNow][t].audible_alert for t in (ET.WARNING, ET.PERMANENT))
    s = Soundd()
    for _ in range(10):
      s.update_alert(beep)
      s.get_sound_data(1024)
    assert s.current_volume < MAX_VOLUME
    for i in range(1, 40):
      s.update_alert(loud, instant_max=True)
      assert s.current_volume == MAX_VOLUME and s.current_sound == CRITICAL_MAX
      assert abs(s.get_sound_data(1024)).max() >= 0 and s.current_sound_frame == 1024 * i  # never restarts

  def test_regen_alarm_volume_per_choice(self):
    # through get_audible_alert, as soundd runs it: loudest at once when chosen, never for a low sound
    # or for another alert heard behind the banner
    from openpilot.selfdrive.ui.soundd import CRITICAL_MAX, MAX_VOLUME, MIN_VOLUME, Soundd

    def play(alert_type, sound):
      state = log.SelfdriveState.new_message(alertType=alert_type, alertSound=sound)
      s = Soundd()
      s.get_audible_alert(type("SM", (), {"updated": {"selfdriveState": True}, "__getitem__": lambda _, k: state})())
      return s.current_sound, s.current_volume

    for alert_type in ("preapBrakeSoon/warning", "preapBrakeNow/warning", "preapBrakeNow/permanent"):
      assert play(alert_type, AudibleAlert.warningSoft) == (CRITICAL_MAX, MAX_VOLUME)
      for sound in (AudibleAlert.preAlert, AudibleAlert.prompt, AudibleAlert.warningImmediateUser, AudibleAlert.warningImmediateSystem):
        assert play(alert_type, sound) == (sound, MIN_VOLUME)
      assert play(alert_type, AudibleAlert.none)[0] == AudibleAlert.none
    assert play("fcw/permanent", AudibleAlert.warningSoft) == (AudibleAlert.warningSoft, MIN_VOLUME)
