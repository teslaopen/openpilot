# Safety Model

Panda-layer invariants for the Pre-AP target. Source of truth is `opendbc_repo/opendbc/safety/modes/tesla_preap.h` — this doc explains the *why*.

## Relay and blocking

```c
{0x488, 0, 4, .check_relay = false, .disable_static_blocking = true}
```

Every Pre-AP TX entry uses both. Pre-AP has no harness relay hardware — the panda connects directly to the car's CAN bus. Standard openpilot assumes a relay that routes CAN between stock AP and panda when openpilot is inactive; setting `check_relay=true` would cause the panda to falsely detect a relay malfunction and block all TX permanently. `disable_static_blocking=true` is required for the same reason.

Tinkla handled this identically via `generic_rx_checks(false)` in the older panda API ("PreAP has no relay", `safety_tesla.h` line 1071, `tesla_unity_betaC3`). The modern API added `check_relay` and `disable_static_blocking` with restrictive defaults, so we explicitly opt out.

## RX checksum and counter validation

```c
{.msg = {{0x370, 0, 8, 25U, .ignore_quality_flag = true,
          .ignore_checksum = true, .ignore_counter = true}, ...}}
```

Pre-AP EPAS firmware uses a byte-sum checksum, but the exact algorithm has not been verified across every firmware version in the field. A mismatched validation caused a silent 21-second steering dropout during testing — the safety layer silently rejected EPAS messages, the car stopped steering, and no alert fired because the underlying RX check was "valid" from the framework's perspective.

Tinkla's RX checks also disabled checksum/counter validation. Once the checksum algorithm is verified across all in-the-wild EPAS firmware, these can be re-enabled.

All actual safety logic remains active:

- Steering angle + rate limits via `steer_angle_cmd_checks_vm()`
- `controls_allowed` gating on every TX
- Disengage on hands-on override (level >= 3)
- Disengage on EPAS error codes 6–9
- Doors, hood and trunk do not block or end engagement. A door or the hood shows a small warning while it reads open, and a sound if it opens while driving
- Gears do not end engagement. The panda blocks steering commands in reverse and while the gear is unknown, and blocks cruise steps, cruise engage and the pedal outside Drive. CANCEL is always allowed
  - Engaging needs a known gear (P, R, N or D) seen within 500 ms
  - Safety param bit 16 was the retired "ignore door sensors" setting. Do not reuse it
- Disengage on stalk cancel (with 600 ms echo filter)
- AEB events blocked from openpilot
- EPB `epasControl` mode validation
- Pedal TX gated by `ENABLE_PEDAL` flag + `get_longitudinal_allowed()`, Drive, and the driver's brake being off

## Conditional RX checks

`preap_rx_checks[]` is selected by the `ENABLE_PEDAL` flag. The pedal variant adds `0x552` at 50 Hz; the no-pedal variant omits it.

Reason: panda's `safety_tick` computes `timestep = 1e6 / frequency` unconditionally. `frequency=0` means divide-by-zero, which marks the check as lagging and trips `safetyRxChecksInvalid` → controls mismatch. A tester without a pedal hit this on `nap-release` in April 2026 — regression test lives in `test_tesla_preap.py::test_no_pedal_does_not_invalidate_rx_checks`.

## TX whitelist

```c
static const CanMsg PREAP_TX_MSGS[] = {
  {0x488, 0, 4, ...},  // DAS_steeringControl
  {0x2B9, 0, 8, ...},  // DAS_control
  {0x214, 0, 3, ...},  // EPB_epasControl
  {0x551, 0, 6, ...},  // Pedal on bus 0
  {0x551, 2, 6, ...},  // Pedal on bus 2 (alternate wiring)
  {0x45,  0, 8, ...},  // STW_ACTN_RQ (stalk spoof, single wipes)
  {0x3E9, 0, 8, ...},  // DAS_bodyControls (dipped beams only)
};
```

