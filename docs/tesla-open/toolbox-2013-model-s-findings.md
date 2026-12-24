# Tesla Toolbox 3 Findings — April 2013 Pre-Autopilot Model S

Date of session: 2026-12-24

This file records everything learned about one specific car during a Tesla
Toolbox 3 (TB3) session, plus the physical inspection done the same day.
Vehicle identification number (VIN) and personal information are deliberately
excluded.

Evidence labels used throughout:

- **Observed** — seen directly in Toolbox, in a photo, or in pasted output.
- **Inferred** — reasonable interpretation, not directly proven.
- **Not captured / not verified** — looked for or relevant, but no value was
  recorded. Absence from this file means unknown, not absent on the car.

Acronyms are defined at first use.

## 1. Vehicle summary

- **Observed:** April 2013 Tesla Model S, pre-Autopilot (no driver-assistance
  computer). Toolbox vehicle configuration confirms `autopilot: None / 0` and
  `driver_assist: None / 0`.
- **Observed:** Vacuum brake booster, not a Bosch iBooster. Booster label in
  the under-hood photo read `1012043-00-A`, with additional label text
  `03 7290 H A` and a barcode. Web lookup identified `1012043-00-A` as a
  Model S vacuum booster / brake booster service kit part number.
- **Observed:** Rear-wheel drive, large rear drive unit, no front drive unit
  (`rear_drive_unit: Large / 0`, `front_drive_unit: -1`,
  `four_wheel_drive: 0 / 0`).
- **Observed:** Coil suspension (`airsuspension: None / 0`), base 19-inch
  wheels (`wheeltype: Base19 / 0`), Baolong tire pressure monitoring system
  (TPMS) (`tpms_type: Baolong / 0`), Gen1 sunroof, red exterior, United
  States country configuration, dual onboard chargers
  (`chargertype: TeslaDual / dual`), premium audio, no spoiler, no towing
  package, standard performance add-on, 12-volt battery type `CnD / 1`.
- **Observed:** Electronic stability program (ESP) module is named `ESP2` in
  Toolbox routine output. ESP part number is **6006363-00-F** (reported by
  Toolbox as the unhyphenated string `600636300F`; dashes inferred from Tesla
  part-number format). ESP serial number field was blank.
- **Not captured:** ESP firmware version, electronic parking brake (EPB)
  part/serial/firmware, electric power-assisted steering (EPAS)
  part/serial/firmware, drive inverter part/serial/firmware, gateway
  part/serial/firmware, body-controller identities, software version of the
  car, odometer reading.

## 2. How Toolbox was connected

- **Observed:** MacBook running Chrome, connected to the car by Ethernet cable
  into the car's coax/Ethernet diagnostic connector.
- **Observed:** The Toolbox diagnostic connector is a **separate connector**
  from the comma device's harness connection. Comma and Toolbox can be
  connected at the same time; no breakout harness or standalone logger harness
  is needed to log controller area network (CAN) traffic while Toolbox runs a
  routine. This corrected an earlier wrong assumption that they could not
  connect simultaneously.
- **Not verified:** Whether the comma device, on its harness bus, can see the
  diagnostic traffic Toolbox exchanges with modules. A passive capture during
  a bleed routine (frames-not-in-baseline analysis) is the planned test.
- **Observed:** Toolbox header during inventory showed gateway **Unlocked**,
  vehicle color Red, vitals updated within the last few minutes, wheel type
  Base19.
- **Observed:** Gateway unlock is available inside Toolbox 3 on this
  account/car, and the gateway was unlocked during the session. The exact
  Toolbox user-interface name or command for the unlock was **not captured** —
  do not assume it does not exist; an earlier claim that there is no Toolbox
  unlock command was wrong and was corrected by the operator.
- **Not captured:** Exact unlock start time, countdown duration, or whether
  key-fob presence was required by the Toolbox unlock path.
- **Observed:** The physical key fob was not with the operator during part of
  the session. The car had been activated through the Tesla phone app, and
  the app conflicted with Service Mode.
