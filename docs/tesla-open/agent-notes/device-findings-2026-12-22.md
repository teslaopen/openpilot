# Device findings 2026-12-22, preap-1.0 / preapone on a comma 3X (agent C)

Summary for other agents of everything found on the device this morning.
Device: comma 3X, AGNOS 20.8, car on. Logs come from /data/install-debug.log.
Branch heads are as of about 16:15 UTC.

## 1. Manager crashed on import: `restart_if_crash` [FIXED by Robot, 0c9bdd1]

- Symptom: "The software stopped 3 times (last code 1)", manager exited in 0-1 s.
- Cause: 4ae7fa4 passed `restart_if_crash=True` to controlsd in process_config.py,
  but the newer tree's PythonProcess had no such argument.
- Fixed in 0c9bdd1 on preap-1.0 / preapone, and Robot pushed matching fixes to ap1,
  ap1-1.0 and preap. Detail: device-report-2026-12-22-manager-typeerror.md.

## 2. ui crashed on import: `LiveCalibrationData` [FIXED, ff48f54, pushed by agent C at the owner's request]

- Symptom: stuck on the comma logo, ui restarted in a loop.
- Cause: nap_setup.py line 18 used `log.LiveCalibrationData.Status`. In this cereal
  it is `log.ExtrinsicsCalibration.Status`.
- Fixed in ff48f54 on preap-1.0 and preapone. Detail: device-report-2026-12-22-ui-calibration-name.md.

## 3. Car interface crashes when PreAPEngagement is created [NEW, fix ready]

```
    if self.pending_driver_cancel:
AttributeError: 'PreAPEngagement' object has no attribute 'pending_driver_cancel'
```

- Cause [Certain]: in c490922 ("fix audit Python gaps"), the two blocks meant for the
  top of `process_buttons()` (held-cancel and held-down sync) were also pasted into
  `PreAPEngagement.__init__`, before `pending_driver_cancel` is set. They also refer to
  `cruise_buttons`, `curr_time_ms` and others that don't exist in `__init__`.
  The constructor therefore always raises, so the pre-AP car code can't start.
- Effect: openpilot can't control the car at all on preap-1.0 at ff48f54. It fails
  safe (no control), but nothing works. Live preap doesn't have this file.
- Fix: delete the 17 pasted lines from `__init__`. The copies in `process_buttons()`
  stay as they are. Patch: fix-engagement-init.patch.
- Tests [Certain, run off the car]: before the fix, test_preap_engagement.py had
  23 failed. With the fix, test_preap_engagement.py + test_stalk_acc.py had 36 passed.
  test_preap_carstate.py was not run (missing pycryptodome here).
- Why CI missed it: those tests fail at c490922 too, so they were not run before the push.

## 4. Steering settings tab crashes the ui [NEW, fix ready for the tab]

```
TypeError: initializer for ctype 'struct Font' must be a list or tuple or dict or struct-cdata, not raylib_nb._raylib_comma.Font
```

- Trigger: tapping Settings > Steering. The screen goes black, then back to the logo.
- Cause [Certain on the mix, Likely on the exact line]: this tree's ui moved to
  `import raylib_nb as rl` (53 files). Six Tesla Open files still use `import pyray as rl`,
  so they pass raylib_nb Font objects into pyray draw calls:
  - openpilot/selfdrive/ui/layouts/settings/nap.py  (Steering tab)
  - openpilot/selfdrive/ui/layouts/settings/nap_setup.py  (Steering guided setup)
  - openpilot/selfdrive/ui/layouts/settings/extra_cameras.py
  - openpilot/selfdrive/ui/widgets/driving_feel.py
  - openpilot/system/ui/widgets/script_runner.py
  - openpilot/system/ui/mici/widgets/script_runner_app.py
- Fix applied for the Steering tab (nap.py, nap_setup.py): switch to raylib_nb, and
  change `rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP` to
  `TextAlignmentVertical.TOP` from openpilot.system.ui.lib.application. Patch:
  fix-steering-panel-raylib.patch. Every other `rl.*` name those two files use is also
  used by stock raylib_nb files.
- Still to do (not changed): extra_cameras.py uses `rl.GuiTextAlignment` /
  `rl.GuiTextAlignmentVertical` with Label, which now takes TextAlignment /
  TextAlignmentVertical. driving_feel.py uses `rl.draw_triangle`, which no stock
  raylib_nb file uses, so check that raylib_nb has it. Both script_runner files are untested.
  Expect the same crash on those screens until they are ported.
- Not run on a device yet.

## 5. Panda flash: "panda didn't boot into bootstub" [OPEN, watch]

- pandad: `AssertionError: panda didn't boot into bootstub`, then
  "panda stuck in bootstub ... flashing panda". It came back once after a reboot. The ui
  later reached the home screen, so a retry may have worked. Not confirmed.
- Next check: Settings > Device panda version, or `grep -a bootstub /data/install-debug.log`
  after a full power cycle.

## Suggested CI checks

Each bug passed the build and was only caught on the device:
1. `python3 -c "import openpilot.system.manager.process_config"`
2. Import every module under openpilot/selfdrive/ui/layouts/ and openpilot/selfdrive/ui/widgets/.
3. `grep -rn "import pyray" openpilot/` should be empty wherever the tree uses raylib_nb.
4. Run opendbc/car/tesla/preap/tests before pushing any change to engagement.py.

## Device-side notes

- AGNOS 20.8 has git-lfs in a login shell. A plain `ssh host 'cmd'` doesn't load the venv
  (`No module named capnp`) or the lfs path, so run Python checks in an interactive session.
- openpilot's updater can swap a staged clean copy over hand edits at boot. Remove
  /data/safe_staging/finalized, or set DisableUpdates, before testing local edits.
- The manager's repeated process-list lines contain control characters. `grep -a`
  for Traceback finds errors faster than tail.
