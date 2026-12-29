# Service commands (Tesla Toolbox style) through the comma

Owner direction, 2026-12-29: "need to clear codes from tesla — add every
toolbox command possible that can be sent through the comma", then "start
with u029".

**Plain verdict first.** The owner then directed: "unblock the diagnostic
addresses in the software" + "after a warning prompt on the comma"
(2026-12-29). So the diagnostic addresses 0x602 (battery) and 0x730
(steering) are now whitelisted in the panda, behind four gates that must
all hold: the Service commands setting on (off by default, safety warning
accepted on screen, panda learns it at car turn-on), parked with
per-command confirmation in the software, the panda parked gate (flag,
gear Park known and fresh, speed zero, controls not allowed, bus 0,
length 8, sane transport byte, 50 ms rate limit), and the car itself
answering. Sendable today: session/read/clear requests with known bytes
to those two addresses, parked. **The BMS_u029 clear itself still cannot
send**: its routine bytes are unknown until a parked capture of a real
Toolbox/Service clear proves them. Clearing latched limits today still
means Service Mode or Toolbox; the first sendable stage is the
reachability proof below. This document catalogs every command class,
what could work once the remaining gates pass, what can never work
through the comma and why, and the staged ladder. Matching code:
`openpilot/selfdrive/ui/lib/toolbox_commands.py` plus both Developer
pages.

## Words used here

- **BMS** — battery management system, the unit that watches the pack.
- **DTC** — diagnostic trouble code, a stored fault code.
- **UDS** — Unified Diagnostic Services, the standard diagnostic language
  units speak (services like 0x19 read codes, 0x14 clear codes, 0x31 run a
  routine).
- **ISO-TP** — ISO 15765-2 transport: how a longer diagnostic message is
  chopped into 8-byte car-network frames and reassembled.
- **ECU** — electronic control unit, any computer in the car.
- **EPS/EPAS** — electric power steering.
- **ESP** — electronic stability program unit (anti-lock brakes live here).
- **EPB** — electric parking brake.
- **Panda** — the comma's safety board; it decides which frames may be sent.
- **Party bus 0** — the car network the comma is wired directly onto on
  pre-Autopilot cars. There is no relay.

## Why nothing can transmit today

1. **Panda gate (now unblocked, owner-directed).** The transmit whitelist
   (`PREAP_TX_MSGS` in `opendbc_repo/opendbc/safety/modes/tesla_preap.h`)
   gained exactly two diagnostic addresses, 0x602 and 0x730, bus 0,
   length 8. The TX hook allows them only with the diagnostic flag
   (bit 12, set from the warned setting at car turn-on), gear Park known
   and fresh, speed zero, controls not allowed, sane ISO-TP first byte,
   and a 50 ms rate limit; anything missing is a violation. Flag off =
   blocked exactly as before, proven by safety tests. No other diagnostic
   address is whitelisted; there are no address ranges.
2. **Gateway unlock.** Most service routines only answer while the car
   gateway is unlocked. On this Tegra-era car the unlock comes through
   Toolbox over the separate Ethernet/coax diagnostic connector
   (proxy/secure-Ethernet path). Toolbox 3 on the owner's car does offer the
   unlock (observed 2026-12-24, gateway showed Unlocked). The comma cannot
   mint an unlock; at best it could work inside one Toolbox opened.
3. **Reachability.** The comma sits on party bus 0. Whether the gateway
   forwards diagnostic frames to other buses (drivetrain, body) is unknown.
   If it does not, units on those buses are unreachable no matter the
   software. This is the first capture question, below.
4. **Unknown bytes.** Most Toolbox routine identifiers and security keys are
   unknown. Guessing bytes at a brake, steering or battery unit is how
   units get bricked. Unknown stays unknown until a real run is captured.
5. **Security access.** Battery routines reportedly need a seed-and-key
   unlock (UDS 27 05 request seed, 27 06 send key). The key calculation is
   unknown to us.

## Flagship: clear BMS_u029 (maximum charge level reduced)

The owner's first target. BMS_u029 is a latched battery alert: charging is
capped at about 50% or lower.

- **Set condition** (commercial alert reference, single source): weak/short
  brick detection `BMS_w117_SW_Delta_SOC_Weak_Short` set, plus
  `MCU_dSocAlertEnable=1`, plus `BMS_a117_silentLimiting=1`. Target maximum
  brick voltage is held near 50% state-of-charge voltage.
- **Clear condition:** the weak/short detection clears, or the alert enable
  goes to 0. In practice the latch is cleared by a service routine after
  repair.
- **Toolbox procedure name:** a commercial alert-clear app reports
  `PROC_BMS_X_CLEAR-SOC1-SNAPSHOT`. Single commercial source, unverified.
  The routine identifier bytes are unknown and are not invented here.