`0x45` is the stalk-action request message. We spoof it to drive stock Tesla CC when no pedal is installed (see [engagement.md](engagement.md)). Panda bounds it independently: CANCEL always allowed; the SET_ACCEL engage spoof requires controls allowed; one-unit speed steps (stalk ACC) additionally require `PREAP_FLAG_STALK_ACC`, controls allowed, DI cruise ENABLED, and are rate-limited to one per 200 ms; the 5-unit detent up and MAIN spoofs are always blocked. Every step up also has to stay at or below the maximum the driver's own lever set (`tesla_preap_driver_max_set`).

Bits 8 to 11 of the safety parameter carry the `NAPStalkPush` choice; 0 leaves everything as it was. With 1 the panda counts the driver's lever itself, from real `0x45` frames with a new counter (`preap_push_frame`): a full push moves the maximum by one unit instead of five, and a small click that is held moves it by one more after 0.45 s and then every 0.3 s, at most 20 in all. What that allows and the car's own 5 mph does not: after a full push down the comma may step cruise back up to one below the old maximum, and after a held click up it may step up by the counted amount. A push down never raises the maximum, a lost frame only makes a hold count less, and a gap of 0.25 s ends it.

The experimental choices 2 to 8 (engagement.md) count in the panda too. The only new way up is a return to the maximum from before a push down (2 to 5), which the panda remembers in `tesla_preap_return_max` until a cancel, a new pull or another gear, and in 2 and 3 the driver's foot, up to the speed the car then has and never past that remembered maximum. After a held push down the panda goes by the speed at the last lever frame, so it may allow a few mph more than the comma then uses, never more than the driver's own maximum and the clicks since. In 7 a full push that is held counts up to 40 units. In 6 and 8 a push up does not move the maximum at all. The 35 mph of 5 is the comma's own: the panda does not know it.

Two opt-ins add frames that never touch cruise (see [engagement.md](engagement.md#automatic-wipers-and-dipped-beams)). Both need Drive and a real stalk frame less than 300 ms old:

- `PREAP_FLAG_AUTO_WIPE` (64): `0x45` with the cruise lever idle, only as an exact copy of the newest real frame with the wiper button pressed and the next counter, at most once per second. It does not open the cruise echo window
- `PREAP_FLAG_AUTO_BEAM` (128): `0x3E9` with `DAS_highLowBeamDecision` 0 (no opinion) or 1 (low), everything else fixed, only while the driver's beam lever is at high. A request for high beams, turn signals, hazards or wipers is blocked

## GTW radar emulation

When `RADAR_EMULATION` is set, the panda forwards chassis-bus traffic with an optional radar-position rewrite. This uses the `rx_all` hook — not `rx` — because it must see every CAN frame, not just the whitelist. Using `rx` here would break radar forwarding silently when messages fell outside `preap_rx_checks[]`.

## Brake architecture

Panda hardcodes `brake_pressed=false`. The framework's generic brake-to-disengage path never fires on pre-AP. This is deliberate:

1. `carstate.py` reads real brake state from `BrakeMessage` CAN
2. Passes to `engagement.process_buttons(real_brake_pressed=...)`
3. On brake rising edge in pedal mode: drops `enableLongControl=False` but keeps `cruiseEnabled=True` (lateral stays active, only pedal drops)
4. `ret.brakePressed = False` suppresses the generic openpilot brake handler from also killing lateral

The driver can always override steering via hands-on level ≥ 3. The panda enforces that; it does not enforce brake-to-disengage.

See `test_tesla_preap.py::test_prev_user_brake` for the panda-layer invariant test.

## Changing safety code

1. Every edit to `tesla_preap.h` needs a test in `test_tesla_preap.py`
2. Run `scons opendbc_repo/opendbc/safety/tests/libsafety/libsafety.so` after editing
3. Pre-push: full `pytest test_tesla_preap.py`, then CI (safety tests run on every branch push)
4. If changing RX rate expectations, replay against a real drive log to confirm — see `scripts/nap/analyze_engagement.py` for a starter replay harness
