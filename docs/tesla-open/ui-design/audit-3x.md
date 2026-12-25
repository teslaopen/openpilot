# comma 3X UI audit — preapone a37b306

Scope: read-only code audit of `openpilot/selfdrive/ui` (`layouts/`, `onroad/`, `soundd.py`, `ui_state.py`) plus the shared widget/text layer it depends on (`openpilot/system/ui`). No clone edits. All sizes are code px at native resolution unless marked effective. Contrast ratios are WCAG relative-luminance ratios computed from the hex/RGB values in code; translucent fills are composited over a worst-case bright (white) road where stated.

## 0. Verified display geometry

- `tizi = comma 3X` (`openpilot/common/hardware/comma/hardware.py:82`); `big_ui()` is true for `tici`/`tizi` (`openpilot/system/ui/lib/application.py:834-836`), and big UI is **2160×1080** (`application.py:826-832`). The mici/comma-four path is 536×240 and is out of scope.
- Onroad content is inset by a 30 px border (`openpilot/selfdrive/ui/__init__.py:1`, applied `onroad/augmented_road_view.py:70-75`), so the road view is **2100×1020** (91.8% of screen) inside a 30 px state-colored border (`augmented_road_view.py:118-124`).
- Sidebar open shrinks content to 2160−300 = **1860 px wide** (`layouts/sidebar.py:12`, `layouts/main.py:71-75,132-133`); every onroad element re-centers/reflows, including current speed and alert width.
- **Font-scale trap:** nominal font sizes are multiplied by `FONT_SCALE` at draw and measure time (`application.py:67`, `application.py:718-723`, `system/ui/lib/text_measure.py:15`). `FONT_SCALE = 1.242 if BIG_UI else 1.16`, but `BIG_UI` there is only the `BIG=1` env var (`application.py:32`), which nothing in the manager sets for the ui process (`system/manager/process_config.py:118`); only test replay sets it (`selfdrive/ui/tests/diff/replay.py:122`). So on a real 3X, effective glyph size = **nominal × 1.16**, ~6.6% smaller than the ×1.242 the big-UI layout was presumably tuned/screenshot-tested at, and `FontWeight.NORMAL` resolves to Inter-Medium instead of Inter-Regular (`application.py:82`). Every "px" below is nominal; multiply by 1.16 for on-device glyph height.

## 1. Onroad layout map (2160×1080, sidebar closed)

Render order is camera → model path/lanes → HUD → dev HUD → nav → **alert** → driver icon → lane control → speed-limit button (`augmented_road_view.py:87-97`). Anything after the alert draws **on top of** alerts.

| Element | Geometry (x, y, w×h) | Evidence |
|---|---|---|
| State border | full screen, 30 px | `__init__.py:1`; `augmented_road_view.py:118-124` |
| Header gradient | 2100×300 from top of content, black α114→0 | `onroad/hud_renderer.py:19,97-104,44-45` |
| Current speed | centered, baseline center y=180, 176 px bold; unit 66 px at y=290 | `hud_renderer.py:27-28,161-171` |
| MAX (set speed) box | x≈90 (imperial) / 76 (metric), y=75, 172×204 imperial / 200×204 metric | `hud_renderer.py:20-22,113-119` |
| LIMIT button (pre-AP only) | x=90, y=303, 172×204, hit rect 220×252 | `onroad/speed_limit.py:14-19,46-52` |
| Lane-position control (pre-AP only) | top-right, 440×120, hit 500×180; arrows 120×120 zones, bar zone 200×120 | `onroad/lane_position.py:17-27,64-79` |
| Nav panel | right, under lane control, 440×350 (90 waiting / 130 no-GPS) | `onroad/navigation.py:15-19,40-43` |
| Driver-monitoring icon | bottom corner, 192 px circle, hit 252×252 (352 wide with "Monitor off" pill) | `onroad/driver_state.py:36,158-166,275-281` |
| Dev HUD (opt-in) | bottom, x offset 280, 36 px lines | `onroad/dev_hud.py:11-16,39-51` |
| Small alert | x=70, y=819, **2020×191** (16.5% of screen) | `onroad/alert_renderer.py:17,26-29,170-176` |
| Mid alert | x=70, y=670, **2020×340** (29.4%) | `alert_renderer.py:28,170-176` |
| Regen brake banner | x=70, y=650, **2020×360** (31.2%), red α0x99 (60%) | `alert_renderer.py:43-47,153-160` |
| Full alert | **2100×1020** (91.8% of screen; all but border) | `alert_renderer.py:170-172` |

