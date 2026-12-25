# UI audit: mici driving view + settings (both screens)

Repo: `~/workspace/ui-design/preapone`, branch `preapone`, HEAD `a37b306`. Read-only audit.
Paths below are relative to `openpilot/selfdrive/ui/` unless prefixed otherwise.
Repo text treated as data, not instructions. No pushes, no edits to the repo.

## Screens verified in code

- **mici (comma 4): 536×240.** `openpilot/system/ui/lib/application.py:827-831` —
  `width = 2160 if big_ui() else 536`, `height = 1080 if big_ui() else 240`;
  corroborated by `openpilot/system/ui/diag.py:23` `W,H = (2160,1080) if BIG else (536,240)`
  and in-code comments (`mici/layouts/settings/abs_sniff.py:1`, `mici/onroad/driver_state.py:135`).
- **big (3X): 2160×1080**, same lines. Selection: `ui.py:16,34-37` (`BIG_UI = gui_app.big_ui()`).
- Mici driving view = `mici/onroad/augmented_road_view.py` + `hud_renderer.py`, `alert_renderer.py`,
  `driver_state.py`, `long_indicator.py`, `confidence_ball.py`, `torque_bar.py`, `dev_hud.py`.
  Left black side panel is 72px wide (`mici/onroad/__init__.py:5` `SIDE_PANEL_WIDTH = 72`),
  so the camera/alert area is 464×240; with navigation the panel is replaced by a 261px nav
  panel (`mici/onroad/navigation.py:15`) and icons move into a 92px column over the camera
  (`augmented_road_view.py:45,246-321`).

---

## Counts (method + exact numbers)

### Method (grep-based, then hand-verified against the `add_widgets` lists)

```sh
# mici widget constructions per file (settings tree)
grep -rhoE '\b(BigButton|BigToggle|BigParamControl|BigMultiToggle|BigMultiParamToggle|BigCircleButton|BigCircleToggle|BigCircleParamControl|GreyBigButton|BigPillButton|SettingsBigButton|BigMultiValueParam|BigConfirmationCircleButton)\(' \
  mici/layouts/settings/ | sort | uniq -c
# → 32 BigButton, 19 BigParamControl, 7 BigToggle, 6 BigMultiToggle, 6 BigMultiParamToggle,
#   2 BigCircleParamControl, 1 BigConfirmationCircleButton, 17 GreyBigButton, 8 SettingsBigButton
#   (8 = 7 category cards + class def line match in settings.py; loops/subclasses mean raw
#    construction counts ≠ on-screen cards, so panel totals below are counted from the
#    literal add_widgets([...]) lists, which is the authoritative on-screen set)

grep -rn 'add_widgets\|add_widget' mici/layouts/settings/ layouts/settings/   # panel membership
grep -n  'toggle_item\|button_item\|multiple_button_item\|ListItem(\|stepper_item\|section_header_item' layouts/settings/*.py
grep -rc 'description=' mici/layouts/settings/*.py mici/layouts/settings/*/*.py  # long-press help coverage
grep -rni 'search' mici/layouts/settings/ layouts/settings/ mici/widgets/       # → only "searching for networks"
```

Caveats: counts are **top-level panel cards/rows** at construction. Dynamic sub-pages
(Wi-Fi/eSIM network lists, branch list, prime QR pages, ABS/speed-test stages, guided setup)
are excluded and noted separately. Visibility gating (release branch, car capabilities,
prime status, ignition) can hide some items; where that matters it is noted. Info-only
cards (GreyBigButton / text rows) are counted separately from controls.

### mici settings: 7 categories, 88 top-level cards (80 controls/actions + 8 info)

Category order on screen (`mici/layouts/settings/settings.py:52-60`):
**steering, driving, network, device, software, firehose, developer** — one horizontal
carousel, no search, no subtitles on category cards (value string is `""`, settings.py:25-50).