- **Observed:** No gear-selection or remote-driving command exists in the
  inventoried Toolbox Actions list (Section 6). Toolbox could not be used to
  put the car in Drive to move it closer to Wi-Fi. Moving the car required
  exiting Service Mode and using the app or the physical fob.
- **Observed:** At the end of the session the operator reported being "out"
  (Service Mode exited / disconnected).
- **Not verified after exit:** Warning-lamp state, brake-pedal firmness,
  reservoir connector seating, and brake-fluid level were not confirmed back
  after exit. See Section 3 open items.

## 3. Physical inspection (photos, same day)

- **Observed:** Brake-fluid reservoir on the right with a DOT 3 / DOT 4 cap;
  coolant reservoir and cap on the left.
- **Not verified:** Brake-fluid level. The reservoir was dirty enough that
  minimum/maximum (MIN/MAX) level could not be judged from the photo.
- **Observed:** An electrical connector with red/dark wires beside the
  brake-fluid reservoir looked possibly unseated, disconnected, or hanging
  in the photo.
- **Not verified:** Identity of that connector, what it plugs into, and
  whether it was reseated. It must be identified and confirmed fully
  seated/latched on its correct mate — not forced onto a look-alike — before
  relying on the car.
- **Observed (approximate):** Master-cylinder casting marks appeared to read
  roughly `73955L5` / `3095B2515`. Reading is uncertain and was not used as
  identity evidence.
- **Observed:** Vacuum booster label `1012043-00-A` (see Section 1). This
  confirms vacuum-booster brake architecture: driver foot → vacuum servo →
  tandem master cylinder → ESP hydraulic unit → four calipers. There is no
  electric motor that can push the master cylinder on this car. With the
  driver's foot off the pedal, only the ESP pump can create friction-brake
  pressure.

## 4. Toolbox navigation observed

- **Observed:** Left sidebar items: Vehicle Hub, Garage, Sandbox, Actions,
  Action History, CAN Explorer, Dashboards, Battery Communication Tool,
  Service Shell, Owner Authorization, Help Center, Service Documentation,
  Download Software, Local Network Setup.
- **Observed:** Dashboards page contained only five dashboards:
  `[Model 3/Y] Radar Calibration Dashboard`, `Service Tools`,
  `Infotainment Dashboard`, `DAS Tools`, `Car Computer Replacement`.
  DAS = driver assistance system. There is **no ESP dashboard** in that list,
  and the Dashboards filter only filters those five names — searching it for
  "esp" finds nothing because there is nothing to find.
- **Observed:** Module identity, Actions routines, and live/logged signals
  are three separate places in Toolbox; no single "module list" page was
  located during the session.
- **Observed:** Vitals were checked by the operator and reported fine. No
  vitals values were captured into the record.
- **Not captured:** A true module list page, a Brakes panel, Service Mode
  chassis/brakes screens, routine detail pages other than ESP Configuration
  output, Service Shell command list.

## 5. Vehicle Configuration (read-only capture)

Values below are exactly as pasted from Toolbox. **No configuration values
were changed.** Many parameters read `-1` on this car.

Relevant values:

| Parameter | Value | Toolbox description / note |
|---|---|---|
| `autopilot` | `None / 0` | No Autopilot hardware |
| `driver_assist` | `None / 0` | No driver-assistance computer |
| `brake_hw_type` | `-1` | "brake caliper type" — caliper type, **not** booster type |
| `esp_interface` | `-1` | "ESP CAN interface version" |
| `epas` | `-1` | "epas type" |
| `tc_type` | `-1` | Defines the electronic control unit (ECU) performing traction control; differs between original and refresh rear-wheel-drive cars |
| `chassis` | `-1` | |
| `body_controls` | `-1` | |
| `rear_drive_unit` | `Large / 0` | |
| `front_drive_unit` | `-1` | |
| `four_wheel_drive` | `0 / 0` | |
| `airsuspension` | `None / 0` | Coil suspension |
| `wheeltype` | `Base19 / 0` | |
| `tpms_type` | `Baolong / 0` | Continental TPMS routines do not apply |
| `chargertype` | `TeslaDual / dual` | |
| `exteriorcolor` | `Red / 10` | |
| `sunroof` | `Gen1 / 1` | |
| `country` | `US` | |
| `12v_battery_type` | `CnD / 1` | |
| `audiotype` | `Premium` | |
| `perf_add_on` | `Standard / 0` | |
| `performance` | `-1` | |
| `spoiler` | `None / 0` | |
| `towing` | `None / 0` | |