Alert bottom edge sits at y=1010 in all non-full sizes (40 px above content bottom). Mid/banner therefore cover the bottom third of the road view — the near field, the bottom of the path polygon, and the lead chevron when close — but leave speed/MAX/lane/limit visible. Small covers the bottom 191 px. Full covers everything except the 30 px border and whatever draws after it (driver icon, lane, limit — though lane/limit hide on full, `lane_position.py:54-57`, `speed_limit.py:40-44`; driver icon does not, `driver_state.py:101-103`).

## 2. Font sizes (nominal px; ×1.16 effective on device)

Onroad: current speed **176** bold, unit 66, set speed 90, "MAX" 40, "car set N" **32** (40×0.8) (`hud_renderer.py:26-30,155-159`); LIMIT header 36, number 80, no-limit reason 38, ON/OFF pill 34 (`speed_limit.py:76-90`); lane label 32 (`lane_position.py:28,121-123`); nav distance 80, road 48, remaining 44, waiting 44, no-GPS 32, attribution **26** (`navigation.py:32,49-60`); driver toast 40, "Monitor off" 48 shrinking to 32 floor (`driver_state.py:140-148,208-218`); dev HUD 36 (`dev_hud.py:11`).

Alerts: small text1 74 bold; mid text1 88 bold + text2 66; banner text1 130 + text2 66; full text1 177 (132 if >15 chars or newline), text2 88 (`alert_renderer.py:22-24,47,187-209`).

Home/settings shell: sidebar metrics/network 35 (`layouts/sidebar.py:16,197,220-226`); home UPDATE/ALERTS buttons 40, version 48 (`layouts/home.py:15,144-170`); settings nav 65 (`layouts/settings/settings.py:130-134`); list item title 50, description 40, value 50 shrinking to 28 floor, list action button **35** (`system/ui/widgets/list_view.py:18-32,144-148`); default button 60, default text 60 (`system/ui/widgets/button.py:26`, `application.py:63`).

Smallest driving-relevant text is the 32 px "car set" line and 32–38 px LIMIT/lane/nav-secondary text — at ×1.16 that is ~37–44 px glyph height on a 1080-tall screen (3.4–4.1% of screen height), versus 204 px (18.9%) for current speed. Hierarchy is extreme: speed is 5.5× the car-set/lane-label size.

## 3. Touch targets

| Target | Hit size | Evidence |
|---|---|---|
| Whole road view (toggle sidebar) | ~2100×1020 minus 3 owned widgets | `augmented_road_view.py:108-112`; `layouts/main.py:120-121` |
| Lane arrows / bar-centre | 120×120 each / 200×120 (hit padded +30) | `lane_position.py:19,27,67-79` |
| LIMIT toggle | 172×204 visual, 220×252 hit | `speed_limit.py:17-19,49-55` |
| Driver icon toggle | 252×252 hit (192 visual) | `driver_state.py:36,158-166` |
| Sidebar settings / home-flag | 200×117 / 180×180 | `layouts/sidebar.py:18-19,143-152` |
| Sidebar mic indicator | **75×40** | `layouts/sidebar.py:172` |
| Home UPDATE / ALERTS | 200×70 / 220×70 | `layouts/home.py:53-54,116-121` |
| Settings close / nav rows | 200×200 / 350×110, 7 rows ending y=1070 | `layouts/settings/settings.py:19-22,92-94,121-139` |
| Settings toggle switch | 160×80 hit, 150×60 track, 80 knob | `system/ui/widgets/toggle.py:12-13,66-73` |
| List action button | 250×100 | `system/ui/widgets/list_view.py:28-32` |
| Driving-feel steppers (settings) | 130×110 arrows | `selfdrive/ui/widgets/driving_feel.py:9-12,53-56` |

