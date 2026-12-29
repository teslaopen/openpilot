"""Service commands (Tesla Toolbox style) through the comma: catalog + engine.

Owner direction 2026-12-29, in two steps: "add every toolbox command
possible that can be sent through the comma", "start with u029", then
"unblock the diagnostic addresses in the software" + "after a warning
prompt on the comma".

Transmit is gated four deep, and every gate must hold:
  1. Setting NAPDiagnosticCommands on (off by default; turning it on needs
     the safety warning accepted on screen; the panda learns the flag when
     the car is turned on, like automatic wipers).
  2. This module: parked, per-command confirmation accepted, exact known
     payload and address only. Unknown routine bytes never send.
  3. Panda (safety board): diagnostic addresses 0x602/0x730 whitelisted,
     TX hook requires the flag, gear Park known and fresh, speed zero,
     controls not allowed, bus 0, length 8, sane ISO-TP first byte,
     50 ms rate limit. Anything missing is a violation, fail closed.
  4. The car itself: gateway unlock state and unit reachability decide
     whether anything answers. Silence is a valid, logged result.

What can actually send today: known-payload requests to 0x602/0x730 parked
(session, tester present, read codes/data, and the generic clears with
their confirmations). The BMS_u029 clear itself cannot send: its routine
bytes are unknown until a parked capture of a real Toolbox/Service clear
proves them. The first sendable stage is the reachability proof: session
10 03 to 0x602 parked, expecting 50 03 back on 0x612, request and response
logged. That proves the battery unit answers from bus 0; it cannot prove
the routine identifier or that a clear would succeed.
  - The car gateway must be unlocked before most service routines answer,
    and the unlock itself needs Tesla's service path (Toolbox / secure
    Ethernet). The comma cannot unlock the gateway.
  - Several routine identifier bytes are simply unknown. They are recorded
    as unknown here, never invented. The parked listen-only capture stage
    (record while Toolbox or Service Mode runs the real clear) is how those
    bytes get proven.

Flagship command, owner direction 2026-12-29: clear BMS_u029, the battery
management system (BMS) alert "maximum charge level reduced" that latches
and caps charging at about 50% or lower. Clearing without repairing the
weak/shorting brick that set it just brings the alert back, and charging
hard to hunt the bad module after a clear carries a thermal-runaway risk.
The warning text on that command says so plainly.

Evidence grades used below:
  proven_in_code  - address/bytes verified in this repository
  observed        - seen in Toolbox on the owner's April-2013 car, 2026-12-24
  public_report   - single public source, not verified by us
  standard_service- the service byte is the industry-standard UDS
                    (Unified Diagnostic Services) definition; fitment on
                    this car is unproven
  unproven        - plausible class, no evidence for this car yet

Full catalog and staged ladder: docs/tesla-open/toolbox-commands-through-comma.md
"""
from dataclasses import dataclass, field

# ----- gates: every one of these must pass before any transmit exists -----
GATE_PANDA = "setting on after warning + panda parked diagnostic gate (flag, Park, stopped, controls off)"
GATE_GATEWAY = "car gateway unlocked (Toolbox / Service Mode unlock)"
GATE_REACH = "target unit proven reachable from the comma's bus (party bus 0)"
GATE_BYTES = "exact routine bytes proven by a parked capture of a real clear"
GATE_BRICK = "brick voltages checked before and after"
GATE_PARKED = "car parked, confirmation accepted on screen"

ALL_GATES = (GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_BRICK, GATE_PARKED)

RISK_READ = "read only"
RISK_CLEAR = "clear codes"
RISK_CLEAR_LATCHED = "clear a latched limit"
RISK_ROUTINE = "run a service routine"
RISK_RESET = "reset a unit"
RISK_SECURITY = "security access"
RISK_IMPOSSIBLE = "not possible through the comma"


@dataclass(frozen=True)
class Command:
  id: str
  name: str                 # plain language, acronyms defined
  group: str                # "possible" (gated) or "impossible"
  ecu: str                  # plain name of the unit
  address: int | None       # diagnostic request address, None = unknown
  response_address: int | None
  bus: str
  risk: str
  evidence: str
  payload: bytes | None     # UDS payload template, None = bytes unknown
  security_access: str      # "yes" / "likely" / "no" / "unknown"
  gates: tuple
  what: str                 # what it does, plain words
  warning: str = ""
  confirmations: int = 1    # on-screen confirmations the state machine wants

  @property
  def sendable(self) -> bool:
    """Known payload + whitelisted address: may send when every gate holds."""
    # Reads and generic code clears may send. Routines, resets and security
    # access wait for byte proof from a captured real run, even where a
    # public report names bytes: a wrong routine can open contactors.
    return (self.group == "possible" and self.payload is not None
            and self.address in (0x602, 0x730)
            and self.risk in (RISK_READ, RISK_CLEAR))


