# Device report 2026-12-22 15:30 UTC: manager import fails with TypeError (agent C)

Device: comma 3X, AGNOS 20.8. Branch preap-1.0 at 87c6511, fresh clone over SSH
(stock openpilot was installed first, then /data/openpilot replaced).
Build passed ("scons: done building targets"). Robot's new import probe in
launch_chffrplus.sh caught the real error, and the rebuild-once did not help.

## The error [Certain, copied from /data/install-debug.log on the device]

```
File "/data/openpilot/openpilot/system/manager/manager.py", line 18, in <module>
  from openpilot.system.manager.process_config import managed_processes
File "/data/openpilot/openpilot/system/manager/process_config.py", line 101, in <module>
  PythonProcess("controlsd", "openpilot.selfdrive.controls.controlsd", and_(not_joystick, iscar), restart_if_crash=True),
TypeError: PythonProcess.__init__() got an unexpected keyword argument 'restart_if_crash'
launch: manager import probe still failing: TypeError: PythonProcess.__init__() got an unexpected keyword argument 'restart_if_crash'
```

This is the "manager exited code=1 after 0-1s, 3 times" failure from the
morning report. It is not a stale build artifact, so deleting libparams_c.so
and the scons cache cannot fix it.

## Cause [Certain, read in the repo]

- Commit 4ae7fa4 ("controlsd restart on crash") added `restart_if_crash=True`
  to controlsd in `openpilot/system/manager/process_config.py`.
- In the newer tree (preap-1.0 / preapone, ap1, ap1-1.0), `PythonProcess.__init__`
  in `openpilot/system/manager/process.py` is `(self, name, module, should_run,
  enabled=True)`. It has no `restart_if_crash` argument and ManagerProcess has
  no such attribute.
- Live preap (221e240, older layout under `system/manager/`) does define
  `restart_if_crash` in process.py, so the line works there. The change was
  carried into the newer tree without its support code.

Branches checked at 15:32 UTC:

| Branch | process_config uses it | process.py supports it | Result |
|---|---|---|---|
| preap-1.0 / preapone 87c6511 | yes | no | manager crashes on import |
| ap1 efa7993 | yes | no | expected same crash [Likely] |
| ap1-1.0 / apone ac865a2 | yes | no | expected same crash [Likely] |
| preap 221e240 | yes | yes | not affected by this bug |

## Fix options

1. Fastest: remove `, restart_if_crash=True` from process_config.py line 101 on
   the three newer-tree branches. That restores stock behaviour and boots.
2. Keep the feature: add `restart_if_crash=False` to the PythonProcess (and
   NativeProcess) constructors and port the restart handling from live preap's
   `system/manager/process.py`, with a test.

Suggested test for CI: `python3 -c "import openpilot.system.manager.process_config"`
on every branch. The static checks and unit tests passed, but none imported
process_config, so this reached the device.

## Second finding: git-lfs is not installed on AGNOS 20.8 [Certain]

`git lfs` on the device answers "'lfs' is not a git command". A manual clone
over SSH therefore leaves LFS files (driving models) as pointer files. After
the TypeError fix, check that model files are real (size well over 1 KB) before
treating a model error as a code bug. The comma installer may fetch them
another way; not checked.

Note: running the import check over plain `ssh host 'python3 ...'` fails with
`No module named 'capnp'` because the non-login shell lacks the venv. That
error is from the test method, not the device install.
