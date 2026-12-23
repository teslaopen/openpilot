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


def _alerts(frames):
  """Alert shown each frame for (brake_now, cruise_dropped, not_armed) CarState flags."""
  from openpilot.selfdrive.selfdrived.alertmanager import AlertManager
  from openpilot.selfdrive.selfdrived.events import ET, Events
  ce, events, am, shown = CarSpecificEvents(_make_cp(pcm_cruise=False, op_long=True)), Events(), AlertManager(), []
  with patch(NAP_USE_PEDAL_PATH, new_callable=PropertyMock, return_value=False):
    for i, (brake_now, dropped, not_armed) in enumerate(frames):
      cs = _make_cs()
      cs.preapBrakeNow, cs.preapCruiseDropped, cs.teslaCCNotArmed = brake_now, dropped, not_armed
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


def test_cruise_dropped_alert_says_how_to_resume():
  shown = _alerts([(False, True, False)] * 10)[-1]
  assert shown.alert_type == "preapRegenOnly/warning"
  assert "Brake to stop" in shown.alert_text_2 and "twice" in shown.alert_text_2
  assert "twice" in _alerts([(False, False, True)] * 10)[-1].alert_text_2