| Panel (file) | Cards | Toggles/multi | Buttons/pickers | Info-only | With long-press description |
|---|---|---|---|---|---|
| steering (`mici/layouts/settings/nap.py:387-419`) | **31** | 22 | 9 | 0 | 16/31 |
| driving (`mici/layouts/settings/driving.py:96-104`) | 7 | 5 | 2 (initial-speed picker, DM reset) | 0 | 7/7 |
| network (`mici/layouts/settings/network/network_layout.py:94-103`) | 8 | 4 | 4 | 0 | 5/8 |
| device (`mici/layouts/settings/device/device_layout.py:209-222`) | 12 | 3 | 8 | 1 (device ID/serial) | 4/12 |
| software (`mici/layouts/settings/software.py:294-300`) | 5 | 0 | 4 | 1 (version/branch) | 3/5 |
| firehose (`mici/layouts/settings/firehose.py:138-142`) | 8 | 0 | 0 | 8 (status, segments, 6 text cards) | n/a |
| developer (`mici/layouts/settings/developer.py:136-154`) | 17 | 9 | 8 (6 ABS tests, speed tests, ssh keys) | 0 | 16/17 |
| **Total** | **88** | **43** | **37** | **8** | **51/80 controls** |

Steering's 31 in scroll order: guided setup, follow-the-car-in-front, top speed, regen alarm,
lane-change-on-signal, wait-after-signal, steer turns, steering-stays-on, when-you-brake,
pause-below, curve speed, curve strength, speed-limit assist, speed-limit offset,
if-limit-unknown, speed-limit map, conditional experimental, experimental-on-curves,
experimental-with-car-in-front, experimental-at-stop-signs/lights, lane position,
following gap, acceleration, braking feel, automatic wipers, dip high beams,
save steering copy, update steering, undo steering, emergency disable, extra cameras.
**No section headers, no grouping** — one flat list (contrast big screen, below).

### big (3X) settings: 7 panels, 77 top-level rows + network

Sidebar order (`layouts/settings/settings.py:56-64`): **Device, Network, Preferences,
Software, Steering, Data, Developer**.

| Panel (file) | Rows | Notes |
|---|---|---|
| Device (`layouts/settings/device.py:56-68`) | 9 | 2 text rows (dongle ID, serial), pair, cabin camera, reset calibration, training guide, regulatory, change language, dual reboot/power-off row |
| Network (system `NetworkUI`, `layouts/settings/settings.py:58`) | dynamic | Wi-Fi list + tethering/metered controls in `openpilot/system/ui/widgets/network.py`; not counted |
| Preferences (`layouts/settings/toggles.py:53-166`) | 11 | 8 toggle defs + driving personality (multi) + initial max speed + DM-warning reset |
| Software (`layouts/settings/software.py:88-95`) | 6 | onroad warning label, current version, check for updates, install, branch, uninstall |
| Steering (`layouts/settings/nap.py:149-342`) | 33 + 6 headers | headers: Start here / Speed / Driving feel / Wipers and lights / Advanced / Acknowledgments; incl. Reset-to-Defaults + credits block, both absent on mici |
| Data/firehose (`layouts/settings/firehose.py`) | 0 controls | one scrolling text page |
| Developer (`layouts/settings/developer.py:206-225`) | 18 | 9 toggles, ssh keys, update history, speed tests, 6 ABS tests |
| **Total** | **77 + network** | |

### Scroll depth

Mici panels are a **horizontal** carousel of 402×180 cards (`mici/widgets/button.py:152`,
`set_rect(0,0,402,180)`; circles 180×180, button.py:73) with 20px spacing/padding
(`openpilot/system/ui/widgets/scroller.py:12` `ITEM_SPACING = 20`). One card fills
75% of the 536px width, so ~1.3 cards are visible. Content width ≈ `20 + n·402 + (n−1)·20`:

| mici panel | Cards | Content width | Screenfuls (÷536) |
|---|---|---|---|
| steering | 31 | ≈13,082px | **≈24.4** |
| developer | 17 | ≈7,174px (less: 2 circles are 180 wide) | ≈13.4 |
| device | 12 | ≈5,064px (less: 2 circles) | ≈9.4 |
| network | 8 | ≈3,376px | ≈6.3 |
| firehose | 8 (476 wide) | ≈3,968px | ≈7.4 |
| driving | 7 | ≈2,954px | ≈5.5 |
| categories | 7 | ≈2,954px | ≈5.5 |
| software | 5 | ≈2,110px | ≈3.9 |

