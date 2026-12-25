"""The NAPRegenAlarm setting: what is heard when regen won't be enough, and nothing else."""
import itertools

import pytest

from opendbc.car.tesla.preap.nap_params import (REGEN_ALARM_LOUD, REGEN_ALARM_LOW, REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_NO_SOUND, DEFAULTS,
                                                NAPParamKeys, clamp_regen_alarm, read_regen_alarm, regen_alarm_choice, save_regen_alarm)
from openpilot.cereal import log
from openpilot.common.params import ParamKeyFlag, Params
from openpilot.selfdrive.selfdrived.alertmanager import AlertManager
from openpilot.selfdrive.selfdrived.events import EVENTS, ET, Alert, EmptyAlert, Events
from openpilot.selfdrive.selfdrived.regen_alarm import REGEN_ALARM_TYPES, alert_sound

EventName = log.OnroadEvent.EventName
Sound = log.SelfdriveState.AudibleAlert
CHOICES = (REGEN_ALARM_LOUD, REGEN_ALARM_LOW_THEN_LOUD, REGEN_ALARM_LOW, REGEN_ALARM_NO_SOUND)


def drive(choice, frames):
  """(alert, sound) each frame, for the events in each frame, the way selfdrived does it."""
  events, am, out = Events(), AlertManager(), []
  for i, names in enumerate(frames):
    events.clear()
    for name in names:
      events.add(name)
    am.add_many(i, events.create_alerts([ET.PERMANENT, ET.WARNING]))
    am.process_alerts(i, set())
    out.append((am.current_alert, alert_sound(am.current_alert, am.best_alert(i, without=REGEN_ALARM_TYPES), choice)))
  return out


def heard(shown):
  return [s for s, _ in itertools.groupby(s for _, s in shown) if s != Sound.none]


# regen won't be enough from 0.2 s, brake now from 1 s
EMERGENCY = [[]] * 20 + [[EventName.preapBrakeSoon]] * 80 + [[EventName.preapBrakeNow]] * 300


def test_what_each_choice_sounds_like():
  assert heard(drive(REGEN_ALARM_LOUD, EMERGENCY)) == [Sound.preAlert, Sound.warningSoft]
  assert heard(drive(REGEN_ALARM_LOW_THEN_LOUD, EMERGENCY)) == [Sound.preAlert, Sound.prompt, Sound.warningSoft]
  assert heard(drive(REGEN_ALARM_LOW, EMERGENCY)) == [Sound.preAlert, Sound.prompt]
  assert heard(drive(REGEN_ALARM_NO_SOUND, EMERGENCY)) == []


def test_when_each_sound_starts():
  first = {c: next(i for i, (_, s) in enumerate(drive(c, EMERGENCY)) if s == Sound.warningSoft) for c in CHOICES[:2]}
  assert first[REGEN_ALARM_LOUD] == 100  # with the first frame of brake now, and not at get ready to brake
  assert 148 <= first[REGEN_ALARM_LOW_THEN_LOUD] <= 152  # 0.5 s into brake now

  now = [[EventName.preapBrakeNow]] * 200  # no time for the earlier cue
  assert drive(REGEN_ALARM_LOUD, now)[0][1] == Sound.warningSoft
  assert heard(drive(REGEN_ALARM_LOUD, [[EventName.preapBrakeSoon]] * 1000)) == [Sound.preAlert]  # regen does it after all
  assert heard(drive(REGEN_ALARM_LOW, now)) == [Sound.prompt]


def test_low_then_loud_sounds_exactly_as_the_alerts_say():
  assert all(sound == alert.audible_alert for alert, sound in drive(REGEN_ALARM_LOW_THEN_LOUD, EMERGENCY))


def test_the_screen_is_the_same_with_every_choice():
  screens = [[(a.alert_type, a.alert_text_1, a.alert_size, a.alert_status) for a, _ in drive(c, EMERGENCY)] for c in CHOICES]
  assert all(s == screens[0] for s in screens)
  assert {t for t, *_ in screens[0]} - {EmptyAlert.alert_type} == set(REGEN_ALARM_TYPES)