_BMS_GATES = (GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_PARKED)
_BMS_ROUTINE_GATES = (GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED)

COMMANDS = (
  # ===== flagship: BMS_u029 =====
  Command(
    id="clear_bms_u029",
    name="Clear maximum-charge-reduced limit (BMS_u029)",
    group="possible",
    ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="drivetrain bus at the diagnostic connector (public report); "
        "reachability from party bus 0, where the comma sits, is unproven",
    risk=RISK_CLEAR_LATCHED,
    evidence="public_report",
    payload=None,  # routine identifier bytes unknown; never invent them
    security_access="likely",
    gates=_BMS_ROUTINE_GATES + (GATE_BRICK,),
    what=("Clears the latched battery alert that caps charging at about 50% or lower. "
          "The alert sets when a weak or shorting brick is detected "
          "(BMS_w117_SW_Delta_SOC_Weak_Short with silent limiting on) and the target "
          "maximum brick voltage is held near 50% state of charge. A commercial "
          "dongle/app claims to clear it over a cable connection, which shows a "
          "car-network clear exists in principle; the bus, address and bytes are "
          "unproven by us. A commercial alert list names the Toolbox procedure "
          "PROC_BMS_X_CLEAR-SOC1-SNAPSHOT (single source, unverified)."),
    warning=("Fix the battery first. Clearing without repairing or rebalancing the "
             "weak brick brings the alert straight back. Charging to hunt for the bad "
             "module after a clear can overheat that module (thermal runaway). Clear "
             "only after repair/rebalance, or for careful diagnostic charging while "
             "watching every brick voltage. This cannot run yet: no diagnostic "
             "transmit, gateway locked, battery unit reachability and routine bytes "
             "unproven."),
    confirmations=2,
  ),
  # ===== reachability proof: first sendable stage =====
  Command(
    id="reachability_bms_session",
    name="Reachability proof: open battery diagnostic session (10 03)",
    group="possible", ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="sent on party bus 0; whether the battery unit answers there is the question",
    risk=RISK_READ, evidence="public_report",
    payload=bytes([0x10, 0x03]),
    security_access="no", gates=_BMS_GATES,
    what=("Stage 1, sendable parked after the warning: you tap, the comma sends "
          "one extended-session request (10 03) to 0x602 and logs whatever comes "
          "back. A 50 03 answer on 0x612 proves the battery unit is reachable "
          "from the comma's bus. Silence proves it is not reachable that way, "
          "or the gateway is locked. This cannot prove the BMS_u029 routine "
          "bytes or that a clear would succeed."),
    warning="Parked, gear in Park. One request frame; nothing is cleared or changed.",
  ),
  Command(
    id="reachability_eps_session",
    name="Reachability proof: open steering diagnostic session (10 03)",
    group="possible", ecu="Electric power steering (EPS/EPAS)",
    address=0x730, response_address=None,
    bus="sent on party bus 0; pre-Autopilot fitment of 0x730 unproven",
    risk=RISK_READ, evidence="proven_in_code",
    payload=bytes([0x10, 0x03]),
    security_access="no",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_PARKED),
    what=("Same proof for the steering unit at 0x730: one session request parked, "
          "answer logged. Proves reachability only."),
    warning="Parked, gear in Park. One request frame; nothing is cleared or changed.",
  ),
  # ===== battery unit: read / clear / known routines (public report) =====
  Command(
    id="read_dtcs_bms",
    name="Read battery fault codes",
    group="possible", ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="drivetrain bus (public report); party-bus reachability unproven",
    risk=RISK_READ, evidence="public_report",
    payload=bytes([0x19, 0x02, 0xFF]),  # read diagnostic trouble codes by status mask
    security_access="likely", gates=_BMS_GATES,
    what="Asks the battery unit which fault codes it holds. Read only; changes nothing.",
  ),
  Command(
    id="clear_dtcs_bms",
    name="Clear battery fault codes",
    group="possible", ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="drivetrain bus (public report); party-bus reachability unproven",
    risk=RISK_CLEAR, evidence="public_report",
    payload=bytes([0x14, 0xFF, 0xFF, 0xFF]),  # clear all diagnostic trouble codes
    security_access="likely", gates=_BMS_GATES,
    what="Erases stored battery fault codes. Latched limits like BMS_u029 may need "
         "their own routine (see the flagship command), not this generic clear.",
    warning="Clearing codes without fixing the cause hides the evidence and the "
            "codes return. Read and save the codes first.",
    confirmations=2,
  ),
  Command(
    id="bms_routine_clear_contactor_stress",
    name="Clear contactor stress counter (battery routine 04 06)",
    group="possible", ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="drivetrain bus (public report); party-bus reachability unproven",
    risk=RISK_ROUTINE, evidence="public_report",
    payload=bytes([0x31, 0x01, 0x04, 0x06]),
    security_access="yes", gates=_BMS_ROUTINE_GATES,
    what="Starts the battery routine that clears the contactor stress count "
         "(routine family 31 01 04 xx, public forum report). Not the BMS_u029 clear.",
    warning="Only after the contactor cause is understood. Wrong routine bytes on "
            "the battery unit can open contactors or latch new faults.",
    confirmations=2,
  ),
  Command(
    id="bms_routine_reset_wot_counter",
    name="Reset wide-open-throttle counter (battery routine 04 07)",
    group="possible", ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="drivetrain bus (public report); party-bus reachability unproven",
    risk=RISK_ROUTINE, evidence="public_report",
    payload=bytes([0x31, 0x01, 0x04, 0x07]),
    security_access="yes", gates=_BMS_ROUTINE_GATES,
    what="Starts the battery routine that resets the wide-open-throttle counter "
         "(public forum report).",
    confirmations=2,
  ),
  Command(
    id="bms_routine_open_positive_contactor",
    name="Open positive contactor test (battery routine 04 02)",
    group="possible", ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="drivetrain bus (public report); party-bus reachability unproven",
    risk=RISK_ROUTINE, evidence="public_report",
    payload=bytes([0x31, 0x01, 0x04, 0x02]),
    security_access="yes", gates=_BMS_ROUTINE_GATES,
    what="Routine tied to the open-positive-contactor fault (w023) in the public "
         "report. Opens a high-voltage contactor: parked, qualified person only.",
    warning="High-voltage switching. Never while driving, never as a guess.",
    confirmations=2,
  ),
  Command(
    id="security_access_bms",
    name="Battery security access: request seed",
    group="possible", ecu="Battery management system (BMS)",
    address=0x602, response_address=0x612,
    bus="drivetrain bus (public report); party-bus reachability unproven",
    risk=RISK_SECURITY, evidence="public_report",
    payload=bytes([0x27, 0x05]),  # request seed; send-key is 27 06
    security_access="yes", gates=_BMS_GATES,
    what="First half of the seed-and-key unlock the battery unit wants before "
         "routines (27 05 request seed, 27 06 send key, public report). The key "
         "calculation is unknown to us, so this cannot complete today.",
  ),
  # ===== steering unit: address proven in code for HW1 cars =====
  Command(
    id="read_dtcs_eps",
    name="Read steering fault codes",
    group="possible", ecu="Electric power steering (EPS/EPAS)",
    address=0x730, response_address=None,
    bus="party bus 0 if the unit answers there; address is in this repo's "
        "fingerprints for Autopilot-1 cars, fitment on the pre-Autopilot car unproven",
    risk=RISK_READ, evidence="proven_in_code",
    payload=bytes([0x19, 0x02, 0xFF]),
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_PARKED),
    what="Asks the steering unit which fault codes it holds. Read only.",
  ),
  Command(
    id="clear_dtcs_eps",
    name="Clear steering fault codes",
    group="possible", ecu="Electric power steering (EPS/EPAS)",
    address=0x730, response_address=None,
    bus="party bus 0 if the unit answers there; pre-Autopilot fitment unproven",
    risk=RISK_CLEAR, evidence="proven_in_code",
    payload=bytes([0x14, 0xFF, 0xFF, 0xFF]),
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_PARKED),
    what="Erases stored steering fault codes.",
    warning="Steering faults can mean lost assist. Read and save codes first; "
            "clear only parked, then prove assist before driving.",
    confirmations=2,
  ),
  Command(
    id="epas_clear_angle_offsets",
    name="Clear steering angle offsets (Toolbox routine)",
    group="possible", ecu="Electric power steering (EPS/EPAS)",
    address=0x730, response_address=None,
    bus="party bus 0 if the unit answers there; pre-Autopilot fitment unproven",
    risk=RISK_ROUTINE, evidence="observed",
    payload=None,
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="Toolbox lists 'EPAS ESP - Clear Angle Offsets' on the April-2013 car "
         "(seen 2026-12-24). Routine bytes unknown; capture a real run to learn them.",
    confirmations=2,
  ),
  # ===== generic UDS services (standard bytes, fitment unproven) =====
  Command(
    id="session_control_extended",
    name="Open extended diagnostic session",
    group="possible", ecu="Any unit that answers diagnostics",
    address=None, response_address=None,
    bus="whichever bus the target unit is proven on",
    risk=RISK_READ, evidence="standard_service",
    payload=bytes([0x10, 0x03]),
    security_access="no",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_PARKED),
    what="Session control (service 0x10, extended session 0x03): the door-opener "
         "most units want before reads, clears and routines. The battery report "
         "uses this exact session.",
  ),
  Command(
    id="tester_present",
    name="Keep diagnostic session alive (tester present)",
    group="possible", ecu="Any unit that answers diagnostics",
    address=None, response_address=None,
    bus="whichever bus the target unit is proven on",
    risk=RISK_READ, evidence="standard_service",
    payload=bytes([0x3E, 0x00]),
    security_access="no",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_PARKED),
    what="Tester present (service 0x3E): sent every couple of seconds so the unit "
         "does not drop the diagnostic session mid-job.",
  ),
  Command(
    id="read_data_vin",
    name="Read vehicle identification number (data F190)",
    group="possible", ecu="Any unit that answers diagnostics",
    address=None, response_address=None,
    bus="whichever bus the target unit is proven on",
    risk=RISK_READ, evidence="standard_service",
    payload=bytes([0x22, 0xF1, 0x90]),
    security_access="no",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_PARKED),
    what="Read data by identifier (service 0x22); F190 is the standard vehicle "
         "identification number (VIN) identifier. A safe first query to prove a "
         "unit answers at all. Other identifiers are unit-specific and unknown "
         "until captured.",
  ),
  Command(
    id="ecu_reset",
    name="Reset a unit (hard reset)",
    group="possible", ecu="Any unit that answers diagnostics",
    address=None, response_address=None,
    bus="whichever bus the target unit is proven on",
    risk=RISK_RESET, evidence="standard_service",
    payload=bytes([0x11, 0x01]),
    security_access="likely",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="Unit reset (service 0x11, hard reset 0x01). Some clears only take "
         "effect after the unit restarts.",
    warning="Resetting the wrong unit, or at the wrong moment, can drop steering "
            "assist, open contactors, or latch new faults. Parked only, one unit "
            "at a time, prove the car afterwards.",
    confirmations=2,
  ),
  Command(
    id="clear_dtcs_all",
    name="Clear all fault codes (Toolbox PROC_X_CLEAR-DTCS)",
    group="possible", ecu="Whole car, via gateway",
    address=None, response_address=None,
    bus="gateway-mediated; address unknown",
    risk=RISK_CLEAR, evidence="public_report",
    payload=None,
    security_access="likely",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="Tesla service documents describe latched fault codes clearing via the "
         "Service Mode panel or the Toolbox routine PROC_X_CLEAR-DTCS. The routine "
         "lives in vehicle firmware; its car-network bytes are unknown.",
    warning="Whole-car clear erases evidence everywhere at once. Read first.",
    confirmations=2,
  ),
  # ===== routines observed in Toolbox on the April-2013 car, bytes unknown =====
  Command(
    id="esp_bleed_fl_rr",
    name="Brake bleed, front-left / rear-right diagonal (Toolbox routine)",
    group="possible", ecu="Stability/anti-lock brake unit (ESP)",
    address=None, response_address=None, bus="party bus 0 (unit is on it; diagnostic address unknown)",
    risk=RISK_ROUTINE, evidence="observed", payload=None,
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="One of only two brake-authority routines Toolbox showed on this car "
         "(2026-12-24): pump and valves run about 5 seconds. Only during a real "
         "fluid bleed with pressure bleeder and catch bottles, per service manual.",
    warning="This moves brake fluid under pressure. Never as a test press.",
    confirmations=2,
  ),
  Command(
    id="esp_bleed_fr_rl",
    name="Brake bleed, front-right / rear-left diagonal (Toolbox routine)",
    group="possible", ecu="Stability/anti-lock brake unit (ESP)",
    address=None, response_address=None, bus="party bus 0 (unit is on it; diagnostic address unknown)",
    risk=RISK_ROUTINE, evidence="observed", payload=None,
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="The other diagonal bleed routine. Same rules as front-left/rear-right.",
    warning="This moves brake fluid under pressure. Never as a test press.",
    confirmations=2,
  ),
  Command(
    id="epb_service_retract",
    name="Parking brake service retract (Toolbox routine)",
    group="possible", ecu="Electric parking brake (EPB)",
    address=None, response_address=None, bus="unknown",
    risk=RISK_ROUTINE, evidence="observed", payload=None,
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="Toolbox showed two 'enter service mode' variants that fully retract the "
         "parking-brake caliper piston for pad work; one needs the gateway "
         "unlocked. Routine bytes unknown.",
    warning="A retracted parking brake does not hold the car. Chock wheels.",
    confirmations=2,
  ),
  Command(
    id="epb_configuration",
    name="Parking brake configuration relearn (Toolbox routine)",
    group="possible", ecu="Electric parking brake (EPB)",
    address=None, response_address=None, bus="unknown",
    risk=RISK_ROUTINE, evidence="observed", payload=None,
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="Clears the stored caliper type so it relearns at next gateway "
         "configuration (seen in Toolbox 2026-12-24). Bytes unknown.",
    confirmations=2,
  ),
  Command(
    id="esp_configuration",
    name="Stability unit configuration (Toolbox routine)",
    group="possible", ecu="Stability/anti-lock brake unit (ESP)",
    address=None, response_address=None, bus="party bus 0 (diagnostic address unknown)",
    risk=RISK_ROUTINE, evidence="observed", payload=None,
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="The one routine actually run on this car (2026-12-24); it passed. "
         "Bytes unknown until captured.",
    confirmations=2,
  ),
  Command(
    id="chassis_subsystem_check",
    name="Chassis subsystem check (Toolbox diagnostic)",
    group="possible", ecu="Chassis units",
    address=None, response_address=None, bus="unknown",
    risk=RISK_READ, evidence="observed", payload=None,
    security_access="unknown",
    gates=(GATE_PANDA, GATE_GATEWAY, GATE_REACH, GATE_BYTES, GATE_PARKED),
    what="Toolbox chassis check seen in the catalog for this car. What it asks "
         "each unit is unknown until captured.",
  ),
  # ===== not possible through the comma, and why =====
  Command(
    id="firmware_flash", name="Flash unit firmware", group="impossible",
    ecu="Any unit", address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="unproven", payload=None,
    security_access="yes", gates=(),
    what="Firmware download needs signed images, security access, long "
         "multi-frame transfers and recovery paths. The comma must never be a "
         "flashing tool for brake, steering or battery units; a failed flash "
         "bricks the unit. Toolbox/Service only.",
  ),
  Command(
    id="gateway_config_write", name="Write gateway vehicle configuration", group="impossible",
    ecu="Gateway", address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="observed", payload=None,
    security_access="yes", gates=(),
    what="Configuration values were read in Toolbox (2026-12-24) and changing "
         "them reboots the gateway. Wrong values can disable safety systems. "
         "Not a comma job.",
  ),
  Command(
    id="gateway_unlock", name="Unlock the gateway itself", group="impossible",
    ecu="Gateway", address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="observed", payload=None,
    security_access="yes", gates=(),
    what="On this Tegra-era car the unlock comes through Toolbox over the "
         "separate Ethernet/coax diagnostic connector (proxy/secure-Ethernet "
         "path), confirmed available in Toolbox 3 on this car. The comma has "
         "no path to mint that unlock; it can only work inside an unlock "
         "someone else opened, if the gates ever pass.",
  ),
  Command(
    id="other_bus_units", name="Commands to units on buses the comma is not on", group="impossible",
    ecu="Units on drivetrain/body buses", address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="unproven", payload=None,
    security_access="unknown", gates=(),
    what="The comma sits on party bus 0 with no relay. If the gateway does not "
         "forward diagnostic frames to another bus, units there (possibly "
         "including the battery unit) are unreachable no matter the software. "
         "The parked capture stage answers this: if a real clear's frames "
         "never appear on bus 0, the comma cannot do that clear.",
  ),
  Command(
    id="unknown_routines", name="Routines with unknown identifiers or keys", group="impossible",
    ecu="Any unit", address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="unproven", payload=None,
    security_access="yes", gates=(),
    what="Most Toolbox catalog entries (including ones that do not apply to "
         "this car) hide their routine bytes and security keys. Guessing bytes "
         "at a brake, steering or battery unit is how units get bricked. "
         "Capture first, then a routine moves to the possible list.",
  ),
  Command(
    id="subscription_server", name="Toolbox subscription / server functions", group="impossible",
    ecu="Tesla servers", address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="unproven", payload=None,
    security_access="yes", gates=(),
    what="Anything needing a Toolbox subscription, Tesla account, server-side "
         "approval or certificate cannot be reproduced by the comma.",
  ),
  Command(
    id="epas_post_replacement", name="Steering post-replacement calibration (flashes steering unit)",
    group="impossible", ecu="Electric power steering (EPS/EPAS)",
    address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="observed", payload=None,
    security_access="yes", gates=(),
    what="Toolbox lists a Bosch steering calibration / post-replacement routine "
         "that flashes the steering unit. Flashing steering is out of scope "
         "for the comma, permanently.",
  ),
  Command(
    id="drive_commands", name="Any service command while driving", group="impossible",
    ecu="Any unit", address=None, response_address=None, bus="-",
    risk=RISK_IMPOSSIBLE, evidence="proven_in_code", payload=None,
    security_access="unknown", gates=(),
    what="Diagnostic sessions, clears and routines are parked-only, by design "
         "and by the state machine in this module. There is no driving mode.",
  ),
)