Onroad targets are generously padded (+24/+30 px) specifically so near misses don't open the sidebar (`speed_limit.py:19`, `lane_position.py:27`) — good. The weak spots are offroad: 70 px-tall home notification buttons and the 75×40 mic pill are the smallest targets in the shell, and settings nav rows (350×110) have **no background/affordance at all** — only right-aligned text, grey #808080 unselected vs white selected (`settings.py:30-31,126-134`).

## 4. Colors / contrast (computed)

| Pair | Ratio | Evidence |
|---|---|---|
| White on alert normal #151515 (α241) | 18.3:1 | `alert_renderer.py:36` |
| White on alert userPrompt #DA6F25 (α241) | **3.34:1** | `alert_renderer.py:37` |
| White on alert critical #C92231 (α241) | 5.59:1 | `alert_renderer.py:38` |
| White on brake banner #C92231 α153 over bright road | ~2.5–3.5:1 (shadow α153 helps) | `alert_renderer.py:44-45,165-167` |
| Engaged green #80D8A6 / disengaged #919B95 on black | 12.3 / 7.3:1 | `hud_renderer.py:36-38` |
| MAX unset: #727272 on black α166 over white road (≈#595959) | **1.46:1** (4.37:1 over black) | `hud_renderer.py:40-41,121-122` |
| "car set" #A6A6A6 on same translucent box over white | ~2.4:1 | `hud_renderer.py:39,159` |
| LIMIT blue #78BEFF / amber #FFB43C / engaged on black | 10.6 / 11.9 / 12.3:1; black pill text on each ≥10.6:1 | `speed_limit.py:22-23,69,83-90` |
| Border: engaged #167F40 vs disengaged #122839 vs override #89928D | luminance ratios 3.0 / 1.6 between states | `augmented_road_view.py:26-30` |
| Settings desc #808080 on panel #292929 | **3.68:1** at 40 px | `list_view.py:22-24`; `settings.py:27` |
| Settings nav #808080 on black; value #AAAAAA on #292929 | 5.32 / 6.26:1 | `settings.py:30`; `list_view.py:21` |
| Sidebar danger #C92231 / warning #DACA25 on black | 3.76 / 12.5:1 at 35 px | `layouts/sidebar.py:32-33` |
| Home white on UPDATE #364DEF / ALERT #E22C2C | 6.06 / 4.54:1 | `layouts/home.py:141,155` |
| Toggle on #33AB4C vs panel #292929; off #393939 vs panel | 4.90 / ~1.3:1 (knob position carries state) | `toggle.py:6-8` |
| Lead glow #DACA25 (opaque) + chevron #C92231 α by closeness | glow is the always-visible part | `model_renderer.py:275-276` |
| Lane lines white α≤0.7; road edges pure red α by std | alpha = prob clamped 0.7 / 1−std | `model_renderer.py:246-256` |
| Path gradient green α102→0; accel hue 0–120 | `model_renderer.py:14-19,193-200` |

State is carried almost entirely by hue: border color, "MAX" label color, path/lead color, LIMIT accent. There is no text or icon for engaged/disengaged/override in the stock HUD, and **override and disengaged share the identical HUD color** #919B95 (`hud_renderer.py:36-37`); only the border differs (grey #89928D vs dark blue #122839, `augmented_road_view.py:27-28`). Steering-only vs speed-only vs both is only spelled out in the opt-in dev HUD (`lib/dev_hud.py:51-60`, off by default `ui_state.py:100`).

## 5. Speed / MAX / LIMIT / lead display

