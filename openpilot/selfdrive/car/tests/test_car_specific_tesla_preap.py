"""Tesla Pre-AP specific events — pedalNotCalibrated gate.

CarSpecificEvents must raise pedalNotCalibrated only when:
  carFingerprint == TESLA_MODEL_S_PREAP  (pre-AP car)
  and not pcmCruise                      (openpilot longitudinal)
  and nap_conf.use_pedal                 (pedal box fitted — NOT stalk
                                          cruise-tap following, which has
                                          no pedal to calibrate)
  and nap_conf.pedal_calibrated is False (calibration not trusted)
"""
from unittest.mock import PropertyMock, patch  # noqa: TID251

from opendbc.car.structs import car
from openpilot.cereal import log

from openpilot.selfdrive.car.car_events import CarEvents as CarSpecificEvents


EventName = log.OnroadEvent.EventName
NAP_CONF_PATH = "opendbc.car.tesla.preap.nap_conf.NAPConf.pedal_calibrated"
NAP_USE_PEDAL_PATH = "opendbc.car.tesla.preap.nap_conf.NAPConf.use_pedal"


def _make_cp(*, fingerprint="TESLA_MODEL_S_PREAP", brand="tesla", pcm_cruise=False,
             op_long=True):
  cp = car.CarParams.new_message()
  cp.carFingerprint = fingerprint
  cp.brand = brand
  cp.pcmCruise = pcm_cruise
  cp.openpilotLongitudinalControl = op_long
  return cp


def _make_cs():
  cs = car.CarState.new_message()
  cs.cruiseState.available = True
  cs.gearShifter = "drive"
  return cs


def _run(cp, calibrated, use_pedal=True):
  with patch(NAP_CONF_PATH, new_callable=PropertyMock, return_value=calibrated), \
       patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=use_pedal):
    ce = CarSpecificEvents(cp)
    events = ce.update(_make_cs(), _make_cs(), car.CarControl.new_message())
  return events.names


def test_fires_in_preap_pedal_mode_when_uncalibrated():
  cp = _make_cp(pcm_cruise=False, op_long=True)
  assert EventName.pedalNotCalibrated in _run(cp, calibrated=False)


def test_silent_in_preap_pedal_mode_when_calibrated():
  cp = _make_cp(pcm_cruise=False, op_long=True)
  assert EventName.pedalNotCalibrated not in _run(cp, calibrated=True)


def test_silent_in_preap_nopedal_mode_even_when_uncalibrated():
  # no-pedal mode doesn't use the Comma Pedal; calibration is irrelevant
  cp = _make_cp(pcm_cruise=True, op_long=False)
  assert EventName.pedalNotCalibrated not in _run(cp, calibrated=False)


def test_silent_on_non_preap_tesla():
  cp = _make_cp(fingerprint="TESLA_MODEL_3", pcm_cruise=False, op_long=True)
  assert EventName.pedalNotCalibrated not in _run(cp, calibrated=False)


def test_silent_on_non_tesla_brand():
  cp = _make_cp(fingerprint="HONDA_CIVIC_2022", brand="honda", pcm_cruise=True, op_long=False)
  assert EventName.pedalNotCalibrated not in _run(cp, calibrated=False)


def test_silent_in_stalk_following_mode_no_pedal():
  # Regression: stalk cruise-tap following sets pcmCruise=False +
  # openpilotLongitudinalControl=True with NO pedal box. It must not
  # demand pedal calibration ("there is no pedal to calibrate").
  cp = _make_cp(pcm_cruise=False, op_long=True)
  assert EventName.pedalNotCalibrated not in _run(cp, calibrated=False, use_pedal=False)


def test_cruise_off_warns_in_stalk_following_mode():
  # Following steps the set speed of a running stock cruise. With cruise off it
  # can do nothing, and the driver must be told.
  cp = _make_cp(pcm_cruise=False, op_long=True)
  cs = _make_cs()
  for not_armed, use_pedal, expected in ((True, False, True), (False, False, False), (True, True, False)):
    cs.teslaCCNotArmed = not_armed
    with patch(NAP_CONF_PATH, new_callable=PropertyMock, return_value=True), \
         patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=use_pedal):
      names = CarSpecificEvents(cp).update(cs, _make_cs(), car.CarControl.new_message()).names
    assert (EventName.teslaCCNotArmed in names) == expected