BY_ID = {c.id: c for c in COMMANDS}
POSSIBLE = tuple(c for c in COMMANDS if c.group == "possible")
IMPOSSIBLE = tuple(c for c in COMMANDS if c.group == "impossible")
FLAGSHIP = BY_ID["clear_bms_u029"]


def why_not_yet(command: Command) -> str:
  """Plain reason a command cannot run today."""
  if command.group == "impossible":
    return "Not possible through the comma."
  if command.sendable:
    return ("Sendable parked once the Service commands setting is on (warning "
            "accepted, panda flag learned at car turn-on), gear in Park, and "
            "the confirmation accepted. The unit may still not answer if the "
            "gateway is locked or it is not reachable from bus 0.")
  reasons = ["the Service commands setting and panda parked gate must both hold"]
  if GATE_GATEWAY in command.gates:
    reasons.append("the gateway must be unlocked by Toolbox/Service Mode first")
  if command.address is None:
    reasons.append("the unit's diagnostic address is unknown")
  elif "unproven" in command.bus:
    reasons.append("the unit is not proven reachable from the comma's bus")
  if command.payload is None:
    reasons.append("the exact routine bytes are unknown (capture a real run first)")
  if command.security_access in ("yes", "likely"):
    reasons.append("security access (seed and key) is needed and the key is unknown")
  return "Cannot run yet: " + "; ".join(reasons) + "."


