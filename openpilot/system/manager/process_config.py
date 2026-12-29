import os
import operator
import platform

from opendbc.car.structs import car
from openpilot.common.params import Params
from openpilot.common.hardware import PC, COMMA_HARDWARE, HARDWARE
from openpilot.selfdrive.speedlimit import maps_folder
from openpilot.system.manager.process import PythonProcess, NativeProcess, DaemonProcess

WEBCAM = os.getenv("USE_WEBCAM") is not None

def driverview(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started or params.get_bool("IsDriverViewEnabled")

def notcar(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and CP.notCar

def iscar(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and not CP.notCar

def logging(started: bool, params: Params, CP: car.CarParams) -> bool:
  run = (not CP.notCar) or not params.get_bool("DisableLogging")
  return started and run

def ublox_available() -> bool:
  return os.path.exists('/dev/ttyHS0') and not os.path.exists('/persist/comma/use-quectel-gps')

def ublox(started: bool, params: Params, CP: car.CarParams) -> bool:
  use_ublox = ublox_available()
  if use_ublox != params.get_bool("UbloxAvailable"):
    params.put_bool("UbloxAvailable", use_ublox, block=True)
  return started and use_ublox

def joystick(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and params.get_bool("JoystickDebugMode")

def not_joystick(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and not params.get_bool("JoystickDebugMode")

def long_maneuver(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and params.get_bool("LongitudinalManeuverMode")

def lat_maneuver(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and params.get_bool("LateralManeuverMode")

def not_long_maneuver(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and not params.get_bool("LongitudinalManeuverMode")

def qcomgps(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and not ublox_available()

def always_run(started: bool, params: Params, CP: car.CarParams) -> bool:
  return True

def only_onroad(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started

def navigation(started: bool, params: Params, CP: car.CarParams) -> bool:
  return started and params.get_bool("NavigationEnabled")

def phone_page(started: bool, params: Params, CP: car.CarParams) -> bool:
  # Tesla Open: also while the car is off, to send a place before the drive
  return params.get_bool("NavigationEnabled") and params.get_bool("NavPhonePage")

def glass(started: bool, params: Params, CP: car.CarParams) -> bool:
  # Tesla Open: rain and other cars' lamps in the road camera, only for the pre-AP options that use it
  return started and CP.carFingerprint == "TESLA_MODEL_S_PREAP" and (params.get_bool("NAPAutoWipers") or params.get_bool("NAPAutoBeams"))

def speed_tests(started: bool, params: Params, CP: car.CarParams) -> bool:
  # Tesla Open: saves each speed test as it ends. Follow the car in front, no pedal
  return started and CP.carFingerprint == "TESLA_MODEL_S_PREAP" and CP.openpilotLongitudinalControl

def speed_limit(started: bool, params: Params, CP: car.CarParams) -> bool:
  # Tesla Open: the limit from the map, for speed limit assist and its button, and its stop signs. Nothing to do without a map unless one is on
  return speed_tests(started, params, CP) and (params.get_bool("NAPSpeedLimitAssist") or params.get_bool("NAPMapStopSigns") or os.path.isdir(maps_folder()))

def speed_limit_map(started: bool, params: Params, CP: car.CarParams) -> bool:
  # also in a drive: that is when a phone's hotspot is there. A whole state's map waits until the car is parked (map_download.py)
  return params.get_bool("NAPSpeedLimitAssist") or params.get_bool("NAPMapStopSigns") or params.get_bool("SpeedLimitMapRequest")

def map_picture(started: bool, params: Params, CP: car.CarParams) -> bool:
  # the 3X's directions have no map
  return navigation(started, params, CP) and HARDWARE.get_device_type() != 'tizi'

def only_offroad(started: bool, params: Params, CP: car.CarParams) -> bool:
  return not started

def updates(started: bool, params: Params, CP: car.CarParams) -> bool:
  return (only_offroad(started, params, CP) or params.get_bool("UpdateWhileOn")) and not params.get_bool("DisableUpdates")

def livestream(started: bool, params: Params, CP: car.CarParams) -> bool:
  return params.get_bool("IsLiveStreaming")

def or_(*fns):
  return lambda *args: operator.or_(*(fn(*args) for fn in fns))

def and_(*fns):
  return lambda *args: operator.and_(*(fn(*args) for fn in fns))

# Tesla Open: a program that crashed starts again after a moment (ensure_running in process.py), so that one crash does not end
# the drive. If openpilot needs what it sends, it goes off with its warning, and only the driver switches it on again. Left out: what holds the
# panda, the car, the cameras and the recording (pandad, card, selfdrived, hardwared, camerad, encoderd, loggerd). A second
# start of one of those in the middle of a drive is not a clean one.
procs = [
  DaemonProcess("manage_athenad", "openpilot.system.athena.manage_athenad", "AthenadPid", always_run),

  NativeProcess("loggerd", "openpilot/system/loggerd", ["./loggerd"], logging),
  NativeProcess("encoderd", "openpilot/system/loggerd", ["./encoderd"], only_onroad),
  NativeProcess("stream_encoderd", "openpilot/system/loggerd", ["./encoderd", "--stream"], or_(livestream, notcar)),
  PythonProcess("logmessaged", "openpilot.system.logmessaged", always_run, restart_if_crash=True),

  NativeProcess("camerad", "openpilot/system/camerad", ["./camerad"], or_(driverview, livestream), enabled=not WEBCAM),
  PythonProcess("webcamerad", "openpilot.system.camerad.webcam.camerad", driverview, enabled=WEBCAM),
  PythonProcess("proclogd", "openpilot.system.proclogd", only_onroad, enabled=platform.system() != "Darwin", restart_if_crash=True),
  PythonProcess("journald", "openpilot.system.journald", only_onroad, platform.system() != "Darwin", restart_if_crash=True),
  PythonProcess("micd", "openpilot.system.micd", iscar, restart_if_crash=True),
  PythonProcess("timed", "openpilot.system.timed", always_run, enabled=not PC, restart_if_crash=True),

  PythonProcess("modeld", "openpilot.selfdrive.modeld.modeld", only_onroad, restart_if_crash=True),
  PythonProcess("navd", "openpilot.selfdrive.navigation.navd", navigation, restart_if_crash=True),
  PythonProcess("mapsd", "openpilot.selfdrive.navigation.mapsd", map_picture, restart_if_crash=True),
  PythonProcess("phone_page", "openpilot.selfdrive.navigation.phone_page", phone_page, restart_if_crash=True),
  PythonProcess("glassd", "openpilot.selfdrive.glass.glassd", glass, restart_if_crash=True),
  PythonProcess("speed_test_store", "openpilot.selfdrive.car.speed_test_store", speed_tests, restart_if_crash=True),
  PythonProcess("speedlimitd", "openpilot.selfdrive.speedlimit.speedlimitd", speed_limit, restart_if_crash=True),
  PythonProcess("speed_limit_map", "openpilot.selfdrive.speedlimit.map_download", speed_limit_map, restart_if_crash=True),
  PythonProcess("dmonitoringmodeld", "openpilot.selfdrive.modeld.dmonitoringmodeld", driverview, enabled=(WEBCAM or not PC), restart_if_crash=True),

  PythonProcess("sensord", "openpilot.system.sensord.sensord", only_onroad, enabled=not PC, restart_if_crash=True),
  PythonProcess("ui", "openpilot.selfdrive.ui.ui", always_run, restart_if_crash=True),  # Tesla Open: a crashed screen comes back instead of staying on the logo
  # pre-AP: alert sounds while onroad, not only driverview
  PythonProcess("soundd", "openpilot.selfdrive.ui.soundd", only_onroad, restart_if_crash=True),
  PythonProcess("locationd", "openpilot.selfdrive.locationd.locationd", only_onroad, restart_if_crash=True),
  NativeProcess("_pandad", "openpilot/selfdrive/pandad", ["./pandad"], always_run, enabled=False),
  PythonProcess("calibrationd", "openpilot.selfdrive.locationd.calibrationd", only_onroad, restart_if_crash=True),
  PythonProcess("torqued", "openpilot.selfdrive.locationd.torqued", only_onroad, restart_if_crash=True),
  PythonProcess("controlsd", "openpilot.selfdrive.controls.controlsd", and_(not_joystick, iscar), restart_if_crash=True),  # Tesla Open: transient crash must not leave Process Not Running all drive
  PythonProcess("joystickd", "openpilot.tools.joystick.joystickd", or_(joystick, notcar)),
  PythonProcess("selfdrived", "openpilot.selfdrive.selfdrived.selfdrived", only_onroad),
  PythonProcess("card", "openpilot.selfdrive.car.card", only_onroad),
  PythonProcess("deleter", "openpilot.system.loggerd.deleter", always_run, restart_if_crash=True),
  PythonProcess("dmonitoringd", "openpilot.selfdrive.monitoring.dmonitoringd", driverview, enabled=(WEBCAM or not PC), restart_if_crash=True),
  PythonProcess("qcomgpsd", "openpilot.system.qcomgpsd.qcomgpsd", qcomgps, enabled=COMMA_HARDWARE, restart_if_crash=True),
  PythonProcess("pandad", "openpilot.selfdrive.pandad.pandad", always_run),
  PythonProcess("paramsd", "openpilot.selfdrive.locationd.paramsd", only_onroad, restart_if_crash=True),
  PythonProcess("lagd", "openpilot.selfdrive.locationd.lagd", only_onroad, restart_if_crash=True),
  PythonProcess("ubloxd", "openpilot.system.ubloxd.ubloxd", ublox, enabled=COMMA_HARDWARE, restart_if_crash=True),
  PythonProcess("pigeond", "openpilot.system.ubloxd.pigeond", ublox, enabled=COMMA_HARDWARE, restart_if_crash=True),
  PythonProcess("plannerd", "openpilot.selfdrive.controls.plannerd", not_long_maneuver, restart_if_crash=True),
  PythonProcess("maneuversd", "openpilot.tools.longitudinal_maneuvers.maneuversd", long_maneuver),
  PythonProcess("lateral_maneuversd", "openpilot.tools.lateral_maneuvers.lateral_maneuversd", lat_maneuver),
  PythonProcess("radard", "openpilot.selfdrive.controls.radard", only_onroad, restart_if_crash=True),
  PythonProcess("hardwared", "openpilot.system.hardware.hardwared", always_run),
  PythonProcess("tombstoned", "openpilot.system.tombstoned", always_run, enabled=not PC),
  PythonProcess("updated", "openpilot.system.updated.updated", updates, enabled=not PC, restart_if_crash=True),
  PythonProcess("uploader", "openpilot.system.loggerd.uploader", always_run, restart_if_crash=True),

  # debug procs
  PythonProcess("webrtcd", "openpilot.system.webrtc.webrtcd", or_(livestream, notcar)),
  PythonProcess("joystick", "openpilot.tools.joystick.joystick_control", and_(joystick, iscar)),
]

managed_processes = {p.name: p for p in procs}