There is a scroll indicator (`scroller.py:29-62`, 45% alpha pill at the bottom edge) but no
position text, no jump-to, no search. Reaching "extra cameras" (card 31) or "developer"
(category 7, then card 17) is a long blind swipe sequence; scroll resets to the start on
show (`scroller.py` `_reset_scroll_at_show = True`).

Big panels are vertical lists, row height 170px (`openpilot/system/ui/widgets/list_view.py:20`
`ITEM_BASE_HEIGHT = 170`), panel height ≈1030px → ~6 rows visible. Steering: 39 rows
(33 + 6 headers) ≈ 6,630px ≈ **6.4 screenfuls**; Preferences 11 rows ≈ 1.8 screenfuls.
Descriptions expand inline on tap (`list_view.py:325-340`), growing the row.

---

## (a) mici driving view

### Speed / engagement visibility

- **No current speed is ever drawn on mici.** `_draw_current_speed` exists
  (`mici/onroad/hud_renderer.py:267-277`, font 176, unit at y=290 — copied from the big UI,
  where it is called at `onroad/hud_renderer.py:109`) but is **never called** in the mici
  tree (grep: only definition + `FontSizes.current_speed`). It is dead code whose geometry
  (unit centred at y=290) would clip off the 240px screen if it were called.
- **Set speed is transient only**: shown for `SET_SPEED_PERSISTENCE = 2.5` s after a change
  or on engage (`hud_renderer.py:21,248-265`), font 112, with a 36px "MAX" (or
  "MAX, car set N") caption under it. After 2.5 s there is no speed readout of any kind.
  Personality changes reuse the same slot (72px name + 36px "driving personality",
  hud_renderer.py:250-251).
- **Engagement is colour/alpha only, no text, no shape change:**
  - steering-wheel icon 52px at bottom centre of the side panel: green (0,255,64) engaged,
    white override, white at 32% alpha disengaged (`hud_renderer.py:23-27,230-243`;
    `DIMMED_ICON_ALPHA = 0.32`, `mici/onroad/__init__.py:6`). Override and disengaged differ
    only in alpha. Warning state lerps the wheel to orange (255,115,0).
  - confidence ball: 16px-radius dot on the right edge, vertical position = confidence,
    colour green/yellow/red engaged, white-grey override, dark grey disengaged
    (`confidence_ball.py:52-76`). Colour + position both encode state; nothing labels it.
  - longitudinal: car/distance-bar icons (40×31 down to 48×10) at alpha 0.35–0.9, lit bars =
    personality, car lit = lead present (`long_indicator.py:14-15,37-45`); speed-dial icon
    when no longitudinal control. Alpha differences of 0.35 vs 0.63 vs 0.9 carry the meaning.
  - DM face icon 60px (`driver_state.py:32,45`): green/orange cone = awareness; dimmed when
    disengaged unless AlwaysOnDM (`augmented_road_view.py:330-333`).
  - **Steering-only vs speed-only is not distinguishable** in the normal HUD. The only place
    that says it in words ("Steering only" / "Speed only" / "Steering + speed") is the
    developer HUD, off by default (`lib/dev_hud.py:56-65`, gated by `NAPDeveloperHud`).
    For a pre-AP car where steering-stays-on / regen-only following are core behaviours,
    this is the central legibility gap.
- Torque bar: white/orange/yellow line segments, 35% alpha when dimmed (`torque_bar.py:230-259`).

### Alerts: geometry, fonts, colours

`mici/onroad/alert_renderer.py`:
- Colours: normal = black, userPrompt = orange (255,115,0), critical = red (255,0,21)
  (`:28-32`), drawn as a top gradient at 90% alpha fading to transparent (`:241-263`).
  Default alert covers the **full 464×240 camera area** height; lane-change alerts 140px
  (58.3%), lane-change-blocked 200px (83.3%) (`:250-261`).
- Title: lowercase, font 82 (≤12 chars) / 70 (≤16) / 54 (longer), −10 with an icon,
  shrink-to-fit floor 64 for one-line titles (`:21,271-288`) — note the floor (64) is
  *above* the long-title size (54), so the shrink loop only runs for short/medium titles;
  longer titles rely on wrapping/eliding in `UnifiedLabel` (elide defaults on,
  `openpilot/system/ui/widgets/label.py:220-221`).
- Body (text2): 40/36/32px by length, white at **65% alpha** over the fading gradient +
  camera image (`:315-340`). Contrast is weakest exactly where the gradient has faded.
