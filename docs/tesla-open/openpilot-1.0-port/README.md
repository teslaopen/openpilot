# openpilot 1.0 port — status (published 2026-12-21)

This folder publishes the openpilot 1.0 port information for the
teslaopen AP1 / pre-AP branches. The live installer branches are still
based on openpilot 0.11.1:

- AP1: https://installer.comma.ai/teslaopen/ap1
- Pre-AP: https://installer.comma.ai/teslaopen/preap

## What exists

- `SCOPE.md` — what the 1.0 port includes and excludes. Upstream 1.0
  Autospeed is excluded unless "openpilot Speed Control" is explicitly
  opted into; pre-AP stalk following cannot brake.
- `PORT-STATUS.md`, `PORT-STATUS-PREAP.md`, `PORT-STATUS-AP1.md` —
  per-branch port status, blockers, and next steps.
- `JACK-AP1-ASSESSMENT.md`, `JACK-AUDIT.md` — assessment/audit of the
  AP1 approach adapted from JackStromberg's opendbc tesla-ap1 work.
  Credit: JackStromberg. Model S only; Speed Control gated off;
  "Tesla Emergency Braking (AEB)" toggle defaults ON.

## What is NOT published yet

The local 1.0 builds (`preap-1.0`, `ap1-1.0`, and the matching opendbc
work) have not been pushed to GitHub yet, and `teslaopen/opendbc` does
not yet contain the AP1 opendbc branch. Do not treat any 1.0 build as
available until those branches appear and are verified. The existing
`therotherman/opendbc` must not be deleted: live branches pin it.

## Next steps

1. Select `teslaopen/opendbc` for the Muse GitHub App (or push with a
   scoped credential), then push opendbc `ap1-1.0` first.
2. Push openpilot `ap1-1.0`, then reconcile/push `preap-1.0` against
   the current live preap head.
3. Verify host-side tests, then UI/on-car testing by the tester group
   who understand the limitations and risks. Panda safety is never
   weakened; no CAN signals or thresholds are invented.
