"""Pre-AP recognition gate: CAN sanity + fingerprint forcing.

Audit blocker: recognition was half done. Guided-setup opt-in
(NAPForcePreAP) existed and card.py refused pre-AP TX without it, but
nothing forced the fingerprint when the CAN table failed to match (a
real pre-AP car could land on MOCK), and nothing sanity-checked the bus
before honoring the opt-in (a persisted opt-in on the wrong car must not
produce pre-AP steering/stalk TX).

Rules (fail closed):
- Forcing only applies when fingerprinting matched NO car. A car that
  positively identifies as something else is never overridden.
- Forcing requires the explicit persistent opt-in AND the required
  pre-AP messages present on bus 0 with exact lengths (the panda RX
  check set in tesla_preap.h). Any missing/wrong-length message: no
  force, dashcam/MOCK as before.
- No new CAN signals: these are the existing RX-checked messages.
- Late is not wrong. With the opt-in, a car whose messages are only missing
  gets up to LATE_WAIT_S to send them. Giving up after the normal 2 s would
  leave the whole drive in dashcam mode because one module woke up late. A
  wrong length ends the wait at once: that is another car.
"""
import time

LATE_WAIT_S = 120.

PREAP_FINGERPRINT = "TESLA_MODEL_S_PREAP"

# addr -> exact length, mirroring preap_rx_checks in tesla_preap.h.
REQUIRED_BUS0_MESSAGES = {
  0x45: 8,    # STW_ACTN_RQ stalk
  0x108: 8,   # DI_torque1
  0x118: 6,   # DI_torque2 gear
  0x155: 8,   # ESP_B speed
  0x20A: 8,   # BrakeMessage
  0x318: 8,   # GTW_carState doors
  0x368: 8,   # DI_state cruise
  0x370: 8,   # EPAS_sysStatus steering
}


def preap_can_sanity(bus0_fingerprint):
  """Return (ok, problems) for a bus-0 {addr: length} fingerprint dict."""
  problems = []
  for addr, length in REQUIRED_BUS0_MESSAGES.items():
    seen = (bus0_fingerprint or {}).get(addr)
    if seen is None:
      problems.append(f"missing 0x{addr:X}")
    elif seen != length:
      problems.append(f"0x{addr:X} length {seen} != {length}")
  return (not problems), problems


def decide_forced_preap(candidate, opt_in, fingerprints):
  """Return PREAP_FINGERPRINT to force, or None to keep `candidate`.

  fingerprints: {bus: {addr: length}} as built by can_fingerprint().
  """
  if candidate is not None:
    return None  # positively identified (or MOCK handled by caller): never override
  if not opt_in:
    return None
  ok, _ = preap_can_sanity((fingerprints or {}).get(0, {}))
  return PREAP_FINGERPRINT if ok else None


def wait_for_late_messages(can_recv, fingerprints, limit_s=LATE_WAIT_S, clock=time.monotonic):
  """Keep listening while required bus-0 messages are missing. Adds what arrives to `fingerprints`.

  Returns the seconds waited. Only listens, and never relaxes the rule itself:
  decide_forced_preap() still needs every message with its exact length.
  """
  bus0 = fingerprints.setdefault(0, {})
  start = clock()
  while clock() - start < limit_s:
    ok, problems = preap_can_sanity(bus0)
    if ok or not all(p.startswith("missing") for p in problems):
      break
    for can_packet in can_recv(wait_for_one=True):
      for can in can_packet:
        if can.src < 128:
          fingerprints.setdefault(can.src, {})[can.address] = len(can.dat)
  return clock() - start