# ----- ISO-TP (ISO 15765-2) transport over classic 8-byte CAN frames -----
# Single frame:  [0x0L, payload...]              L = payload length 1..7
# First frame:   [0x10|len>>8, len&0xFF, first 6 payload bytes]
# Consecutive:   [0x20|seq, next 7 payload bytes] seq counts 1..15,0,1...
# Flow control:  [0x30, block size, separation time]
# Padding byte 0x00; whether Tesla units care about padding is unproven.

def isotp_encode(payload: bytes) -> list:
  if not payload:
    raise ValueError("empty payload")
  if len(payload) <= 7:
    frame = bytes([len(payload)]) + payload
    return [frame + bytes(8 - len(frame))]
  if len(payload) > 0xFFF:
    raise ValueError("payload too long for classic ISO-TP first frame")
  frames = [bytes([0x10 | (len(payload) >> 8), len(payload) & 0xFF]) + payload[:6]]
  rest, seq = payload[6:], 1
  while rest:
    chunk, rest = rest[:7], rest[7:]
    frame = bytes([0x20 | (seq & 0x0F)]) + chunk
    frames.append(frame + bytes(8 - len(frame)))
    seq = (seq + 1) & 0x0F
  return frames


def isotp_flow_control(block_size: int = 0, separation_ms: int = 0) -> bytes:
  return bytes([0x30, block_size & 0xFF, separation_ms & 0xFF]) + bytes(5)