- Current speed: `vEgoCluster` once ever non-zero, else `vEgo`; rounded, clamped ≥0 (`hud_renderer.py:88-92`). No staleness check (see §7).
- MAX box: hidden entirely if `vCruiseCluster == -1` (cruise unavailable); dash "–" in #727272 if unset; white number + state-colored "MAX" if set (`hud_renderer.py:79-84,106-130`). Imperial conversion ×0.621371 applied to a km/h cluster value (`hud_renderer.py:13,83-84`).
- "car set N" (pre-AP, only when car cruise ≠ driver MAX) at 32 px grey, and its presence lifts MAX/number up 16/24 px (`hud_renderer.py:132,155-159`; `lib/car_set_speed.py:10-21`) — layout shifts when it appears/disappears.
- LIMIT box exists **only** for `TESLA_MODEL_S_PREAP` with openpilot longitudinal (`speed_limit.py:40-44`); other cars get no limit display at all. States: green = following map limit, blue "HELD" = stale/held limit, amber = on but unknown, grey = off (`speed_limit.py:28-32,69`). Unknown shows two 38 px reason lines ("no/map", "no/GPS", "not/known") instead of a number (`lib/speed_limit.py:8,12-17`; `speed_limit.py:79-81`). Stale >5 s collapses to "no map" (`lib/speed_limit.py:7,14-15`) — the one good stale pattern in the HUD. Offset shown only inside the ON pill ("ON +5", 34 px, `speed_limit.py:88-90`); no unit anywhere in either box.
- Lead car: chevron only, no distance/speed text in stock UI. Size `sz = clip(750/(dRel/3+30),15,30)×2.35` = 35–70 px, chevron 88–176 px wide (`model_renderer.py:228-236`); red fill α = 0 beyond 40 m, rising as it closes/approaches (`model_renderer.py:217-225`), leaving only the opaque yellow glow triangle at distance. Lead One and Lead Two drawn identically (`model_renderer.py:130-142,269-276`). Indicators only render with longitudinal control (`model_renderer.py:90,103-112`); path is truncated at the lead (`model_renderer.py:160-163`).

## 6. Engagement, day/night

- Engagement mapping: `preEnabled`/`overriding` → OVERRIDE (grey border), except gas-override with lateral still active → ENGAGED green (`ui_state.py:224-237`). Status only updates when `selfdriveState` updates; on onroad transition it resets to DISENGAGED (`ui_state.py:245-247`).
- Day/night is **brightness only — no palette change** anywhere onroad. Auto brightness derives from wide-camera exposure (`ui_state.py:209-213`), CIE-mapped to 30–100 (`ui_state.py:396-409`) with a 10 s filter (`ui_state.py:338`). Floor is 30% backlight; the software-dim path (`gui_app.set_dim`, `application.py:251-253,631-632`) never engages on 3X because `BRIGHTNESS_MIN = BACKLIGHT_MIN = 30` for non-mici (`ui_state.py:20-23,408`). Offroad is a fixed 50 (`ui_state.py:20,394`) with no ambient adaptation. If the wide camera message goes invalid, `light_sensor = -1` and brightness falls back to the offroad 50 even while driving at night (`ui_state.py:212-213,394-397`).
- Camera frame gets a fixed display gamma 1/1.28 (`onroad/cameraview.py:23-28`); no night desaturation/dimming of overlays, so white 176 px speed and α166 boxes are at full strength at the 30% floor.

## 7. Missing / stale data

- **No carState yet:** speed shows **0**, MAX dash — indistinguishable from stopped with cruise unset (`hud_renderer.py:71-75`).
- **Stale carState:** no `alive`/`recv_time` check in `hud_renderer.py` at all; last speed/MAX freeze on screen indefinitely. Same pattern: model path/lane lines/lead keep drawing from cached projected points if `modelV2` stops (update gated on `sm.updated`, draw unconditional, `model_renderer.py:93-112`); driver face/opacity freeze (`driver_state.py:220-234`); sidebar metrics freeze if `deviceState` stops (`layouts/sidebar.py:102-105`).
- **No model/calibration yet:** path/lanes silently absent, plain video (`model_renderer.py:75-76`); no "calibrating" affordance in the road view itself.
- **No camera frame:** solid #122839 placeholder, no text/icon (`augmented_road_view.py:40`; `cameraview.py:117-132,159-161`).
- **No lead:** nothing drawn — same as lead beyond range or longitudinal off (`model_renderer.py:90,111-112`).
- **selfdriveState stale:** the one handled case — startup pending after 10 s, full-screen "TAKE CONTROL IMMEDIATELY" 5–15 s after loss if it was enabled, then mid "System Unresponsive / Reboot Device" (`alert_renderer.py:31-32,87-106`). Sound mirrors it after 5 s (`soundd.py:23,70-77,173-178`).

## 8. Text clipping risks