- **Inferred:** The long list of `-1` values on a 2013 car most likely means
  this configuration view does not populate those parameters for early
  hardware — not that the hardware is missing. The car demonstrably has ESP,
  EPAS, and traction control.
- **Rule recorded:** Do not guess-set `brake_hw_type`, `esp_interface`,
  `epas`, `tc_type`, or any other `-1` parameter. Applying configuration
  changes is understood to reboot the gateway; none were applied.

## 6. Actions inventory

A filtered Actions list was pasted in full: 26 items across four pages. The
exact filter text was not captured; content is consistent with a
chassis/ESP/EPAS/brake-related filter. Targeted searches afterward are in
Section 7.

**Standing rule proven by this list: listed ≠ fitted ≠ safe to run.** The
Actions catalog is generic across models/years. Applicability comes from
vehicle configuration, physical hardware, and each routine's stated
requirements.

Page 1:

- **Chassis Subsystem Check** — Autodiag; diagnoses steering, brakes,
  suspension, wheel-speed sensors, vehicle dynamics.
- **Bosch EPAS Calibration** — calibrates by flashing the steering ECU,
  resetting soft lock stops, angle compensation. Do not run for inventory.
- **Configure Rear Oil Pump LIN Node ID** — for front permanent-magnet /
  rear small drive unit cars; inapplicable to this car. LIN = Local
  Interconnect Network.
- **EPAS ESP - Clear Angle Offsets** — clears angle offsets for ESP and
  EPAS, steering angle offsets for the drive inverter, resets EPAS soft
  lock stops. Do not run for inventory.
- **EPAS Post Replacement Routine** — do not run for inventory.
- **EPAS3P CAN Communication** — Unified Diagnostics Services (UDS)
  communication test, Party Bus variant.
- **EPAS3S CAN Communication** — UDS communication test, CH Bus variant.
  CH = chassis bus naming in Toolbox signal prefixes.

Page 2:

- **EPB - Enter Service Mode** — fully retracts the EPB caliper piston;
  brake pedal pressed to enter.
- **EPB CAN Communication** — UDS communication test.
- **EPB Configuration** — clears the brake caliper type stored in the EPB so
  it can relearn at next gateway configuration. This connects to the
  `brake_hw_type` caliper-type parameter reading `-1`. Do not run for
  inventory.
- **EPB Enter Service Mode** — second variant; requires gateway unlocked and
  brake pedal pressed; includes a free-roll warning (car can roll once the
  parking brake retracts).
- **ESP CAN Communication** — UDS communication test to the ESP ECU.
- **ESP Configuration** — steps: record part number, record serial number,
  learn VIN, calibrate yaw-rate sensor, configure vehicle performance.
  This routine was actually run during the session; output is in Section 9.
- **FL and RR Brake Bleed** — front-left / rear-right diagonal. The ESP
  hydraulic unit runs its high-pressure pump and circuit valves in a
  prescheduled flush/bleed sequence, estimated five seconds. Only to be used
  during a real fluid flush/bleed with appropriate equipment (pressure
  bleeder, catch bottles, bleed screws managed per the service manual).

Page 3:

- **FR and RL Brake Bleed** — front-right / rear-left diagonal; same
  five-second prescheduled process.
- **iBooster Initialization** — check pedal resting position and learn VIN.
  Listed even though this car has a vacuum booster and no iBooster. Do not
  run.
- **IBST CAN Communication** — iBooster ECU communication test. Listed does
  not mean fitted.