class IsoTpDecoder:
  """Reassembles one ISO-TP message from received frames, in order."""

  def __init__(self):
    self.reset()

  def reset(self):
    self._expected = None
    self._buf = bytearray()
    self._next_seq = 1

  @property
  def complete(self) -> bool:
    return self._expected is not None and len(self._buf) >= self._expected

  def feed(self, frame: bytes) -> bytes | None:
    """Returns the full payload when complete, else None. Raises on bad frames."""
    if not frame:
      raise ValueError("empty frame")
    kind = frame[0] >> 4
    if kind == 0x0:  # single frame
      length = frame[0] & 0x0F
      if length == 0 or length > 7 or len(frame) < 1 + length:
        raise ValueError("bad single frame length")
      self.reset()
      return bytes(frame[1:1 + length])
    if kind == 0x1:  # first frame
      self._expected = ((frame[0] & 0x0F) << 8) | frame[1]
      if self._expected <= 7:
        raise ValueError("first frame for a short payload")
      self._buf = bytearray(frame[2:8])
      self._next_seq = 1
      return None
    if kind == 0x2:  # consecutive frame
      if self._expected is None:
        raise ValueError("consecutive frame with no first frame")
      if (frame[0] & 0x0F) != self._next_seq:
        raise ValueError(f"sequence gap: got {frame[0] & 0x0F}, want {self._next_seq}")
      self._next_seq = (self._next_seq + 1) & 0x0F
      self._buf += frame[1:8]
      if self.complete:
        payload = bytes(self._buf[:self._expected])
        self.reset()
        return payload
      return None
    if kind == 0x3:  # flow control: not payload
      return None
    raise ValueError(f"unknown ISO-TP frame type {kind}")