- Banner alerts (e.g. brake-now): 62px strip at the bottom (26% of screen height),
  red at 60% alpha, 60px font with **no shrink floor** — the `while` loop decrements by 2
  until it fits (`:36-37,222-235`), so a long banner string can shrink arbitrarily small.
  Only text1 is shown; text2 is dropped for banners.
- Turn-signal icons 104×96, blind-spot icons 134×150 (`:102-105`) — the blind-spot icon
  alone is 62% of screen height and narrows the text column to ~310px.
- While any alert shows: set-speed/personality are suppressed
  (`augmented_road_view.py:282`), confidence ball hidden (`:294`), torque bar hidden for
  critical/banner (`:284-285`). The DM icon stays (left panel is outside the alert area).
- Offroad text state: "start the car / to use openpilot", "openpilot can't start /
  check alerts", "openpilot starting / system booting" at 46/40px
  (`augmented_road_view.py:176-218`) — "check alerts" is the only pointer; the reason
  itself is not on this screen.

### Fonts (mici, px on a 240px-tall screen)

| Surface | Sizes | Evidence |
|---|---|---|
| Set speed / MAX | 112 / 36 | hud_renderer.py:33-37 |
| Personality | 72 / 36 | hud_renderer.py:250-251 |
| Alert title / body / banner | 54–82 / 32–40 / 60→shrinks | alert_renderer.py:271-331,228-230 |
| Offroad label / sublabel | 46 / 40 | augmented_road_view.py:176-182 |
| Settings card title / subtitle | 48 (≤18 chars) else 42 / 36 | button.py:20,195-199 |
| Category card title | 64 | settings.py:15-16 |
| Grey info card title/body | 36 / 36 | button.py:370-374 |
| Offroad alert title / body | 32 / 28 | offroad_alerts.py:142-146 |
| Home title / version / branch | 96 / 36 / 36 (grey) | home.py:158-163 |
| DM "monitor off" pill / toast | 18→13 / 22 | driver_state.py:189-196,254 |
| Developer HUD | 24→19 | dev_hud.py:12,38-41 |
| Guided setup (mici) title/body/buttons | 30 / 20 / 24+20, header 18 | nap_setup.py:92-94,179-195 |
| ABS test pages | 20–26 | abs_sniff.py:52-61,210-215,308-318 |
| Keyboard chars / input text | 42 / 35 | mici_keyboard.py:11; dialog.py:101,109 |

Smallest text in the product is safety-adjacent: DM-off pill (13–18px), guided-setup body
(20px, truncated to 4 lines with "…", nap_setup.py:197-202), dev HUD blocker line (19–24px).

### Touch targets (mici)

- Settings cards 402×180, circles 180×180 — enormous, good. But a tap anywhere on a
  multi-toggle **cycles** it (button.py:337-345); there is no reverse direction and no
  picker, so correcting an overshoot on lane position (13 values) costs up to 12 more taps.
- Driving view: tap anywhere → home (`mici/layouts/main.py` click callback on the onroad
  layout; `augmented_road_view.py:220-226`), except the DM icon hit-rect (72px wide ×
  ~72–86px tall at top-left, driver_state.py:200-213) which **toggles driver monitoring**
  in one tap once acknowledged (`driver_state.py:215-235`), and left-swipe = bookmark
  (150px threshold, augmented_road_view.py:49-51). A tap meant for "go home" near the
  top-left corner instead flips a safety feature; the only feedback is a 2.5s toast at
  22px (driver_state.py:237-256) plus the icon/label change.
- Home screen: whole screen is the settings button except the rightmost 180px, which opens
  alerts if any exist (`home.py:19,188-194`) — invisible, unlabelled zones; the gear icon
  is 48×48 in the footer (home.py:165) but the target is everything.
- Sliders (confirm dialogs): 520+padding wide × 180 tall (BigSlider) / 115 (LargerSlider)
  (`openpilot/system/ui/widgets/slider.py:165-199`) — effectively full-screen.
- Onboarding small buttons 100×100 (`openpilot/system/ui/widgets/button.py:203-206`).
- Keyboard: 42px chars, drag-to-select with magnification (mici_keyboard.py:11-19).

