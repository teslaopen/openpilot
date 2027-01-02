#pragma once

#include <string>
#include <unordered_map>

#include "openpilot/cereal/gen/cpp/log.capnp.h"

inline static std::unordered_map<std::string, ParamKeyAttributes> keys = {
    {"AccessToken", {CLEAR_ON_MANAGER_START | DONT_LOG, STRING}},
    {"AdbEnabled", {PERSISTENT, BOOL}},
    {"AlwaysOnDM", {PERSISTENT, BOOL}},
    {"AlwaysOnDMLock", {PERSISTENT, BOOL}},
    {"ApiCache_FirehoseStats", {PERSISTENT, JSON}},
    {"AssistNowToken", {PERSISTENT, STRING}},
    {"AthenadPid", {PERSISTENT, INT}},
    {"AthenadUploadQueue", {PERSISTENT, JSON}},
    {"AthenadRecentlyViewedRoutes", {PERSISTENT, STRING}},
    {"BootCount", {PERSISTENT, INT}},
    {"CalibrationParams", {PERSISTENT, BYTES}},
    {"CameraDebugExpGain", {CLEAR_ON_MANAGER_START, STRING}},
    {"CameraDebugExpTime", {CLEAR_ON_MANAGER_START, STRING}},
    {"CarBatteryCapacity", {PERSISTENT, INT}},
    {"CarParams", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, BYTES}},
    {"CarParamsCache", {CLEAR_ON_MANAGER_START, BYTES}},
    {"CarParamsPersistent", {PERSISTENT, BYTES}},
    {"CarParamsPrevRoute", {PERSISTENT, BYTES}},
    {"CompletedTrainingVersion", {PERSISTENT, STRING, "0"}},
    {"ControlsReady", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"CurrentBootlog", {PERSISTENT, STRING}},
    {"CurrentRoute", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, STRING}},
    {"DisableDriverCameraIR", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, BOOL}},
    {"DisableLogging", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, BOOL}},
    {"DisablePowerDown", {PERSISTENT, BOOL}},
    {"DisableUpdates", {PERSISTENT, BOOL}},
    {"DisengageOnAccelerator", {PERSISTENT, BOOL, "0"}},
    {"DongleId", {PERSISTENT, STRING}},
    {"DoReboot", {CLEAR_ON_MANAGER_START, BOOL}},
    {"DoShutdown", {CLEAR_ON_MANAGER_START, BOOL}},
    {"DoUninstall", {CLEAR_ON_MANAGER_START, BOOL}},
    {"DriverTooDistracted", {CLEAR_ON_MANAGER_START | CLEAR_ON_IGNITION_ON, BOOL}},
    {"DriverLockoutCount", {CLEAR_ON_MANAGER_START | CLEAR_ON_IGNITION_ON, INT, "0"}},
    {"DriverMonitoringEnabled", {PERSISTENT, BOOL, "1"}},  // testing branches: off switch, default on, warning in settings
    {"DriverMonitoringOffAcknowledged", {PERSISTENT, BOOL}},  // safety warning accepted once: face icon may then toggle monitoring in one tap
    {"AlphaLongitudinalEnabled", {PERSISTENT | DEVELOPMENT_ONLY, BOOL}},
    {"ExperimentalMode", {CLEAR_ON_MANAGER_START, BOOL}},
    {"ExperimentalModeConfirmed", {PERSISTENT, BOOL}},
    {"FirmwareQueryDone", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"ForcePowerDown", {PERSISTENT, BOOL}},
    {"GitBranch", {PERSISTENT, STRING}},
    {"GitCommit", {PERSISTENT, STRING}},
    {"GitCommitDate", {PERSISTENT, STRING}},
    {"GitDiff", {PERSISTENT, STRING}},
    {"GithubSshKeys", {PERSISTENT, STRING}},
    {"GithubUsername", {PERSISTENT, STRING}},
    {"GitRemote", {PERSISTENT, STRING}},
    {"GsmApn", {PERSISTENT, STRING}},
    {"GsmMetered", {PERSISTENT, BOOL, "1"}},
    {"GsmRoaming", {PERSISTENT, BOOL}},
    {"HardwareSerial", {PERSISTENT, STRING}},
    {"HasAcceptedTerms", {PERSISTENT, STRING, "0"}},
    {"InitialCruiseSpeedKph", {PERSISTENT, INT, "40"}},
    {"InstallDate", {PERSISTENT, TIME}},
    {"IsDriverViewEnabled", {CLEAR_ON_MANAGER_START, BOOL}},
    {"IsEngaged", {PERSISTENT, BOOL}},
    {"IsLdwEnabled", {PERSISTENT, BOOL}},
    {"IsLiveStreaming", {CLEAR_ON_MANAGER_START | CLEAR_ON_IGNITION_ON, BOOL}},
    {"IsMetric", {PERSISTENT, BOOL}},
    {"IsOffroad", {CLEAR_ON_MANAGER_START, BOOL}},
    {"IsRhdDetected", {PERSISTENT, BOOL}},
    {"IsReleaseBranch", {CLEAR_ON_MANAGER_START, BOOL}},
    {"IsTestedBranch", {CLEAR_ON_MANAGER_START, BOOL}},
    {"JoystickDebugMode", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"LanguageSetting", {PERSISTENT, STRING, "en"}},
    {"LastAthenaPingTime", {CLEAR_ON_MANAGER_START, INT}},
    {"LastGPSPosition", {PERSISTENT, BYTES}},
    {"LastManagerExitReason", {CLEAR_ON_MANAGER_START, STRING}},
    {"LastOffroadStatusPacket", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION, JSON}},
    {"LastAgnosPowerMonitorShutdown", {CLEAR_ON_MANAGER_START, STRING}},
    {"LastPowerDropDetected", {CLEAR_ON_MANAGER_START, STRING}},
    {"LastUpdateException", {CLEAR_ON_MANAGER_START, STRING}},
    {"LastUpdateRouteCount", {PERSISTENT, INT, "0"}},
    {"LastUpdateTime", {PERSISTENT, TIME}},
    {"LastUpdateUptimeOnroad", {PERSISTENT, FLOAT, "0.0"}},
    // TODO: rename the Live* learner cache keys to match their Cereal services, with migration for persisted values.
    {"LiveDelay", {PERSISTENT, BYTES}},
    {"LiveParametersV2", {PERSISTENT, BYTES}},
    {"LivestreamEncoderBitrate", {CLEAR_ON_MANAGER_START | DONT_LOG, INT}},
    {"LivestreamRequestKeyframe", {CLEAR_ON_MANAGER_START | DONT_LOG, BOOL}},
    {"LiveTorqueParameters", {PERSISTENT | DONT_LOG, BYTES}},
    {"LocationFilterInitialState", {PERSISTENT, BYTES}},
    {"LateralManeuverMode", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"LongitudinalManeuverMode", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"LongitudinalPersonality", {PERSISTENT, INT, std::to_string(static_cast<int>(cereal::LongitudinalPersonality::STANDARD))}},
    {"NavigationEnabled", {PERSISTENT, BOOL, "0"}},
    {"NavDestination", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION, JSON}},
    {"NavDestinationSaved", {PERSISTENT | DONT_LOG, JSON}},  // written by navigation/send_destination.py; navd resumes it after a stop
    {"NavPhoneAddress", {CLEAR_ON_MANAGER_START | DONT_LOG, JSON}},  // the NavPhone* and NavPlaces: navigation/phone_page.py
    {"NavPhoneCode", {CLEAR_ON_MANAGER_START | DONT_LOG, JSON}},
    {"NavPhonePage", {PERSISTENT, BOOL, "0"}},
    {"NavPhoneRoute", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION | DONT_LOG, JSON}},  // this and the next: navigation/phone_route.py
    {"NavPhoneRouteId", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION | DONT_LOG, STRING}},
    {"NavPhones", {PERSISTENT | DONT_LOG, JSON}},
    {"NavPlaces", {PERSISTENT | DONT_LOG, JSON}},
    {"NetworkMetered", {PERSISTENT, BOOL}},
    {"ObdMultiplexingChanged", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"ObdMultiplexingEnabled", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"Offroad_CarUnrecognized", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, JSON}},
    {"Offroad_ChestnutBranch", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_ChestnutModelError", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_ChestnutNotDetected", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, JSON}},
    {"Offroad_ChestnutOverheated", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_ChestnutPcieUnavailable", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_ChestnutUpdateFailed", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, JSON}},
    {"Offroad_ChestnutUsbSlow", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, JSON}},
    {"Offroad_ConnectivityNeeded", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_ConnectivityNeededPrompt", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_ExcessiveActuation", {PERSISTENT, JSON}},
    {"Offroad_Pairing", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_Recalibration", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, JSON}},
    {"Offroad_SettingsPutBack", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, JSON}},  // common/kept_settings.py
    {"Offroad_TemperatureTooHigh", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_UnregisteredHardware", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_UploadsIgnored", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_UpdateFailed", {CLEAR_ON_MANAGER_START, JSON}},
    {"Offroad_DriverMonitoringUncertain", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, JSON}},
    {"OnroadCycleRequested", {CLEAR_ON_MANAGER_START, BOOL}},
    {"OpenpilotEnabledToggle", {PERSISTENT, BOOL, "1"}},
    {"PandaHeartbeatLost", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"PairingEmail", {PERSISTENT, STRING}},
    {"PairingProvider", {PERSISTENT, STRING}},
    {"PrimeType", {PERSISTENT, INT}},
    {"RecordAudio", {PERSISTENT, BOOL}},
    {"RecordFront", {PERSISTENT, BOOL}},
    {"RecordFrontLock", {PERSISTENT, BOOL}},  // for the internal fleet
    {"SecOCKey", {PERSISTENT | DONT_LOG, STRING}},
    {"Notifications", {PERSISTENT, JSON}},
    {"ShowDebugInfo", {PERSISTENT, BOOL}},
    {"RouteCount", {PERSISTENT, INT, "0"}},
    {"SnoozeUpdate", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},
    {"SshEnabled", {PERSISTENT, BOOL}},
    {"UbloxAvailable", {PERSISTENT, BOOL}},
    {"UpdateAvailable", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION, BOOL}},
    {"UpdateWhileOn", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION | CLEAR_ON_OFFROAD_TRANSITION, BOOL}},  // system/updated/while_on.py
    {"UpdateFailedCount", {CLEAR_ON_MANAGER_START, INT}},
    {"UpdaterAvailableBranches", {PERSISTENT, STRING}},
    {"UpdaterCurrentDescription", {CLEAR_ON_MANAGER_START, STRING}},
    {"UpdaterCurrentReleaseNotes", {CLEAR_ON_MANAGER_START, BYTES}},
    {"UpdaterFetchAvailable", {CLEAR_ON_MANAGER_START, BOOL}},
    {"UpdaterNewDescription", {CLEAR_ON_MANAGER_START, STRING}},
    {"UpdaterNewReleaseNotes", {CLEAR_ON_MANAGER_START, BYTES}},
    {"UpdaterState", {CLEAR_ON_MANAGER_START, STRING}},
    {"UpdaterTargetBranch", {CLEAR_ON_MANAGER_START, STRING}},
    {"UpdaterLastFetchTime", {PERSISTENT, TIME}},
    {"UptimeOffroad", {PERSISTENT, FLOAT, "0.0"}},
    {"UptimeOnroad", {PERSISTENT, FLOAT, "0.0"}},
    {"ChestnutActive", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION | CLEAR_ON_IGNITION_ON, BOOL}},
    {"ChestnutLoading", {CLEAR_ON_MANAGER_START | CLEAR_ON_OFFROAD_TRANSITION | CLEAR_ON_IGNITION_ON, BOOL}},
    {"ChestnutRetry", {CLEAR_ON_MANAGER_START | CLEAR_ON_IGNITION_ON, BOOL}},
    {"Version", {PERSISTENT, STRING}},

    // NAP (NotAutopilot) Pre-AP Tesla params
    {"NAPBrakeFactor", {CLEAR_ON_MANAGER_START, FLOAT, "1.0"}},
    {"NAPFollowGap", {PERSISTENT, INT, "5"}},  // 1-7 = 2.0-4.0 s, 5 = 3.0 s, 0 to -4 = 1.8-0.7 s (driving_prefs.py)
    {"NAPShortGapAccepted", {PERSISTENT, BOOL, "0"}},  // the warning about gaps under 2 s was accepted. Without it they count as 2 s
    // Driving feel preferences (defaults = previous behaviour)
    {"DrivingAccelProfile", {PERSISTENT, INT, "1"}},   // 0 Gentle, 1 Standard, 2 Brisk
    {"DrivingDecelProfile", {PERSISTENT, INT, "1"}},   // 0 Smooth, 1 Standard, 2 Firm
    {"DrivingLaneOffsetCm", {PERSISTENT, INT, "0"}},   // -60..60 step 10, + = right
    {"NAPFollowLeadEnabled", {PERSISTENT, BOOL, "1"}},  // on for testers; pre-AP with no pedal only
    {"NAPFollowMaxSpeed", {PERSISTENT, INT, "75"}},  // mph, 25-75: following never sets cruise above this
    {"NAPPullAnswer", {PERSISTENT, BOOL}},  // say why a stalk pull gave steering alone, pull again after a refusal, off by default (preap/pull_answer.py)
    {"NAPStalkPush", {PERSISTENT, INT, "1"}},  // full push of the cruise stalk: 1 is 1 mph, the car's own 5 mph jump is taken back (preap/stalk_push.py), 0 the 5 mph, 2 to 8 experimental (nap_params.py). 1 by default on purpose (owner, 2026-12-25)
    {"NAPStalkPushAccepted", {PERSISTENT, INT, "1"}},  // the experimental choice whose warning was accepted. Without it NAPStalkPush counts as 1
    {"NAPSignalLaneChange", {PERSISTENT, BOOL}},  // pre-AP lane changes without a push on the wheel: off until the crash warning is accepted
    {"NAPSignalLaneChangeDelay", {PERSISTENT, INT, "15"}},  // tenths of a second after the turn signal, 0-50
    {"NAPAutoWipers", {PERSISTENT, BOOL}},  // pre-AP: single wipes when the camera sees rain
    {"NAPAutoBeams", {PERSISTENT, BOOL}},  // pre-AP: low beams while other cars' lamps are in view
    {"NAPTurnSteering", {PERSISTENT, BOOL}},  // pre-AP turns steered by the car, experimental: off until its warning is accepted
    // Driving-enjoyment mods (2026-12-24): every one off by default, stock behaviour until enabled.
    // Steering stays on is not a new option: it is how this car always worked, so it is on.
    {"NAPSteeringStaysOn", {PERSISTENT, BOOL, "1"}},  // brake drops speed control only, steering stays. On by default on purpose (owner, 2026-12-24)
    {"NAPRegenAlarm", {PERSISTENT, INT, "0"}},  // regen won't be enough: 0 loudest at Brake Now, 1 low then loudest, 2 low only, 3 no sound
    {"NAPRegenAlarmAccepted", {PERSISTENT, INT, "0"}},  // the softer choice whose safety warning was accepted. Without it NAPRegenAlarm counts as 0
    {"NAPSteeringBrakeBehavior", {PERSISTENT, INT, "0"}},  // with steering-stays-on: 0 keep steering, 1 pause below speed, 2 brake turns steering off
    {"NAPWhySlower", {PERSISTENT, BOOL}},  // the driving screen says why the car goes slower than MAX, off by default (controls/lib/slower_reason.py)
    {"NAPSteerCheck", {PERSISTENT, BOOL}},  // warn when the car stops steering without reporting a fault, off by default (selfdrived/steer_check.py)
    {"NAPSignalPause", {PERSISTENT, BOOL}},  // steering waits while the driver signals and drives slowly, off by default
    {"NAPSignalPauseSpeed", {PERSISTENT, INT, "20"}},  // mph, 5 to 20
    {"NAPSteeringPauseSpeed", {PERSISTENT, INT, "15"}},  // mph, 5-35: pause-below speed for brake behavior 1
    {"NAPDeveloperHud", {PERSISTENT, BOOL}},  // developer heads-up display overlay: lead, gap, state, blocker in plain words
    {"NAPCanSignals", {PERSISTENT, BOOL}},  // driving screen: up to six of the car's signals in small text, off by default (ui/lib/can_signals.py)
    {"NAPCanSignalList", {PERSISTENT, STRING, "motor_torque,battery_current,cac,cell_min,cell_max,isolation"}},  // which ones
    {"NAPCornerSteering", {PERSISTENT, BOOL}},  // steering makes up for a car that turns more or less than it should, off by default, behind a warning
    {"NAPCurveSpeed", {PERSISTENT, BOOL}},  // slow for curves (vision): off by default
    {"NAPCurveSpeedStrength", {PERSISTENT, INT, "1"}},  // 0 gentle, 1 standard, 2 firm
    {"NAPCurveSpeedOffset", {PERSISTENT, INT, "0"}},  // percent on top of the map's speed for a curve, 0 to 30
    {"NAPSpeedLimitAssist", {PERSISTENT, BOOL}},  // follow the map's speed limit + offset, never above driver maximum: off by default
    {"NAPMapStopSigns", {PERSISTENT, BOOL}},  // slow for stop signs on the map, with or without speed limit assist: off by default
    {"NAPSpeedLimitOffset", {PERSISTENT, INT, "0"}},  // mph, -10..15
    {"NAPSpeedLimitUnknown", {PERSISTENT, INT, "0"}},  // where the map has no limit: 0 hold the last one, 1 go by the driver maximum. Only counts with speed limit assist on
    {"SpeedLimitMapPosition", {PERSISTENT | DONT_LOG, JSON}},  // which state's map to get (selfdrive/speedlimit)
    {"SpeedLimitMapRequest", {PERSISTENT, BOOL}},  // tapped: get the map now, also over a phone's hotspot
    {"SpeedLimitMapStatus", {CLEAR_ON_MANAGER_START, JSON}},
    {"SpeedLimitCorrect", {CLEAR_ON_MANAGER_START | DONT_LOG, JSON}},  // the LIMIT box on the screen tells speedlimitd what the driver tapped
    {"NAPConditionalExperimental", {PERSISTENT, BOOL}},  // experimental speed behaviour only for chosen triggers: off by default
    {"NAPCondExpCurve", {PERSISTENT, BOOL, "1"}},  // trigger: curve ahead (only counts while conditional experimental is on)
    {"NAPCondExpLead", {PERSISTENT, BOOL, "1"}},  // trigger: car in front
    {"NAPCondExpStop", {PERSISTENT, BOOL}},  // trigger: stop sign/light ahead; never promises a stop without brake authority
    {"NAPDrivingModel", {PERSISTENT, STRING, "stock"}},  // driving model picker selection; stock always available
    {"NAPGreenLightAlert", {PERSISTENT, BOOL}},  // fun alert: light turned green
    {"NAPLeadDepartedAlert", {PERSISTENT, BOOL}},  // fun alert: car in front moved off
    {"NAPRainbowPath", {PERSISTENT, BOOL}},  // fun: rainbow driving path
    {"NAPRoutineAlertVolume", {PERSISTENT, INT, "3"}},  // 0-3: 25, 50, 75, 100% (ui/lib/alert_volumes.py), warnings keep their volume
    {"NAPScreenColors", {PERSISTENT, INT, "0"}},  // driving screen: 0 calm, 1 bright (ui/lib/calm.py)
    {"NAPScreenNightDim", {PERSISTENT, INT, "0"}},  // darker screen at night: 0 off, 1 darker, 2 darkest (ui/lib/screen_dim.py)
    {"NAPQuickControls", {PERSISTENT, BOOL}},  // comma 3X: one-tap settings on the driving screen, off by default
    {"NAPNewLook", {PERSISTENT, BOOL}},  // comma 3X: driving view with the numbers at the sides, off by default (ui/onroad/side_view.py)
    {"NAPNewMenus", {PERSISTENT, BOOL, "1"}},  // settings in eight groups on both commas, on by default. Off: the old pages (ui/lib/settings_map.py)
    {"NAPStatusLine", {PERSISTENT, BOOL}},  // driving screen: steering, following, real and chosen gap in words, off by default (ui/lib/status_line.py)
    {"NAPOwnSpeed", {PERSISTENT, BOOL}},  // comma 4 driving screen: the car's speed, off by default (ui/mici/onroad/own_speed.py)
    {"NAPStandstillTimer", {PERSISTENT, BOOL}},  // how long the car has been standing, off by default (ui/lib/standstill.py)
    {"NAPMarkKey", {PERSISTENT, BOOL}},  // comma 3X driving screen: one tap saves a bookmark in the drive log, off by default (ui/onroad/mark_key.py)
    {"NAPTrafficBefore", {PERSISTENT, JSON}},  // what TRAFFIC replaced, to put back when it ends (ui/lib/quick_controls.py)
    {"NAPTheme", {PERSISTENT, INT, "0"}},  // 0 stock, 1 frog, 2 tesla, 3 holiday
    {"NAPClosedCourseJoystick", {PERSISTENT, BOOL}},  // closed-course joystick, parked-arm only: off by default, see coordination doc spec
    {"NAPSettingsBackup", {PERSISTENT, STRING}},  // experimental settings backup: one JSON copy of option settings, safety state never included (ui/lib/settings_backup.py)
    {"NAPForcePreAP", {PERSISTENT, BOOL}},  // explicit opt-in only (audit S1-1): never default-on
    {"NAPiBoosterEnabled", {CLEAR_ON_MANAGER_START, BOOL}},
    {"NAPPedalCalibDone", {PERSISTENT, BOOL}},
    {"NAPPedalCalibFactor", {PERSISTENT, FLOAT, "1.0"}},
    {"NAPPedalCalibMax", {PERSISTENT, FLOAT, "99.6"}},
    {"NAPPedalCalibMin", {PERSISTENT, FLOAT, "-3.0"}},
    {"NAPPedalCalibZero", {PERSISTENT, FLOAT, "0.0"}},
    {"NAPPedalCanBus", {CLEAR_ON_MANAGER_START, INT, "2"}},
    {"NAPAdaptiveAccel", {CLEAR_ON_MANAGER_START, BOOL, "1"}},
    {"NAPPedalEnabled", {CLEAR_ON_MANAGER_START, BOOL}},
    {"NAPStopAndGo", {PERSISTENT, BOOL}},  // pedal box only: speed control comes back after a stop, off by default, behind a warning
    {"NAPPedalProfile", {PERSISTENT, INT, "4"}},
    {"NAPRadarBehindNosecone", {CLEAR_ON_MANAGER_START, BOOL}},
    {"NAPRadarEnabled", {CLEAR_ON_MANAGER_START, BOOL}},
    {"NAPRadarOffset", {CLEAR_ON_MANAGER_START, FLOAT, "0.0"}},
    {"NAPCruiseTune", {PERSISTENT, JSON}},  // preap/cruise_tune.py, read twice a second
    {"NAPCruiseTuneBefore", {CLEAR_ON_ONROAD_TRANSITION, JSON}},  // selfdrive/ui/lib/live_tune.py
    {"NAPSpeedTestRequest", {CLEAR_ON_MANAGER_START | CLEAR_ON_ONROAD_TRANSITION | CLEAR_ON_OFFROAD_TRANSITION, STRING}},  // preap/speed_test.py
    {"NAPSpeedTestResult", {PERSISTENT, JSON}},  // last measured cruise response, shown on the speed test page
    {"NAPScriptRunning", {CLEAR_ON_MANAGER_START, BOOL}},
    {"NAPEpasRiskAccepted", {CLEAR_ON_MANAGER_START, BOOL}},
    {"NAPSetupEpasState", {PERSISTENT, STRING, "unknown"}},
    {"NAPSetupLastError", {PERSISTENT, STRING}},
    {"NAPSetupPedalChoice", {PERSISTENT, STRING}},
    {"NAPSetupEpasBackup", {PERSISTENT, STRING}},
    {"NAPSetupSafetyPages", {PERSISTENT, STRING, "0"}},
    {"NAPSetupFollowChoice", {PERSISTENT, STRING}},
    {"TermsVersion", {PERSISTENT, STRING}},
    {"TrainingVersion", {PERSISTENT, STRING}},
};