# ----- UDS (Unified Diagnostic Services) response parsing -----
NEGATIVE_REASONS = {
  0x10: "general reject",
  0x11: "service not supported",
  0x12: "sub-function not supported",
  0x13: "wrong message length or format",
  0x14: "response too long",
  0x21: "unit busy, repeat request",
  0x22: "conditions not correct",
  0x24: "request sequence error",
  0x31: "request out of range",
  0x33: "security access denied",
  0x35: "invalid key",
  0x36: "exceeded number of attempts",
  0x37: "required time delay not expired",
  0x70: "upload/download not accepted",
  0x72: "general programming failure",
  0x78: "response pending (unit still working)",
  0x7E: "sub-function not supported in this session",
  0x7F: "service not supported in this session",
}


@dataclass(frozen=True)
class UdsResponse:
  ok: bool
  service: int
  data: bytes = b""
  negative_code: int | None = None

  @property
  def pending(self) -> bool:
    return self.negative_code == 0x78

  def describe(self) -> str:
    if self.ok:
      return f"positive response to service 0x{self.service:02X}, {len(self.data)} data bytes"
    reason = NEGATIVE_REASONS.get(self.negative_code, "unknown reason")
    return f"negative response to service 0x{self.service:02X}: {reason} (0x{self.negative_code:02X})"


