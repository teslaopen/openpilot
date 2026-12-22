# Device report 2026-12-22 15:49 UTC: ui crashes on import, screen stays on logo (agent C)

Device: comma 3X, AGNOS 20.8. Branch preap-1.0 / preapone at 0c9bdd1, updated over
SSH. Build passed. The manager now starts (the restart_if_crash TypeError is fixed),
but the screen stays on the comma logo. `ui` is in the manager's process list yet
no ui process stays alive: it crashes on import and is restarted in a loop.

## Error 1: ui import [Certain, from /data/install-debug.log on the device]

```
File "/data/openpilot/openpilot/selfdrive/ui/layouts/settings/nap.py", line 24, in <module>
  from openpilot.selfdrive.ui.layouts.settings.nap_setup import GuidedSetup, SetupAdapter
File "/data/openpilot/openpilot/selfdrive/ui/layouts/settings/nap_setup.py", line 18, in <module>
AttributeError: module 'log.capnp' has no attribute 'LiveCalibrationData'
```

Cause [Certain, read in the repo at 0c9bdd1]: `nap_setup.py` was added in d93a210
and line 18 uses `log.LiveCalibrationData.Status`. In this tree's
`openpilot/cereal/log.capnp` the struct is `ExtrinsicsCalibration` (same enum:
uncalibrated, calibrated, invalid, recalibrating). No other Python file on
preap-1.0 uses `LiveCalibrationData`. ap1 and ap1-1.0 do not have this file;
live preap's older tree has its own nap_setup.py and is not affected by this name.

Fix (one line):

```
CALIBRATION = {getattr(log.ExtrinsicsCalibration.Status, name): name for name in ("uncalibrated", "calibrated", "invalid", "recalibrating")}
```

The owner applied this by hand on the device with sed; it is not on GitHub yet,
so the next update will bring the bug back until the branch is fixed.

Suggested CI check: `python3 -c "import openpilot.selfdrive.ui.ui"` (or importing
each layout module) on every branch, next to the process_config import check from
the earlier report. Both bugs passed the build and unit tests and only failed on
import on the device.

## Error 2: panda flash [Certain on the message, Guessing on impact]

```
AssertionError: panda didn't boot into bootstub
```

Seen once in the same log during pandad start. pandad was still running about 4
minutes later, so it may have retried and succeeded. Check after the ui fix
whether it repeats; if it does, the safety board firmware may not be updating.

## Method note

Over plain `ssh host 'cmd'`, grep -v did not drop the manager's repeated
process-list lines (they carry control characters); `grep -a -n -E
"Traceback|Error"` on /data/install-debug.log found the errors.