- **A car-network clear exists in principle:** a commercial dongle/app
  claims to clear BMS_u029 over a cable/dongle connection. That proves the
  class of command, not our bus, address or bytes.
- **Battery diagnostic address:** 0x602 request / 0x612 response on the
  drivetrain bus at the diagnostic connector, with extended session
  (10 03), security access (27 05/06) and routine family 31 01 04 xx —
  public forum report, single source. Known routines in that family:
  04 06 clear contactor stress, 04 07 reset wide-open-throttle counter,
  04 02 open-positive-contactor related. **None of those is the u029 clear.**
- **Key unknown:** can party bus 0 reach the battery unit at all, or is it
  drivetrain-bus only behind the gateway? First capture question.
- **Warning, plainly:** fix the battery first. Clearing without repairing or
  rebalancing the weak brick brings the alert straight back, and charging
  hard to hunt the bad module after a clear can overheat that module
  (thermal runaway). The clear is for after module repair/rebalance, or for
  careful diagnostic charging while watching every brick voltage.

### u029 staged ladder

Each stage is started by the owner only after the previous one completed
safely. Nothing transmits in stages 1–2.

1. **Read brick spread, listen-only.** Parked, comma logging party bus 0.
   Who initiates: owner. What is logged: every frame, so brick-voltage
   frames (if present on bus 0) can be decoded offline. What it cannot
   prove: anything about the clear bytes or gateway forwarding.
2. **Sniff a real clear.** Owner runs the Toolbox/Service Mode u029 clear
   (Toolbox on its separate connector, comma logging at the same time, the
   same setup as the diagnostic bleed sniff). Who initiates: owner, in
   Toolbox. What is logged: all bus-0 frames before/during/after, with
   markers for gateway unlocked, routine started, routine finished. What it
   proves or kills: if diagnostic request/response frames appear on bus 0,
   we learn the address, session, security exchange shape and routine bytes,
   and reachability is proven. If nothing diagnostic appears on bus 0, the
   clear happens on another bus and the comma can never do it — that is a
   complete, useful answer. What it cannot prove: that replaying the bytes
   is safe; security keys may be one-time or time-bound.
3. **Read-only queries** (sendable now, parked, setting on): session open
   (the reachability proof: 10 03 to 0x602, expect 50 03 on 0x612),
   tester present, read codes, read data — one unit, answers logged and
   compared against Toolbox.
4. **Parked clear with confirmation** (generic code clears sendable now
   parked/confirmed; the u029 latched clear only after stages 1–3 and
   byte proof): brick voltages checked before,
   two on-screen confirmations with the warning above, clear sent parked,
   brick voltages checked after, then a post-clear charge-monitoring
   checklist (slow charge, watch brick spread and temperatures, stop
   conditions named before charging starts).

## Possible through the comma in principle (once gates pass)

Evidence grades: **proven in code** (verified in this repo), **observed**
(seen in Toolbox on the April-2013 car, 2026-12-24), **public report**
(single public source, unverified by us), **standard service** (the service
byte is the industry-standard UDS definition; fitment on this car unproven).

| Command | Unit | Address | Service bytes | Security | Evidence |
|---|---|---|---|---|---|
| Clear maximum-charge-reduced limit (BMS_u029) | Battery (BMS) | 0x602 / 0x612 | routine, bytes unknown | likely | public report |
| Read battery fault codes | Battery (BMS) | 0x602 / 0x612 | 19 02 FF | likely | public report |
| Clear battery fault codes | Battery (BMS) | 0x602 / 0x612 | 14 FF FF FF | likely | public report |
| Clear contactor stress counter | Battery (BMS) | 0x602 / 0x612 | 31 01 04 06 | yes | public report |
| Reset wide-open-throttle counter | Battery (BMS) | 0x602 / 0x612 | 31 01 04 07 | yes | public report |
| Open positive contactor test | Battery (BMS) | 0x602 / 0x612 | 31 01 04 02 | yes | public report |
| Battery security access, request seed | Battery (BMS) | 0x602 / 0x612 | 27 05 (key 27 06) | yes | public report |
| Read steering fault codes | Steering (EPS/EPAS) | 0x730 | 19 02 FF | unknown | proven in code (Autopilot-1 fingerprints; pre-Autopilot fitment unproven) |
| Clear steering fault codes | Steering (EPS/EPAS) | 0x730 | 14 FF FF FF | unknown | proven in code (same caveat) |
| Clear steering angle offsets | Steering (EPS/EPAS) | 0x730 | routine, bytes unknown | unknown | observed in Toolbox |
| Open extended diagnostic session | Any answering unit | per unit | 10 03 | no | standard service |
| Keep session alive (tester present) | Any answering unit | per unit | 3E 00 | no | standard service |
| Read data by identifier (e.g. VIN F190) | Any answering unit | per unit | 22 F1 90 | no | standard service |
| Reset a unit (hard reset) | Any answering unit | per unit | 11 01 | likely | standard service |
| Clear all fault codes (PROC_X_CLEAR-DTCS) | Whole car via gateway | unknown | routine, bytes unknown | likely | public report (Tesla service docs) |
| Brake bleed FL/RR diagonal | Stability (ESP) | unknown | routine, bytes unknown | unknown | observed in Toolbox |
| Brake bleed FR/RL diagonal | Stability (ESP) | unknown | routine, bytes unknown | unknown | observed in Toolbox |
| Parking brake service retract | Parking brake (EPB) | unknown | routine, bytes unknown | unknown | observed in Toolbox (two variants) |
| Parking brake configuration relearn | Parking brake (EPB) | unknown | routine, bytes unknown | unknown | observed in Toolbox |
| Stability unit configuration | Stability (ESP) | unknown | routine, bytes unknown | unknown | observed; actually run and passed 2026-12-24 |
| Chassis subsystem check | Chassis units | unknown | unknown | unknown | observed in Toolbox catalog |