### Clipping / overflow candidates (geometry, from code)

1. **Multi-toggle pill stack overflows the card and screen.** `BigMultiToggle._draw_content`
   draws one 84×66 pill per option at `y += 35` with no cap (button.py:347-356). Options:
   lane position 13 (`range(-60,61,10)`, nap.py:353) → last pill at y+420, i.e. 180px past
   the card bottom and off the 240px screen; following gap 7, pause-below 7, speed-limit
   offset 6 → y+210/+210/+175, also past the 180px card. The *selected* pill is invisible
   whenever the selected index is ≥6 (lane position centre = index 6). The subtitle text
   still shows the value, so state is readable, but the pill column is broken decoration
   spilling over neighbouring cards.
2. Banner font shrink has no floor (alert_renderer.py:229-230, above).
3. Alert body rect height is `rect.height - last_line_h` where `last_line_h` is an absolute
   y (`alert_renderer.py:324-330`); with the content rect starting at y=0 this works, but
   it is one layout change away from a negative-height rect. Flag, not confirmed visual bug.
4. Card titles: width hint 402−80=322px, minus icon width when a value is present
   (button.py:187-193); 48px bold, wraps then elides. Long titles are hand-broken with
   `\n` throughout nap.py/developer.py (e.g. "lane change on\nsignal alone"), i.e. authors
   are manually fitting text the widget won't fit for them. Subtitle (value) is one
   36px label in the remaining height; long values (branch names) shrink to 26px
   (software.py:266) or scroll (branch button `scroll=True`, software.py:238).
5. Home: branch label scrolls, version/commit wrap-disabled at max_width 480 (home.py:158-163).

---

## (b) Settings structure, both screens

### Grouping / naming

- Same 7 groups, **different names and order**: mici `steering, driving, network, device,
  software, firehose, developer` (lowercase) vs big `Device, Network, Preferences, Software,
  Steering, Data, Developer` (settings.py mici:52-60; big:56-64). "driving"≠"Preferences",
  "firehose"≠"Data"; steering is first on mici, fifth on big. Anyone giving phone support
  across both screens has to translate.
- Inside panels: big Steering has 6 section headers; **mici steering has none** — guided
  setup, daily driving-feel controls, experimental features and EPAS flashing are one flat
  31-card stream (nap.py:387-419). Big Preferences is one flat list of 11; mici splits the
  same controls across driving (7) and device (metric, record front, record mic).
- Item naming mostly matches in words, differs in case/punctuation ("follow the car\nin
  front" vs "Follow the car in front"; "speed control (gas + brake)" mici developer.py:95
  vs "openpilot Speed Control (gas + brake)" big developer.py:111). Mici-only absences vs
  big: **Disengage on Accelerator** (big toggles.py:61-66; no mici equivalent found),
  Reset-to-Defaults and credits (big nap.py:323-342), Change Language (big device.py:66;
  mici has no language picker), update history (big developer.py:139-145).
  Big-only absence vs mici: terms & conditions review card (mici device_layout.py:203-205).

### Search

**None, on either screen.** `grep -rni search` over both settings trees + mici widgets
returns only "searching for networks" (wifi_ui.py:264). With 88 mici cards / 77+ big rows,
finding a setting is pure scroll-and-recognise. No recently-used, no favourites, no
"changed from default" indicator anywhere.

### Subtitles / descriptions