def test_refused_cruise_replaces_the_pull_twice_advice():
  cs = _make_cs()
  cs.teslaCCNotArmed = cs.preapCruiseRefused = True
  with patch(NAP_CONF_PATH, new_callable=PropertyMock, return_value=True), \
       patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=False):
    names = CarSpecificEvents(_make_cp()).update(cs, _make_cs(), car.CarControl.new_message()).names
  assert EventName.preapCruiseRefused in names and EventName.teslaCCNotArmed not in names


def test_refused_cruise_names_a_fault_of_the_car():
  from openpilot.selfdrive.selfdrived.events import EVENTS, ET
  alert = EVENTS[EventName.preapCruiseRefused][ET.PERMANENT]
  cs = _make_cs()
  texts = []
  for state in (0, 1, 5, 6):  # DI_cruiseState
    cs.preapCarCruise = state
    texts.append(alert(_make_cp(), cs, None, False, 0, None).alert_text_1)
  assert "Fault" not in texts[0] + texts[1] and "Fault" in texts[2] and "Fault" in texts[3]


def test_a_car_that_ignores_our_steps_is_named():
  from openpilot.selfdrive.selfdrived.events import EVENTS, ET
  cs = _make_cs()
  cs.preapNotAnswering = True
  cs.cruiseState.speed = 31 * 0.44704
  with patch(NAP_CONF_PATH, new_callable=PropertyMock, return_value=True), \
       patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=False):
    names = CarSpecificEvents(_make_cp()).update(cs, _make_cs(), car.CarControl.new_message()).names
  assert EventName.preapNotAnswering in names
  alert = EVENTS[EventName.preapNotAnswering][ET.WARNING](_make_cp(), cs, None, False, 0, None)
  assert "31" in alert.alert_text_1


def test_no_speed_warns_in_every_mode():
  cs = _make_cs()
  cs.preapNoSpeed = True
  for kw in ({"pcm_cruise": True, "op_long": False}, {}):
    with patch(NAP_CONF_PATH, new_callable=PropertyMock, return_value=True), \
         patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=False):
      names = CarSpecificEvents(_make_cp(**kw)).update(cs, _make_cs(), car.CarControl.new_message()).names
    assert EventName.preapNoSpeed in names


def test_brake_now_turns_loud_one_second_into_missing_deceleration():
  from openpilot.selfdrive.selfdrived.events import DT_CTRL, ET, Events
  loud = log.SelfdriveState.AudibleAlert.warningSoft
  events, started = Events(), None
  for i in range(300):
    events.clear()
    events.add(EventName.preapBrakeNow)
    best = max(events.create_alerts([ET.WARNING, ET.PERMANENT]), key=lambda a: a.priority)
    if best.audible_alert == loud:
      started = i * DT_CTRL
      break
  # the event itself starts after 0.5 s of missing deceleration (stalk_acc.py)
  assert started is not None and abs(started - 0.5) < 0.05
  assert best.alert_type == "preapBrakeNow/permanent"


def _alerts(frames, fields=("preapBrakeNow", "preapCruiseDropped", "teslaCCNotArmed")):
  """Alert shown each frame for these CarState flags."""
  from openpilot.selfdrive.selfdrived.alertmanager import AlertManager
  from openpilot.selfdrive.selfdrived.events import ET, Events
  ce, events, am, shown = CarSpecificEvents(_make_cp(pcm_cruise=False, op_long=True)), Events(), AlertManager(), []
  with patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=False):
    for i, values in enumerate(frames):
      cs = _make_cs()
      for field, value in zip(fields, values, strict=True):
        setattr(cs, field, value)
      events.clear()
      events.add_from_msg(ce.update(cs, _make_cs(), car.CarControl.new_message()).to_msg())
      am.add_many(i, events.create_alerts([ET.PERMANENT, ET.WARNING]))
      am.process_alerts(i, set())
      shown.append(am.current_alert)
  return shown