- Alert small/mid/banner text is drawn centered with **no wrap, shrink, or elide** (`alert_renderer.py:211-215`); overflow spills symmetrically past the banner and is only scissored at the content edge (`augmented_road_view.py:79-84`). Text area is 2020−120 = 1900 px (`alert_renderer.py:145-150`). At 66 px nominal (77 effective) a ~42-char text2 such as "Brake to stop. Cruise comes back by itself" (`selfdrived/events.py:1165`) is near the limit in English; translations (12 locales in `ui/translations/`) have no safety margin. Full alerts are safe: they use wrapping `Label` (`alert_renderer.py:128-131,196-209`).
- **Small alerts silently drop text2** — only text1 is drawn (`alert_renderer.py:188-189`), yet at least one small alert carries its instruction in text2: "Steering Stays On" / "Speed control off - stalk away or steer firmly to turn steering off" (`selfdrived/events.py:1175-1181`). The driver sees the headline, never the how-to-turn-it-off line.
- MAX/LIMIT boxes: centered text, no shrink. "car set 100" at 32 px in a 172/200 px box, 3-digit metric LIMIT at 80 px in the always-imperial-width 172 px box (`speed_limit.py:17` vs `hud_renderer.py:20-21` — in metric the LIMIT box is 28 px narrower than MAX and misaligned by 14 px on each side), and "ON +10" at 34 px in a 136 px pill (`speed_limit.py:83-90`) are all within a few px of overflow, worse in translation ("car set", "HELD", "LIMIT" are `tr()` strings).
- Nav road label wraps/elides in 440−56 = 384 px at 48 px, 116 px tall (`navigation.py:32,57-58`) — long road names truncate while driving.
- Settings list values shrink to 28 px then elide (`list_view.py:144-148`); `gui_label` elides with "..." by default (`system/ui/widgets/label.py:29-56`).

## 9. Sounds

- Mapping: engage/disengage/refuse distinct files, 1 play; prompt and promptRepeat share `warning.wav` (repeat loops); promptDistracted `dm_warning.wav` loops; preAlert 1 play; warningSoft and warningImmediateSystem share `critical.wav`, DM critical separate; criticals escalate to `critical_max.wav`/`dm_critical_max.wav` (`soundd.py:40-64`).
- Volume is ambient-adaptive (mic SPL, frozen during an alert to avoid feedback) between gain 0.1 (tizi `VOLUME_BASE=10`) and 1.0 (`soundd.py:19-32,180-182,205-209`) — so an engage chime in a quiet cabin plays at 10% gain.
- Critical ramp: 4 s to max volume, 8 s to the max sound (`soundd.py:21-22,213-220`), **except** regen brake alerts, which skip the ramp at full volume with the max sound from the first beep (`soundd.py:66-68,162-172`). Looping alerts finish the current loop before stopping (`soundd.py:144-153`).
- No sound at all for: LIMIT held/unknown transitions, lane-offset changes, sidebar open, driver-monitoring toggle (toast only, suppressed during alerts, `driver_state.py:203-207`).

## 10. Worst-first problem candidates