- Mici card subtitle = current value/state (36px grey #AAA, button.py:20-22,164-165), not an
  explanation. Explanations exist only as **long-press (0.45s) hidden help**:
  `BaseButton` opens `SettingDescriptionDialog` on long-press if a description was supplied,
  otherwise the card just shakes (`button.py:33-41`; long-press threshold 0.45s in
  `openpilot/system/ui/widgets/__init__.py:205-213`). There is **no visual affordance** —
  nothing on a card says "hold for help", and cards without a description shake, which reads
  as "broken/disabled" rather than "no help available".
  Coverage: 51/80 control cards have descriptions (table above). Worst: steering 16/31 —
  missing on follow-the-car-in-front (the flagship feature, nap.py:318-319), when-you-brake,
  pause-below, curve strength, speed-limit offset, lane position, following gap,
  acceleration, braking feel, and all five advanced/flashing cards. Device 4/12.
  The dialog itself is a horizontal card carousel: title card ("scroll for details") then
  one card per sentence (dialog.py:41-63) — reading a 5-sentence description is 6 swipes.
- Big: description is inline, tap row to expand (`list_view.py:325-340`), 40px grey text
  (`list_view.py:24-25`). Coverage is near-total in Steering/Preferences (every item built
  with a description argument); gaps are a few developer toggles with `description=""`
  (SSH, joystick, lateral maneuver, UI debug — developer.py:81-124) and device rows
  (regulatory, language, reboot/power-off).

### Warning-accept dialogs

Mici pattern = red page or card stack + **slide-to-confirm** (full-width slider):
- Lane-change-on-signal, steer-turns, steering-stays-on: `RedWarning` full-screen red
  (190,0,16), 38px warning + 24px why, LargerSlider "slide to accept"; swipe-down dismisses
  without accepting (nap.py:109-154). Accepting is required **every time** the toggle is
  turned on (WarnedParamControl, nap.py:135-146) — no remembered acknowledgement.
- Driver monitoring off: first time = warning cards then red slide-to-confirm, remembered;
  after that one tap (driving.py:22-65). A separate card re-arms the warning (driving.py:84-90).
- Speed control (alpha long): 4-card warning stack + slide-to-enable circle, every enable
  (developer.py:16-30,240-257).
- EPAS flash/restore, pedal-box emergency disable, uninstall (from offroad alerts),
  forget Wi-Fi, delete eSIM, use-new-tuning-values: slide-to-confirm, red for destructive
  (nap.py:68-79,291-301; offroad_alerts.py:355-359; wifi_ui.py:249; esim_ui.py:218;
  speed_tests.py:110). Reboot/power-off/reset-calibration/uninstall: slide, and blocked
  with a "Disengage to …" dialog while engaged (device_layout.py:66-99).
- Follow-the-car-in-front toggle: no warning; instead every flip pops a "slide to reboot
  now" dialog (nap.py:56-64,318-319) — the reboot prompt is the confirmation.
- Regen alarm → "no sound": informational dialog after the fact (nap.py:226-230).

Big pattern = modal `ConfirmDialog` with text buttons: same warned toggles ("I accept" /
"Keep it off", nap.py:485), DM off ("Turn it off"/"Keep it on", toggles.py:235), alpha long
(developer.py:329), reboot/power-off/reset-calibration/uninstall/reset-defaults/emergency
disable (device.py:111,171,183; software.py:222; nap.py:562,576), follow toggle → reboot
modal with "Ignore" escape (nap.py:547).

Inconsistency: DM-off acknowledgement is remembered forever (until manually re-armed),
while lane-change/turns/steering-stays-on warnings repeat on every enable. Both are
safety warnings; the memory policy differs with no on-screen explanation.

### First setup / onboarding

- Terms → training guide, gated by params `HasAcceptedTerms` / `CompletedTrainingVersion`
  (mici onboarding.py:369-421; big onboarding.py:86-128). Mici training = 7 steps
  (attention, engaging, max speed, lane change, DM check, DM tutorial, record-front choice;
  onboarding.py:319-340), each a horizontal card stack ending in a "next" pill; DM steps
  skipped if any previous training version completed (onboarding.py:388-389). Terms page:
  QR code to comma.ai/terms + accept/decline slide circles; decline = uninstall
  (onboarding.py:342-367). **The terms themselves are never shown on-device** — QR or nothing.
- Pre-AP guided setup ("Pre-autopilot software flash", nap_content.py:10) is *not* part of
  onboarding; it lives as card 1 of steering settings (mici nap.py:256-263; big nap.py:152-160)
  and as a full-screen step renderer shared by both screens (nap_setup.py:80-213) with
  progress "step X of Y", Park re-confirmation every entry, auto-exit if the car moves.
  On mici its body text is 20px truncated to 4 lines (nap_setup.py:179-202) — the most
  consequential instructions in the product get the smallest type. Nothing in first-run
  onboarding points a pre-AP owner to it; you must already know to open steering settings.
- Pairing: home/settings flow pushes device panel and scrolls to the pairing card with a
  grow animation (settings.py:66-80); prime upsell cards follow (prime.py:57-83).

### Update screens

- Mici software panel (5 cards): version/branch info, check-for-updates (state in subtitle:
  checking / downloading / up to date / failed, tap to retry / update available, tap to
  download; disabled with reason while car on — software.py:45-187), install update
  (visible only offroad + update downloaded, software.py:190-214), branch picker
  (hidden on tested branches, software.py:249-290), uninstall. One button does both
  "check" and "download" depending on state (software.py:88-102) — the subtitle is the
  only indication of which.
- Offroad alert card "Update available … Tap to update" reboots immediately on tap
  (offroad_alerts.py:337-345,390-401) — no confirmation slider, unlike uninstall on the
  same screen. Release notes are off-device ("Read the release notes at blog.comma.ai").
- Big software panel (6 rows) mirrors this, plus current-version row whose expandable
  description carries the release notes on-device (software.py:56-68,109-113), and an
  onroad warning row. Update history lives in Developer, not Software (developer.py:139-145).

### "Why won't it engage" / offroad alerts

- **There is no engage-readiness or blocker surface in the normal UI on either screen.**
  The plain-words blocker list exists (`lib/dev_hud.py:13-40`: cruise off, car refused
  cruise, no speed signal, seatbelt, door, too slow, calibration, overheat, comm issue…)
  but renders only in the developer HUD (off by default, 19–24px, hides under alerts;
  mici dev_hud.py:12,26-52). A normal driver who taps the stalk and gets nothing sees:
  dimmed icons, maybe a transient alert, and "openpilot can't start / check alerts" when
  offroad (augmented_road_view.py:210-213).
- Offroad alerts (mici): vertical card list, 520px wide, title 32px / body 28px, severity
  icon (red/orange/green wheel), sorted by severity, refreshed every 5s
  (offroad_alerts.py:110-152,295-452). Home shows a count pill (104×52, 36px count,
  home.py:40-76); tapping the right 180px of home opens the list. Most alert cards are
  **not tappable** — only pairing (→ device settings), excessive-actuation (→ uninstall
  confirm) and update-available (→ reboot) have callbacks (offroad_alerts.py:326-359);
  the code carries the TODO: "click should always go somewhere" (offroad_alerts.py:113).
  So the alert tells you what's wrong but (usually) doesn't take you to the fix.
- Disabled settings give no reason on the card: e.g. enable-openpilot greyed while engaged
  (driving.py:114), alpha-long hidden entirely when unavailable (developer.py:196-205),
  network-usage multi-toggle starts disabled with a code TODO admitting its value may be
  wrong until pressed (network_layout.py:66-72). Grey = 35% white text (button.py:248).

---

## Problem candidates, worst first

1. **Multi-toggle pill stack overflows card/screen; selected state invisible for index ≥6.**
   Lane position (13 values) draws pills to y+420 on a 180px card / 240px screen
   (button.py:347-356; nap.py:353). Gap/pause (7) and offset (6) also overflow.
   Fix direction: cap pills, draw a position indicator, or use a picker like top-speed.
2. **No current speed, set speed vanishes after 2.5s, on the driving screen.**
   Dead `_draw_current_speed` (hud_renderer.py:267-277, never called; geometry would clip).
   Driver cannot verify speed or set-speed at a glance — for stalk-following where the car
   taps cruise up/down itself, the set speed *is* the state.
3. **Engagement state is colour/alpha-only; steering-only vs speed-only indistinguishable.**
   Wheel green/white/dim (hud_renderer.py:230-243), confidence ball colour
   (confidence_ball.py:62-68), icon alphas 0.32–0.9. Colour-vision deficiency, sunlight,
   and the pre-AP partial states (steering stays on, regen-only) all defeat it. The words
   exist already in dev HUD (lib/dev_hud.py:56-65) behind a developer toggle.
4. **"Why won't it engage" has no normal-UI answer.** Blocker translations exist
   (lib/dev_hud.py:13-40) but only in the off-by-default dev HUD at 19–24px. Offroad
   alerts mostly aren't tappable to the fix (offroad_alerts.py:113 TODO, 326-359).
5. **DM toggle is a one-tap safety switch hidden in the top-left of the driving screen**,
   adjacent to the tap-anywhere-to-go-home target (driver_state.py:200-235;
   augmented_road_view.py:220-226). Feedback is a 22px toast for 2.5s. Accidental-off
   risk vs deliberate convenience needs a deliberate decision, not an accident of layout.
6. **Mici steering panel: 31 flat cards, ≈24 screenfuls, no headers, no search** (nap.py:387-419).
   Guided setup, daily controls, experimental toggles and EPAS flashing in one stream;
   big screen proves grouping is possible (6 headers, nap.py big:152-342). Scroll resets
   to card 1 on every entry.
7. **Long-press help is undiscoverable and incomplete.** No affordance; 29/80 mici control
   cards have no description and just shake (button.py:33-41). Missing on the flagship
   follow toggle and most driving-feel controls. Big screen's tap-to-expand inline
   description is the better pattern already in the codebase.
8. **Cycle-only multi-toggles with up to 13 values, no reverse, no picker** (button.py:337-345).
   Lane position centre→full-left is 6 taps one way, 7 the other; overshoot = full lap.
   Top-speed/wait-after-signal already have proper pickers (nap.py:81-107,203-224) —
   inconsistent control vocabulary for the same kind of value.
9. **Alert body text contrast**: white 65% over a gradient fading to transparent over live
   camera (alert_renderer.py:241-263,334); banner font shrink unbounded (alert_renderer.py:229-230);
   banner drops text2 entirely. Critical information, weakest rendering.
10. **Cross-screen naming/order mismatch** (steering/driving/firehose vs
    Preferences/Data, steering 1st vs 5th) plus feature gaps per screen: no
    Disengage-on-Accelerator, language, reset-defaults, credits, update-history on mici;
    no terms review on big. Support/docs must fork per screen.
11. **Smallest type carries the biggest consequences**: guided EPAS setup body 20px
    truncated to 4 lines (nap_setup.py:197-202), DM-off pill 13–18px (driver_state.py:189-191),
    offroad alert body 28px (offroad_alerts.py:146), ABS test instructions 20–26px —
    while category cards shout at 64px (settings.py:15). Type hierarchy is inverted
    relative to importance.
12. **Warning-memory inconsistency**: DM-off warning remembered forever; lane-change /
    turns / steering-stays-on warnings repeat every enable (nap.py:135-146 vs driving.py:22-65).
    Repeated slide-to-accept trains blind acceptance; remembered-forever trains forgetting.
    Pick one policy and say it on screen.
13. **Update-available alert card reboots on a single tap, no confirmation**
    (offroad_alerts.py:340-341), on the same list where uninstall requires a red slider.
    Accidental tap while scrolling the alert list = reboot. Release notes off-device on mici.
14. **Check-vs-download is one button whose meaning flips with state** (software.py:88-102);
    only the 30px subtitle disambiguates. Same pattern big (software.py:62-68).
15. **Disabled/hidden controls explain nothing**: grey 35% text, no reason; some controls
    vanish by capability/release (developer.py:196-205) so users can't learn they exist;
    network-usage value admittedly possibly wrong until pressed (network_layout.py:66-72).
16. **Home screen invisible zones**: whole screen = settings, right 180px = alerts
    (home.py:188-194); nothing labels either. First-run discoverability relies on the
    48px gear icon implying a target 10× its size.
17. **Terms are QR-only on mici** (onboarding.py:350-358); decline = uninstall. No on-device
    text, no scroll-to-read path — acceptance without readability, and a dead end for
    anyone without a phone handy.
18. **Dead/legacy code in the mici HUD** (`_draw_current_speed`, `FontSizes.current_speed/
    speed_unit`, hud_renderer.py:33-34,267-277) with big-screen geometry — a trap for the
    next editor, and evidence the speed readout was lost in the port rather than designed out.

## What is already good (keep)

- Card size/touch targets in mici settings (402×180) and slide-to-confirm for destructive
  actions; engaged-state blocking with "Disengage to …" dialogs (device_layout.py:66-99).
- Plain-words naming on most mici steering controls and the red-warning why-lines
  (nap.py:109-154); big Steering descriptions are thorough and inline.
- Dev HUD blocker translations (lib/dev_hud.py) — the content for problem 4 already exists.
- Guided setup safety gating: Park re-confirmation, auto-exit on movement, progress count
  (nap_setup.py:99-176).
- Update button state text in plain words on both screens (software.py mici:45-187).