def parse_uds_response(payload: bytes) -> UdsResponse:
  if not payload:
    raise ValueError("empty UDS payload")
  if payload[0] == 0x7F:
    if len(payload) < 3:
      raise ValueError("short negative response")
    return UdsResponse(ok=False, service=payload[1], negative_code=payload[2])
  return UdsResponse(ok=True, service=payload[0] - 0x40, data=payload[1:])


def parse_dtc_list(data: bytes) -> list:
  """Data after a 0x59 0x02 positive response: status mask byte, then
  4 bytes per code (3 code bytes + 1 status byte). Returns (code, status)."""
  if not data:
    return []
  body = data[1:] if len(data) >= 1 and (len(data) - 1) % 4 == 0 else data
  return [(body[i:i + 3].hex().upper(), body[i + 3]) for i in range(0, len(body) - 3, 4)]


# ----- parked-only + confirmation state machine; gated transmit -----
class TransmitBlocked(RuntimeError):
  pass


@dataclass
class CommandSession:
  """One command, gated: setting on, parked, confirmations accepted,
  known payload, whitelisted address. The sender is injected by the page
  (sendcan publisher); tests inject a recorder. No sender = no transmit.
  """
  command: Command
  speed_mph_fn: object = field(default=lambda: 0.0)
  setting_on_fn: object = field(default=lambda: False)
  sender: object = None  # callable(address, frame_bytes) or None
  log_fn: object = None  # callable(dict) or None
  _confirmations_done: int = 0
  _built: list | None = None
  sent_frames: list = field(default_factory=list)

  @property
  def parked(self) -> bool:
    try:
      return abs(float(self.speed_mph_fn())) < 0.5
    except Exception:
      return False

  @property
  def setting_on(self) -> bool:
    try:
      return bool(self.setting_on_fn())
    except Exception:
      return False

  @property
  def transmit_allowed(self) -> bool:
    return (self.command.sendable and self.setting_on and self.parked
            and self._confirmations_done >= self.command.confirmations
            and self.sender is not None)

  def unmet_gates(self) -> tuple:
    gates = []
    if not self.setting_on:
      gates.append(GATE_PANDA)
    if not self.parked:
      gates.append(GATE_PARKED)
    if self.command.payload is None:
      gates.append(GATE_BYTES)
    if self.command.address not in (0x602, 0x730):
      gates.append(GATE_REACH)
    return tuple(gates)

  def confirm(self) -> bool:
    """One on-screen confirmation. Refused unless parked and setting on."""
    if self.command.group == "impossible" or not self.parked or not self.setting_on:
      return False
    self._confirmations_done += 1
    return True

  @property
  def ready_to_build(self) -> bool:
    return (self.command.group == "possible" and self.parked
            and self._confirmations_done >= self.command.confirmations
            and self.command.payload is not None)

  def build_frames(self) -> list:
    """Frame bytes for display/logging, and for transmit when gated in."""
    if self.command.group == "impossible":
      raise TransmitBlocked("not possible through the comma")
    if not self.parked:
      raise TransmitBlocked("car is not parked")
    if self._confirmations_done < self.command.confirmations:
      raise TransmitBlocked("confirmation not accepted")
    if self.command.payload is None:
      raise TransmitBlocked("routine bytes unknown; capture a real run first")
    self._built = isotp_encode(self.command.payload)
    return list(self._built)

  def transmit(self) -> list:
    """Send through the injected sender. Every gate rechecked here."""
    if self.command.group == "impossible":
      raise TransmitBlocked("not possible through the comma")
    if not self.setting_on:
      raise TransmitBlocked("Service commands setting is off (warning not accepted)")
    if not self.parked:
      raise TransmitBlocked("car is not parked")
    if self._confirmations_done < self.command.confirmations:
      raise TransmitBlocked("confirmation not accepted")
    if self.command.payload is None:
      raise TransmitBlocked("routine bytes unknown; capture a real run first")
    if self.command.address not in (0x602, 0x730):
      raise TransmitBlocked("address is not in the panda diagnostic whitelist")
    if self.command.risk not in (RISK_READ, RISK_CLEAR):
      raise TransmitBlocked("routines, resets and security access wait for byte proof from a captured real run")
    if self.sender is None:
      raise TransmitBlocked("no sender wired")
    frames = self.build_frames()
    for frame in frames:
      self.sender(self.command.address, frame)
      self.sent_frames.append((self.command.address, frame))
      if self.log_fn is not None:
        self.log_fn({"type": "diagnostic_tx", "command": self.command.id,
                     "address": self.command.address, "frame": frame.hex()})
    return frames

  def summary_lines(self) -> list:
    c = self.command
    lines = [c.name, c.what]
    if c.warning:
      lines.append("Warning: " + c.warning)
    lines.append(why_not_yet(c))
    if c.payload is not None:
      frames = isotp_encode(c.payload)
      addr = f"0x{c.address:03X}" if c.address is not None else "address unknown"
      lines.append(f"Would send to {addr}: " +
                   " / ".join(f.hex(" ").upper() for f in frames) +
                   " (sent only parked, setting on, confirmed)")
    return lines