- **PM CAN Communication** — pedal monitor ECU communication test.
- **PMS CAN Communication** — pedal monitor slave ECU communication test.
- **SCCM CAN Communication** — steering column control module communication
  test.
- **TAS CAN Communication** — air-suspension chassis ECU test, listed even
  though configuration says `airsuspension: None`. Further proof the catalog
  is generic. TAS = Tesla air suspension naming in Toolbox.

Page 4:

- **Top-Right Steering Wheel Button** — monitors CAN signal change on button
  press.
- **TPMS CAN Communication** — TPMS communication test.
- **TPMS Learn (Conti)** — Continental TPMS learn; inapplicable, this car is
  Baolong.
- **TPMS Learn Mode** — do not run for inventory.
- **Voice Command Button Test.**

Brake-relevant Toolbox authority verified from this car's own list:

- Two diagonal brake-bleed routines (ESP pump + valves, ~5 seconds,
  prescheduled, cannot be stopped once started per service documentation).
- ESP Configuration (identity, VIN learn, sensor calibration, performance
  configuration).
- EPB service-mode piston retract (two variants).
- EPB Configuration caliper-type clear/relearn.
- ESP/EPB/EPAS communication tests.
- Steering calibration and angle-offset clearing.
- Chassis Subsystem Check diagnostics.

No Toolbox routine was reported run during inventory **except** ESP
Configuration (Section 9). The bleed routines were not run. No bleed service
was performed or confirmed as planned.

## 7. Targeted Actions searches

- Search `PUMP` returned only: Configure Rear Oil Pump LIN Node ID,
  FL and RR Brake Bleed, FR and RL Brake Bleed. **No pump-only test and no
  individual valve control.**
- Searches `STIFFNESS`, `WIPE`, and `HILL` returned **empty**. Therefore on
  this car's Toolbox list there is:
  - no brake stiffness test,
  - no disc-wipe routine or test,
  - no hill-hold routine or test,
  - no individual pump or valve control,
  - no settable brake-pressure command,
  - no general "apply brakes" command.
- **Not searched / not proven absent:** standalone targeted searches for
  `BRAKE`, `BLEED`, `VALVE`, `PRESSURE`, `DISC`, `HOLD`, `ANGLE`, `YAW`,
  `WHEEL`, `IBST`, `EPB`, `EPAS`, `GATEWAY`, `UNLOCK`, `GTW` were not all
  recorded. The four-page inventory plus the searches above cover the
  brake-authority question, but unsearched terms are not proven absent.
- Gateway unlock: see Section 2. It exists in Toolbox 3 for this car/account
  and was used; exact item name not captured.

## 8. CAN Explorer findings

CAN Explorer was opened and a log request was made. The resulting dataset
was searched by signal name. The search box accepts pattern searches
(placeholder example: `alertid|bms.*current`). The signal list is
virtualized: select-all copies only rendered rows, so filtering is the only
practical way to enumerate it. Tabs shown: Event, Signal, ECU History.

### 8.1 The headline result: no ESP signals

- **Observed:** Searching `brak` returned **Signal (1)** — exactly one
  signal: `PT_DI_brakePedalState` (drive-inverter brake-pedal state).
  Event (2), ECU History (0) for that search.
- **Observed:** The chassis (`CH_`) signal list runs alphabetically:
  `CH_APB_`, `CH_APP_`, `CH_APS_`, `CH_DAS_`, `CH_EPAS3P_`, then directly
  `CH_GTW_`, `CH_PARK_`, `CH_TAS_`, `CH_TPMS_`, `CH_VCSEATD_`,
  `CH_VCSEATP_`.
- **Observed:** ESP signals would alphabetically appear as `CH_ESP_...`
  between `CH_EPAS3P_` and `CH_GTW_`. **They are not there.** There are also
  no `CH_EPB_` (parking brake) signals and no iBooster signals in this
  dataset.