def test_alarm_escalates_and_our_own_cruise_cancel_does_not_interrupt_it():
  # quiet beep, loudest sound 0.5 s later, cruise cancelled in between or after
  for drop_at in (10, 80):
    shown = _alerts([(True, i >= drop_at, False) for i in range(300)])
    types = [a.alert_type for a in shown]
    assert types[0] == "preapBrakeNow/warning"
    loud = types.index("preapBrakeNow/permanent")
    assert 48 <= loud <= 52
    assert set(types[:loud]) == {"preapBrakeNow/warning"} and set(types[loud:]) == {"preapBrakeNow/permanent"}


def test_calm_cue_before_the_alarm():
  sound = log.SelfdriveState.AudibleAlert
  fields = ("preapCruiseDropped", "preapBrakeSoon", "preapBrakeNow")
  shown = _alerts([(True, i >= 50, i >= 100) for i in range(300)], fields)
  assert shown[49].alert_type == "preapRegenOnly/warning"
  assert shown[60].alert_type == "preapBrakeSoon/warning" and shown[60].audible_alert == sound.preAlert
  # the alarm keeps its own timing
  assert shown[100].alert_type == "preapBrakeNow/warning" and shown[155].alert_type == "preapBrakeNow/permanent"


def test_cruise_dropped_alert_says_it_comes_back():
  shown = _alerts([(False, True, False)] * 10)[-1]
  assert shown.alert_type == "preapRegenOnly/warning"
  assert "Brake to stop" in shown.alert_text_2 and "by itself" in shown.alert_text_2
  assert "twice" in _alerts([(False, False, True)] * 10)[-1].alert_text_2


def test_the_driver_is_told_that_cruise_returns_after_a_stop():
  frames = [("waiting",)] * 20 + [("ready",)] * 20 + [("back",)] + [("none",)] * 100
  shown = [a.alert_type if a else "" for a in _alerts(frames, fields=("preapCruiseReturn",))]
  assert shown[10] == "preapCruiseWaiting/warning" and shown[39] == "preapCruiseReady/warning"
  assert shown[45] == shown[100] == "preapCruiseBack/warning"  # one frame of it stays for a few seconds


def test_why_cruise_stays_off_is_said():
  for state, name in (("slowingStop", "preapSlowingForStop"), ("slowingLead", "preapSlowingForCar")):
    shown = _alerts([(state,)] * 20, fields=("preapCruiseReturn",))[-1]
    assert shown.alert_type == f"{name}/warning" and "Slowing" in shown.alert_text_1
  # with the foot on the accelerator the car is not slowing with regen
  shown = _alerts([("ready", True, True)] * 20, fields=("preapCruiseReturn", "preapCruiseDropped", "gasPressed"))[-1]
  assert shown.alert_type == "preapCruiseReady/warning"


DOOR_FIELDS = ("preapHoodOpen", "preapDoorOpen", "preapHoodOpened", "preapDoorOpened")


def test_open_hood_and_door_only_warn():
  from openpilot.selfdrive.selfdrived.events import ET, EVENTS
  for field in DOOR_FIELDS:
    assert set(EVENTS[getattr(EventName, field)]) == {ET.PERMANENT}  # nothing here disengages or blocks
    cs = _make_cs()
    setattr(cs, field, True)
    names = CarSpecificEvents(_make_cp()).update(cs, _make_cs(), car.CarControl.new_message()).names
    assert getattr(EventName, field) in names and EventName.doorOpen not in names


def test_door_and_hood_alerts_never_delay_brake_now():
  fields = ("preapBrakeNow", *DOOR_FIELDS)
  # everything open before, during and after: the alarm looks the same as with nothing open
  for start in (0, 20, 60):
    alone = [a.alert_type for a in _alerts([(i >= 30, False, False, False, False) for i in range(200)], fields)]
    opened = [a.alert_type for a in _alerts([(i >= 30, *[i >= start] * 4) for i in range(200)], fields)]
    assert opened[30:] == alone[30:] and "preapBrakeNow/permanent" in opened


