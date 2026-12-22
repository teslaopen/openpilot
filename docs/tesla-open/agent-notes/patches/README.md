# Agent C audit patches (2026-12-22)

Code patches from the independent audit in `../claude-audit-2026-12-22.md`.
They are for the coordinator to review, test and push. They are not applied
to any live branch. Apply with `git am` on the named base.

| Folder | Base | What |
|---|---|---|
| schema-fix/preap-1.0 | preap-1.0 c1d3ef9b9 | log.capnp laneOffsetUnavailable ordinal fix (openpilot cannot start without it) |
| schema-fix/preap | preap df8cc5338 | same |
| schema-fix/ap1 | ap1 6b54f626e | same |
| schema-fix/ap1-1.0 | ap1-1.0 851609cf7 | same |
| preap-panda-bound | preap-1.0 c1d3ef9b9 | panda: cancel re-arm limit, up-step lag guard, driver-down sync, 4 tests |

The notes file names the panda patch by its old folder,
`patches-preap-panda-bound/`; it is `preap-panda-bound/` here.
The audit checked each with `git apply --check` on its base. Heads move, so
re-check before applying.