- **Observed:** `pressure` in this catalog means only air-suspension
  pressures (`CH_TAS_pressureGallery`, `CH_TAS_pressureReservoir` — this car
  has no air suspension) and tire pressures (`CH_TPMS_pressureFL/FR/RL/RR`,
  plus TPMS sensor IDs per corner).
- **Conclusion (verified from this car's own Toolbox):** This CAN Explorer
  log set exposes **no ESP brake pressure, no ESP flags, and no wheel
  speeds.** Brake-relevant signals available are drive-inverter brake-pedal
  state and vehicle speed. Comma raw-frame CAN logging (candidate frames
  `0x145` pressure bytes, `0x135` flags — layouts from community databases,
  unproven on this car until captured) remains the only pressure/flag
  source.
- **Caveat:** This proves absence from this CAN Explorer log dataset/catalog
  view. It does not prove Toolbox has no other live-signal path; none was
  found in the session.

### 8.2 Brake-pedal state plot

- **Observed:** `PT_DI_brakePedalState` plotted with values ON / OFF / SNA.
  SNA = signal not available. The plot showed long SNA stretches (car
  asleep/off) with ON/OFF transitions when the car was awake and driven.
- **Observed:** Log Availability in the dataset began 2026-12-19 and ran to
  the session date, shown as a green available band after an initial
  unavailable block.
- **Not captured:** Exact request time window, whether the pull completed
  from the car or from previously uploaded logs, export format. A download /
  export option in the plot panel menus was not explored.

### 8.3 Signal catalog structure and notable signals

Prefixes observed: `BDY_` body, `CH_` chassis, `ETH_` Ethernet/infotainment,
`PT_` powertrain, `VIRT_` virtual gateway pins.

Notable signals seen in the catalog (listed ≠ fitted ≠ valid; values were
not checked except brake-pedal state):

- Drive inverter: `PT_DI_brakePedalState`, `PT_DI_vehicleSpeed`,
  `PT_DI_gear`, `PT_DI_cruiseState`, `PT_DI_gradeEst`,
  `PT_DI_limitRegenPower`, `PT_DI_limitIBat`, `PT_DI_mass`,
  `PT_DI_systemState`, `PT_DI_aebState`. AEB = automatic emergency braking.
  `PT_DI_aebState` being listed does not mean AEB is fitted or active on
  this pre-Autopilot car; same generic-catalog rule as iBooster routines.
- Pedal monitor: `PT_PM_accelPedalPressed`, `PT_PM_pedalPosMaxA`,
  `PT_PM_pedalPosMaxB`.
- Steering: `CH_EPAS3P_internalSAS` (steering angle sensor),
  `CH_EPAS3P_torsionBarTorque`, `CH_EPAS3P_steeringRackForce`. These three
  are potentially real, useful steering values if they plot valid — not yet
  checked.
- `CH_APS_canMaster`, `CH_APS_eacAllow`. EAC is believed to be external
  angle control; **inferred, not verified.**
- `BDY_EFUSE_current_EPAS1` — electronic fuse current for steering supply,
  among other `BDY_EFUSE_current_*` channels (cabin/frunk body electrical
  centers, condenser fan) and `BDY_EFUSE_airCompressorStatus`,
  `BDY_GTW_bdyGotoSleep`.
- Driver-assistance catalog entries despite no Autopilot hardware:
  `CH_APP_*` camera temperatures (backup, fisheye, pillar, repeater, main,
  narrow, parker, pascal), `CH_APP_decisionTemperature`,
  `CH_APP_fsdSuspendState`, `CH_APP_tcControlDistance`,
  `CH_APP_teslaVisionSupported`, `CH_APP_unifiedObjectStackSupported`,
  `CH_APP_watchdogState`, `CH_APB_watchdogState`; `CH_DAS_*` including
  `accelMax/Min`, `accSpeedLimit`, `accState`, `autoLaneChangeState`,
  `autoparkReady`, `autopilotHandsOnState`, `autopilotState`,
  `autoWiperState`, blind-spot left/right, in-lane target distance/relative
  velocity, `desiredTarget_dx`, high/low beam decision and off-reason,
  `jerkMax/Min`, `leadVehDx`, `mirrorFoldRequest`, radar targets 1–5,
  `setSpeed`, `sideCollisionAvoid`, `steeringAngleRequest`,
  `steeringControlType`. Expect SNA values on this car.
- Parking: `CH_PARK_pscParkInstruction`, `CH_PARK_sdiNoise`,
  `CH_PARK_serviceRequest`, `CH_PARK_status`, `CH_PARK_systemDtcPresent`.
- Air suspension (not fitted): `CH_TAS_pressureGallery`,
  `CH_TAS_pressureReservoir`, `CH_TAS_rawHeightFL/FR/RL/RR`.
- Seats: `CH_VCSEATD_*` and `CH_VCSEATP_*` (driver/passenger): buckle
  status, buckle voltage, occupancy voltage/status, occupant
  classification, occupant classification system (OCS) field-calibrated,
  seat-back/heat/lift/tilt/track currents, seat heat temperature/target/
  inhibited (passenger also heat duty, OCS humidity, OCS temperature),
  seat track position, absolute seat track position (passenger),
  `vbatProt`.
- Infotainment/Ethernet: `ETH_GTW_bdyBusAsleep`, `ETH_GTW_chBusAsleep`,
  `ETH_UI_*` (audio active, cellular active/network/signal bars, charge
  time until ready to depart, conditional speed limit, display on/ready,
  geofence leveling request, global positioning system (GPS) active, idle
  power consumption, link state, speed limit, ready for drive, self-park
  request, stopping mode, touch active, virtual private network (VPN)
  active), `ETH_UIS_*` (active app view, audio media browsing/playing/
  source/state/type/volume, Bluetooth connection/CPU/memory/stack, camera
  backup popup, cellular link manager state, center/cluster display state,
  cluster CPU/memory usage, in-Supercharger-geofence, media need auth
  token, media playback status, scheduled charging mode, system uptime,
  Tegra modem manager state, user-interface frames per second, UI Qt car
  uptime, Wi-Fi auto-join low signal, Wi-Fi bars/stack state).
  Location-adjacent signals were deliberately not selected or recorded
  beyond names.
- Powertrain battery: extensive `PT_BMS_*` set including charge power
  available, charge time to full, contactor state (including fast-charge
  contactor), direct-current (DC) charger kilowatt-hours total, DC-DC
  enable, state-of-charge (SOC) minimum alpha and brick ID, energy buffer,
  expected/ideal/nominal energy remaining, nominal full pack energy, flow
  request, full-charge complete, fuse age/manufacture month/year/type,
  inlet thermal targets, isolation resistance (internal/total), kilowatt-
  hours charged/discharged total, maximum bus voltage, maximum charge/
  discharge current, maximum discharge power, maximum regenerative-braking
  power, minimum bus voltage, keep-awake reason, open-circuit voltage
  (OCV) rest time, pack current/voltage, SOC minimum, state, alternating-
  current (AC) charger kilowatt-hours total, active heating worthwhile,
  brick voltage max/min and brick numbers. BMS = battery management system.
  No values were captured.
- Charge connector/port: `PT_CC_conn1–4Current`, `currentLimit`,
  `gridGrounding`, `line1–3Voltage`, `pilotState`, `temperature1–4`;
  `PT_CP_cableType`, `chargeDoorOpen`, `doorControlState`,
  `insertEnableLine`, `latchControlState`, `latchState`, `ledColor`,
  `nmKeepAwakeReason`, `pilot`, `pilotCurrent`, `pinTemperature1–3`;
  `PT_CMP_inverterTemperature`.
- Fast charge: `PT_FC_billingEnergy`, `brand`, `coolingType`,
  `emergencyShutdownSupported`, `externalIsolationResistance`, `generation`,
  `id`, `infoBranchOrigin`, `infoMajorVersion`, `infoMaturity`, `postID`,
  `sessionId`, `statusCode`, `type`, `uiStopType`.
- Vehicle-to-grid: `PT_V2G_currDemRes_evseMaxILim`,
  `evseMaxPowerLim`, `evseMaxVLim`, `outputI`, `outputV`,
  `currentDemReq_targetI/V`, `prechargeReq_targetV`,
  `prechargeRes_outputV`. EVSE = electric vehicle supply equipment.
- Virtual gateway pins: `VIRT_GTW_BMP_PERIPH_nRST_3V3_PIN`,
  `VIRT_GTW_BMP_PGOOD_PIN`.

## 9. ESP Configuration routine — actually run

The ESP Configuration action was run during the session (the intent had been
to open its detail page only). It completed. Every metric shown passed. It
should not be rerun without a service reason.

Metrics in output order:

| Metric | Value | Expected | Result | Module |
|---|---|---|---|---|
| Part Number | `600636300F` | — | pass | `ESP2` |
| Serial Number | *(blank)* | — | pass | `ESP2` |
| VIN Learn Succeeded | *(redacted; matched expected)* | *(redacted)* | pass | `ESP2` |
| Ax Calibration Result | `01` | `01` | pass | `ESP2` |

- Ax = longitudinal (forward/back) acceleration sensor. Passing while parked
  indicates the car was level and still enough for calibration.
- Ax was confirmed by the operator as the **last** metric. No yaw-rate
  calibration or vehicle-performance configuration metrics appeared in the
  output shown, despite the routine description listing those steps.
  **Not verified** whether those steps ran silently, were skipped as already
  configured, or are part of a different routine variant.
- VIN learn succeeded with value matching expected value: the ESP relearned
  the car's VIN, which should be a no-change relearn on a healthy configured
  car. The VIN itself is excluded from this file.
- All metrics were marked `critical: false`, with null low/high limits and
  null metadata.
- **Not verified after the routine:** warning lamps, pedal feel. See
  Section 3 open items.

## 10. Diagnostic trouble code found

One ESP diagnostic trouble code (DTC) was found and recorded:

- **Name:** `ESP_d144_mcuChassisContrTout`
- **Article:** 1
- **Bosch DTC value:** `0x00C60187`

Interpretation:

- `d144` is Tesla's ESP diagnostic numbering; the text reads as media
  control unit (MCU, the center-screen computer) chassis-control **timeout**.
  The ESP expected a periodic chassis-control message from the screen
  computer — community CAN databases call this `0x218 MCU_chassisControl`,
  carrying configuration enables such as park-brake request and emergency-
  braking enable — and stopped receiving it, or never received it in that
  wake cycle.
- This is a **missing-message complaint, not a brake-hardware complaint.**
  It does not indicate a hydraulic, pump, valve, wheel-speed, or pressure
  fault.
- Plausible causes in context: Service Mode session, gateway unlocked,
  screen computer rebooting or asleep while ESP stayed awake, Toolbox
  connection changing wake states. It could also predate the session.
- **Not captured:** active vs. history status, first/last seen timestamps,
  occurrence count, freeze-frame/payload data. Without the timestamp it
  cannot be attributed to the Toolbox session for certain.
- The code was **not cleared**. Nothing was cleared during the session.
- **Not captured:** total DTC count, and whether any other `ESP_`, `EPB_`,
  `EPAS_`, or `IBST_` codes exist. Only this one code is recorded.

## 11. What this means for commanded braking research

Context: the session supported research into whether a stock April 2013
ESP/anti-lock braking system (ABS) unit accepts any external "brake now"
command over CAN. Toolbox findings, combined with prior code/database/
community research (not Toolbox observations, summarized here only where
Toolbox evidence bears on them):

- **No known external brake command:** Prior research found no production
  CAN request a stock 2013 ESP obeys to build friction-brake pressure.
  Toolbox inventory is consistent: no apply-brakes action, no settable
  pressure, no individual pump/valve control, no disc-wipe or hill-hold
  routine. The only hydraulic authority Toolbox offers is the two
  prescheduled diagonal bleed routines.
- **No Toolbox pressure readout:** CAN Explorer exposes no ESP pressure or
  flags (Section 8.1), so Toolbox cannot calibrate comma-decoded pressure.
  Parked pedal sweeps with comma raw-frame logging are the calibration path.
- **Disc wipe:** Prior research identified gateway-to-ESP frame `0x208`
  (GTW_ESP1) with a 2-bit brake-disc-wipe request (none/light/strong/
  signal-not-available), no duration field. Toolbox has no wipe test
  (Section 7). Presence and behavior of `0x208` on this exact car remain
  unproven until passive capture. GTW = gateway.
- **Hill hold / traction control:** No Toolbox routines. Passive capture
  during real hill-hold and traction events is the way to learn whether the
  ESP unit builds/renews pressure itself or merely traps driver pressure.
- **iBooster path:** This car has a vacuum booster (Section 1) and its ESP
  is part 6006363-00-F, module `ESP2`. Prior research says pre-Autopilot
  ESP modules are not compatible with an iBooster retrofit without also
  upgrading the ESP module and wheel-speed sensors. Nothing in Toolbox
  contradicted that; iBooster actions listed are generic catalog entries.
- **ESP identity is now pinned:** part 6006363-00-F, blank serial, VIN
  learned, Ax calibrated, one stored message-timeout DTC. Any future bench
  spare ESP purchase or firmware comparison should match against this part
  number first.

## 12. Open items / not verified

1. Connector beside the brake-fluid reservoir: identity, mate, seating.
2. Brake-fluid level vs. MIN/MAX.
3. Warning lamps and pedal firmness/sink after ESP Configuration and after
   exiting Service Mode.
4. `ESP_d144_mcuChassisContrTout`: status, timestamps, occurrence count,
   payload; total DTC list including any EPB/EPAS codes.
5. Exact Toolbox gateway-unlock item name/command and its key-presence
   requirements.
6. Module identities/firmware for EPB, EPAS, drive inverter, gateway, body
   controllers; ESP firmware version; car software version; odometer.
7. Whether `CH_EPAS3P_internalSAS`, `CH_EPAS3P_torsionBarTorque`, and
   `CH_EPAS3P_steeringRackForce` plot valid values on this car.
8. Whether comma harness logging sees Toolbox diagnostic traffic during a
   routine (bleed-sniff capture during a real bleed service).
9. Presence/layout on this car of candidate CAN frames `0x115`, `0x125`,
   `0x135`, `0x145`, `0x155`, `0x208` — passive staged captures pending.
10. Routine detail pages (requirements text) for ESP CAN Communication,
    Chassis Subsystem Check, and the bleed pair were not captured.
11. Vitals values (reported fine, none recorded).
12. CAN Explorer log request parameters and export options.

## 13. Safety and handling notes recorded during the session

- Listed ≠ fitted ≠ safe to run (iBooster, air suspension, Autopilot
  entries on a car with none of those).
- Do not guess-set `-1` configuration parameters.
- Bleed routines: only during a real flush/bleed, per the service manual,
  with pressure bleeder and catch bottles; each diagonal runs about five
  seconds and cannot be stopped once started; do not drive until bleeding
  is complete and the pedal is firm. A soft pedal means do not drive.
- EPB service mode retracts the parking-brake piston; the car can free-roll.
  Chock wheels.
- Do not drive with the Toolbox Ethernet cable attached, in Service Mode,
  or with the gateway unlocked. Exit Service Mode on the touchscreen,
  disconnect, confirm gateway relock and normal lamps before driving.
- ESP Configuration, EPAS calibration, angle-offset clearing, EPB
  configuration, iBooster initialization, and TPMS learn are not inventory
  tools; each changes stored state. ESP Configuration was run once in this
  session and passed; do not rerun without cause.
- Clear no codes during inventory; timestamps and payloads are evidence.

---

Redaction note: VIN, owner name, location, account details, and exact session
times were excluded. Vehicle technical data above is as observed on
2026-12-24.
