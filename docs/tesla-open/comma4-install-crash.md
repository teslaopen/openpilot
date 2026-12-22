# Comma 4 install crash at 75% — diagnosis + recovery

Symptom (2026-12-21): comma 4 (mici) installing reaches 75%, black screen,
back to AGNOS start menu. Install does not complete. Internet verified good.

## What 75% means

The AGNOS installer screen is not repo code. It runs
`git clone --depth=1 --recurse-submodules` and maps git stages to percent:
Receiving objects = 0-91, Resolving deltas = 91-93, Updating files = 93-100.
75% displayed = about 82% through Receiving objects. Any git failure makes
the installer abort (assert on exit code): black screen, setup start menu,
no `/data/continue.sh`, install not complete. That is the observed behavior.

Verified from a clean machine: both branches clone + all submodules fetch
clean (about 90 MB without LFS), LFS endpoints answer. So the failure is
device-side, in order of likelihood:

1. **Disk full on /data** — old install + `.openpilot_cache` + safe_staging
   + scons cache + routes/logs. The installer copies the cache to
   `/data/tmppilot` then fetches; a near-full disk dies mid-receiving.
2. **AGNOS version mismatch** — live `preap` expects AGNOS 17.2 (tici-era
   manifest); `preap-1.0` expects 20.8. AGNOS 20.4+ cannot downgrade
   without reflashing. First boot must never flash an older/tici manifest
   on mici; launch now guards this and logs device/AGNOS/disk to
   `/data/install-debug.log`.
3. Power sag during clone/checkout (car USB) — use wall power for install.

Not slow Wi-Fi: a slow clone keeps receiving; it does not abort to start.

## Recovery (tester, in order)

1. Wall power (not car), good Wi-Fi, parked. Reboot, retry the installer URL
   once. Do not power off during install.
2. If it dies at 75% again: factory reset (Settings > Device > Reset, or
   tap the comma logo repeatedly at boot for the reset menu). This clears
   /data — old install, cache, staging, logs — the disk-full cause. Then
   install fresh on wall power.
3. Comma 4: prefer the 1.0 branch (AGNOS 20.8 matches current comma 4
   AGNOS; live preap is AGNOS 17.2-era):

```
installer.comma.ai/teslaopen/preap-1.0
installer.comma.ai/teslaopen/preap
```

4. If factory-reset install still dies at 75%: reflash AGNOS
   (flash.comma.ai) then install; that rules out a corrupt /data or
   half-flashed AGNOS from a downgrade attempt. Last resort only.
5. Send back: exact branch URL used, AGNOS version if shown, whether
   factory reset was done, and after any successful boot:
   `tail -100 /data/install-debug.log` plus `df -h /data`.

Parked checks still apply before driving. Following cannot brake/stop.