Notes on the observed rows: the December 24 Toolbox inventory of the
April-2013 car found exactly two brake-authority routines (the diagonal
bleeds, about 5 seconds each), parking-brake retract and configuration,
steering angle-offset clear, a Bosch steering calibration that flashes the
steering unit (impossible list, below), chassis check, and communication
tests. One fault code was seen that day (`ESP_d144_mcuChassisContrTout`,
Bosch value 0x00C60187) and nothing was cleared. The Toolbox catalog also
lists items that do not apply to this car; catalog presence is not fitment.

Generic UDS services worth naming because every clear needs them: session
control 0x10, tester present 0x3E, read codes 0x19, clear codes 0x14, read
data 0x22, routines 0x31 (start 31 01, stop 31 02, results 31 03), unit
reset 0x11, security access 0x27. Write-data (0x2E), input/output control
(0x2F) and download services (0x34/0x36/0x37) are deliberately **not** in
the registry: writing data or forcing outputs on brake/steering/battery
units is out of scope until a specific, captured, reviewed need exists.

## Not possible through the comma, and why

| Command class | Why not |
|---|---|
| Flash unit firmware | Signed images, security access, long transfers, brick risk on failure. Never a comma job for brake/steering/battery units. |
| Steering post-replacement calibration | Flashes the steering unit (observed in Toolbox). Same line as above, permanently. |
| Write gateway vehicle configuration | Values read in Toolbox; changing them reboots the gateway and wrong values can disable safety systems. |
| Unlock the gateway itself | Unlock comes via Toolbox/secure Ethernet on the separate diagnostic connector. The comma cannot mint it. |
| Units on buses the comma is not on | No relay; if the gateway does not forward diagnostics, those units are unreachable. Capture decides. |
| Routines with unknown identifiers/keys | Guessing bytes bricks units. Capture a real run first; then a routine can move to the possible list. |
| Toolbox subscription / server functions | Needs Tesla account, subscription, server approval or certificates. |
| Any service command while driving | Parked-only by design and by the state machine. No driving mode exists. |

## General staged ladder (all commands)

1. **Parked listen-only capture.** Owner runs Toolbox/Service Mode (clear,
   routine, bleed) while the comma logs party bus 0 with markers. Proves
   reachability and bytes, or proves the traffic never reaches bus 0.
   Cannot prove replay safety or key reuse.
2. **Read-only queries** after the panda gate: session, tester present,
   read codes/data, parked, compared against Toolbox answers.
3. **Clear codes parked** with confirmation, codes read and saved first,
   result read back after.
4. **Routines** last, one at a time, each with its own captured bytes,
   warning, and after-check. Brake/steering/battery routines need the
   service manual procedure around them, not just the bytes.

## Decisions needed (owner / Claude)

- Panda whitelist: done owner-directed (above). Claude to review the gate
  and the safety tests; flow-control frames are allowed by the transport
  byte check (needed if a unit answers multi-frame).
- Gateway-unlock detection: is unlock state visible on bus 0 (a frame to
  watch during capture), or must the screen ask the owner to confirm
  Toolbox unlocked it?
- Which unit addresses to prove first in capture: battery 0x602/0x612
  (u029 flagship) and steering 0x730 are the two with any evidence.
- Security-access key: if the seed/key exchange is captured, is the key
  reusable, time-bound, or one-time? Do not replay a captured key blindly.