def test_no_other_alert_changes():
  for name, by_type in EVENTS.items():
    for event_type, alert in by_type.items():
      if not isinstance(alert, Alert) or name in (EventName.preapBrakeSoon, EventName.preapBrakeNow):
        continue
      alert.alert_type = f"{name}/{event_type}"
      assert all(alert_sound(alert, EmptyAlert, c) == alert.audible_alert for c in CHOICES)


def test_an_alert_hidden_by_the_banner_is_still_heard_without_our_sound():
  # the banner outranks driver monitoring on the screen. With our sound off, its sound must not go missing
  others = [n for n in (getattr(EventName, k, None) for k in EventName.schema.enumerants)
            if n is not None and isinstance(EVENTS.get(n, {}).get(ET.PERMANENT), Alert)
            and EVENTS[n][ET.PERMANENT].audible_alert in (Sound.promptDistracted, Sound.warningImmediateUser)]
  assert others
  for other in others:
    frames = [[EventName.preapBrakeNow, other]] * 200
    wanted = EVENTS[other][ET.PERMANENT].audible_alert
    for choice in (REGEN_ALARM_LOW, REGEN_ALARM_NO_SOUND):
      alert, sound = drive(choice, frames)[-1]
      assert alert.alert_type in REGEN_ALARM_TYPES or alert.audible_alert == wanted
      assert sound == wanted


def test_a_hidden_take_control_alarm_rises_as_usual():
  # soundd starts warningSoft at full volume for our alerts only
  shown = Alert("", "", log.SelfdriveState.AlertStatus.critical, log.SelfdriveState.AlertSize.mid, 5, 0, Sound.warningSoft, .5)
  shown.alert_type = REGEN_ALARM_TYPES[-1]
  assert alert_sound(shown, shown, REGEN_ALARM_NO_SOUND) == Sound.warningImmediateSystem


def test_the_default_is_the_loudest():
  for key in (NAPParamKeys.REGEN_ALARM, NAPParamKeys.REGEN_ALARM_ACCEPTED):  # also what Reset to Defaults writes
    assert DEFAULTS[key] == REGEN_ALARM_LOUD == Params().get_default_value(key)
  assert regen_alarm_choice(None, None) == REGEN_ALARM_LOUD


def test_unset_or_damaged_setting_is_the_loudest():
  for value in (None, "", "x", -1, 4, 99, 2.5, float("nan"), float("inf"), b"\xff"):
    assert clamp_regen_alarm(value) == REGEN_ALARM_LOUD
    assert all(regen_alarm_choice(value, c) == REGEN_ALARM_LOUD for c in CHOICES)
  assert [clamp_regen_alarm(c) for c in CHOICES] == list(CHOICES)
  assert clamp_regen_alarm("3") == REGEN_ALARM_NO_SOUND


def test_a_softer_choice_counts_only_with_its_own_warning_accepted():
  for saved in CHOICES:
    for accepted in (*CHOICES, None, "", 7):
      assert regen_alarm_choice(saved, accepted) == (saved if saved == accepted else REGEN_ALARM_LOUD)


@pytest.mark.parametrize("choice", CHOICES)
def test_saved_setting_survives_a_restart(choice):
  key, accepted = NAPParamKeys.REGEN_ALARM, NAPParamKeys.REGEN_ALARM_ACCEPTED
  params = Params()
  # saved before there was a warning, by a settings restore or by hand: the warning was never accepted
  params.remove(accepted)
  params.put(key, choice, block=True)
  assert read_regen_alarm(params) == REGEN_ALARM_LOUD

  save_regen_alarm(params, choice)
  params.clear_all(ParamKeyFlag.CLEAR_ON_MANAGER_START)
  params.clear_all(ParamKeyFlag.CLEAR_ON_OFFROAD_TRANSITION)
  assert read_regen_alarm(Params()) == choice
  for damaged in (key, accepted):
    save_regen_alarm(params, choice)
    for junk in (b"", b"abc", b"7"):
      with open(params.get_param_path(damaged), "wb") as f:
        f.write(junk)
      assert read_regen_alarm(Params()) == REGEN_ALARM_LOUD
    params.remove(damaged)
    assert read_regen_alarm(Params()) == REGEN_ALARM_LOUD
  params.remove(key)
  params.remove(accepted)