| # | Problem | Screen | Evidence (file:line) | Measured value |
|---|---|---|---|---|
| 1 | Full alert blanks the road view; also the selfdriveState-timeout path escalates to it while moving | Onroad | `alert_renderer.py:170-172,101-106`; `augmented_road_view.py:94` | 2100×1020 = 91.8% of screen |
| 2 | Small alert drops text2 — "Steering Stays On" instruction never shown | Onroad | `alert_renderer.py:188-189`; `selfdrived/events.py:1175-1181` | 67-char instruction, 0 px shown |
| 3 | Frozen speed/MAX/path/lead/face on stale data, no stale indication | Onroad | `hud_renderer.py:68-92`; `model_renderer.py:93-112`; `driver_state.py:220-234` | No timeout at all (vs 5 s for LIMIT, `lib/speed_limit.py:7`) |
| 4 | Engagement is color-only; override ≡ disengaged in HUD; steering/speed split invisible without dev HUD | Onroad | `hud_renderer.py:36-38,121-130`; `augmented_road_view.py:26-30`; `lib/dev_hud.py:51-60` | Identical #919B95 for 2 of 3 states |
| 5 | Mid/banner alerts cover bottom third incl. near-field path/close lead; driver icon + "Monitor off" pill draw over the alert's left end | Onroad | `alert_renderer.py:28,46,170-176`; `augmented_road_view.py:94-95`; `driver_state.py:101-103,128-148` | 2020×340 / 2020×360; pill 340×64 over alert |
| 6 | Alert text never wraps/shrinks (small/mid/banner); long text2 + translations overflow | Onroad | `alert_renderer.py:187-215` | 1900 px text width, 66–130 px fonts, no fit logic |
| 7 | userPrompt white-on-orange contrast; banner white-on-60%-red over bright road | Onroad | `alert_renderer.py:37,44-45` | 3.34:1; banner ~2.5–3.5:1 |
| 8 | On-device fonts render at ×1.16, not the big-UI ×1.242; test screenshots (BIG=1) don't match the car | All | `application.py:32,67,82,834-836`; `tests/diff/replay.py:122`; `process_config.py:118` | −6.6% glyph size; NORMAL weight differs |
| 9 | Any road tap toggles sidebar and reflows the whole driving view 2160→1860 wide | Onroad | `augmented_road_view.py:108-112`; `layouts/main.py:71-75,120-121` | −300 px content width on accidental tap |
| 10 | Unset MAX dash / "car set" grey on translucent black vanishes over bright road/sky | Onroad | `hud_renderer.py:39-41,121-122,159` | 1.46:1 / ~2.4:1 worst case |
| 11 | Two near-identical stacked boxes (MAX vs LIMIT) with different semantics, no units, metric width mismatch, 32–38 px secondary text | Onroad (pre-AP) | `hud_renderer.py:20-22,155-159`; `speed_limit.py:17,76-90` | 172 vs 200 px wide in metric; 14 px misalignment |
| 12 | Lead indication is a small chevron, α0 fill beyond 40 m, no distance/speed, lead 1 ≡ lead 2, absent without longitudinal | Onroad | `model_renderer.py:90,217-236,269-276` | 88–176 px wide; fill α=0 at >40 m |
| 13 | Night floor 30% backlight, no palette/dim change; stale light sensor → fixed 50% while driving | Onroad/home | `ui_state.py:20-23,212-213,394-409` | Min 30, fallback 50, software dim never engages |
| 14 | Missing-data states look like valid states: speed 0 pre-carState, no-lead ≡ no display, camera loss = blank blue, no-model = plain video | Onroad | `hud_renderer.py:71-75`; `model_renderer.py:75-76,90`; `cameraview.py:159-161` | 0 mph shown with no data |
| 15 | Small/affordance-free shell targets: home pills 70 px tall, mic 75×40, settings nav text-only rows, desc text 3.68:1 | Home/settings | `layouts/home.py:53-54`; `layouts/sidebar.py:172`; `settings/settings.py:30,121-134`; `list_view.py:22-24` | 200×70, 75×40, 350×110 no bg |
| 16 | Sound collisions + quiet engage: prompt≡promptRepeat file, warningSoft≡warningImmediateSystem file, engage at 10% gain in quiet cabin, 4 s/8 s critical ramp | Onroad | `soundd.py:21-22,30-32,42-56,180-182,213-220` | Gain 0.1–1.0; ramp 4 s, max sound 8 s |

## 11. What is already good (don't regress)

- Regen brake banner is deliberately see-through and never full-screen (`alert_renderer.py:41-47`), with text shadow for bright backgrounds (`alert_renderer.py:165-167`) and instant-max sound (`soundd.py:66-68`).
- LIMIT stale handling (5 s → "no map", held state in blue with HELD label) is the model stale pattern (`lib/speed_limit.py:7,14-22`; `speed_limit.py:68-76`).
- Onroad touch padding so near misses don't open the sidebar (`speed_limit.py:19`, `lane_position.py:27`); lane/limit/dev/nav hide under full alerts (`lane_position.py:54-57`, `speed_limit.py:40-44`, `dev_hud.py:34-37`, `navigation.py:35-38`).
- selfdriveState watchdog with escalating visual + audible alerts (`alert_renderer.py:87-106`, `soundd.py:70-77`).
- Full-alert text wraps via Label (`alert_renderer.py:196-209`); "Monitor off" pill auto-shrinks 48→32 px to fit (`driver_state.py:140-144`).