def test_opened_alert_is_heard_then_the_small_one_stays():
  sound = log.SelfdriveState.AudibleAlert
  for steady, opened in (("preapHoodOpen", "preapHoodOpened"), ("preapDoorOpen", "preapDoorOpened")):
    shown = _alerts([(True, i < 100) for i in range(300)], (steady, opened))
    assert shown[0].alert_type == f"{opened}/permanent" and shown[0].audible_alert != sound.none
    assert shown[-1].alert_type == f"{steady}/permanent" and shown[-1].audible_alert == sound.none
    assert shown[-1].alert_size == log.SelfdriveState.AlertSize.small


def test_first_brake_now_beep_is_never_swallowed():
  # soundd does not replay a sound that is already the current one
  from openpilot.selfdrive.selfdrived.events import ET, EVENTS
  beep = EVENTS[EventName.preapBrakeNow][ET.WARNING].audible_alert
  assert EVENTS[EventName.preapBrakeSoon][ET.WARNING].audible_alert != EVENTS[EventName.preapRegenOnly][ET.WARNING].audible_alert
  for name, et in ((EventName.preapRegenOnly, ET.WARNING), (EventName.preapBrakeSoon, ET.WARNING), (EventName.preapDoorOpened, ET.PERMANENT), (EventName.preapHoodOpened, ET.PERMANENT)):
    assert EVENTS[name][et].audible_alert != beep


GEARS = ("park", "reverse", "neutral", "drive", "unknown")


def _engage_and_shift(gear, start="drive", fingerprint="TESLA_MODEL_S_PREAP", **later):
  """Steering state after engaging in one gear and shifting to another, with the real state machine."""
  from openpilot.selfdrive.selfdrived.events import Events
  from openpilot.selfdrive.selfdrived.state import StateMachine
  cp, sm, prev, state = _make_cp(fingerprint=fingerprint, pcm_cruise=False, op_long=True), StateMachine(), _make_cs(), []
  prev.gearShifter = start
  ce, events = CarSpecificEvents(cp), Events()
  with patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=False):
    for i in range(600):  # 6 s, longer than a soft disable takes
      cs = _make_cs()
      cs.gearShifter = start if i < 100 else gear
      cs.cruiseState.enabled = i >= 50
      if i >= 200:
        for field, value in later.items():
          setattr(cs, field, value)
      events.clear()
      events.add_from_msg(ce.update(cs, prev, car.CarControl.new_message()).to_msg())
      state.append(sm.update(events))
      prev = cs
  return state


def test_steering_stays_on_in_every_gear():
  for start in GEARS[:-1]:
    for gear in GEARS:
      state = _engage_and_shift(gear, start)
      assert state[90] == (True, True), start        # engages in this gear
      assert set(state[100:]) == {(True, True)}, (start, gear)


def test_wheel_override_still_ends_it_in_every_gear():
  for gear in GEARS:
    state = _engage_and_shift(gear, steeringDisengage=True)
    assert state[199] == (True, True) and state[-1] == (False, False), gear


def test_other_teslas_still_disengage_outside_drive():
  for gear in ("park", "reverse", "neutral"):
    assert _engage_and_shift(gear, fingerprint="TESLA_MODEL_3")[-1][0] is False, gear


def test_gear_alerts():
  from openpilot.selfdrive.selfdrived.events import ET, EVENTS
  sound = log.SelfdriveState.AudibleAlert
  assert set(EVENTS[EventName.preapReverse]) == {ET.PERMANENT, ET.WARNING}
  assert set(EVENTS[EventName.preapGearUnknown]) == {ET.WARNING}
  assert EVENTS[EventName.preapReverse][ET.WARNING].audible_alert == sound.none
  # losing steering on the road without choosing to must be heard
  assert EVENTS[EventName.preapGearUnknown][ET.WARNING].audible_alert == sound.warningSoft
  for gear, expected in (("reverse", EventName.preapReverse), ("unknown", EventName.preapGearUnknown), ("park", None), ("neutral", None), ("drive", None)):
    cs = _make_cs()
    cs.gearShifter = gear
    names = CarSpecificEvents(_make_cp()).update(cs, _make_cs(), car.CarControl.new_message()).names
    assert {EventName.preapReverse, EventName.preapGearUnknown} & set(names) == ({expected} if expected else set())
    assert not {EventName.reverseGear, EventName.wrongGear} & set(names)