# ----- device wiring (lazy imports: host tests never need messaging) -----
def default_log_dir() -> str:
  import os
  if os.path.isdir("/data/media/0"):
    return "/data/media/0/toolbox_commands"
  return os.path.expanduser("~/toolbox_commands")


class DiagnosticLog:
  """JSON-lines log of every diagnostic request sent and response seen."""

  def __init__(self, out_dir=None):
    import os
    import time
    self._dir = out_dir or default_log_dir()
    os.makedirs(self._dir, exist_ok=True)
    self.path = os.path.join(self._dir, time.strftime("toolbox_%Y%m%d_%H%M%S.jsonl"))
    self._file = open(self.path, "a", encoding="utf-8")

  def write(self, record: dict):
    import json
    import time
    self._file.write(json.dumps({"wall_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **record}) + "\n")
    self._file.flush()

  def close(self):
    try:
      self._file.close()
    except Exception:
      pass


class DiagnosticChannel:
  """sendcan sender + diagnostic response watcher for the settings pages.

  Created only when a page opens. Sending still goes through
  CommandSession.transmit gates and then the panda parked gate.
  """

  def __init__(self, log: DiagnosticLog | None = None):
    self._log = log
    self._pm = None
    self._can_sock = None
    self.responses = []  # (address, frame bytes) seen in 0x600..0x7FF
    self.decoder = IsoTpDecoder()
    self.last_payload = None

  def _ensure(self):
    if self._pm is None:
      from openpilot.cereal import messaging
      self._pm = messaging.PubMaster(["sendcan"])
      self._can_sock = messaging.sub_sock("can", timeout=0)

  def send(self, address: int, frame: bytes):
    self._ensure()
    from opendbc.car.can_definitions import CanData
    from openpilot.selfdrive.pandad import can_list_to_can_capnp
    self._pm.send("sendcan", can_list_to_can_capnp([CanData(address, bytes(frame), 0)], msgtype="sendcan"))

  def poll(self) -> list:
    """Drain received frames; keep diagnostic-range ones. Returns new ones."""
    self._ensure()
    from openpilot.cereal import messaging
    new = []
    for msg in messaging.drain_sock(self._can_sock):
      if msg.which() != "can":
        continue
      for frame in msg.can:
        if 0x600 <= frame.address <= 0x7FF:
          data = bytes(frame.dat)
          new.append((frame.address, data))
          self.responses.append((frame.address, data))
          if self._log is not None:
            self._log.write({"type": "diagnostic_rx", "address": frame.address, "frame": data.hex()})
          try:
            payload = self.decoder.feed(data)
          except ValueError:
            payload = None
            self.decoder.reset()
          if payload is not None:
            self.last_payload = payload
    return new

  def last_response_text(self) -> str:
    if self.last_payload is None:
      if self.responses:
        addr, data = self.responses[-1]
        return f"last frame 0x{addr:03X}: {data.hex(' ').upper()}"
      return "no answer yet"
    try:
      return parse_uds_response(self.last_payload).describe() + f" ({self.last_payload.hex(' ').upper()})"
    except ValueError:
      return f"answer bytes: {self.last_payload.hex(' ').upper()}"
