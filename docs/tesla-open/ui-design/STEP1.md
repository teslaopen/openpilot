# Step 1 — Research: in-car screens, forks, guidance, and our 20 worst problems

Base: preapone `a37b306`. Screens verified in code: comma 3X **2160×1080**,
comma 4 (mici) **536×240** (`openpilot/system/ui/lib/application.py:826-832`).
Detail files: `external.md` (sourced external research, 28 rules R-EXT-1…28),
`audit-3x.md`, `audit-mici-settings.md` (code audits with file:line evidence).
Every external rule below carries its source; figures are the source's, not ours.

## 1. What the best in-car screens do (and what we take from each)

- **Tesla** — NN/g's critique is the cautionary tale: soft buttons need visual
  confirmation, targets below the recommended 1 cm × 1 cm, accidental touches,
  text over a busy map. We take: ≥1 cm targets, solid backing panels, never
  text over a busy moving background (R-EXT-11/14).
  Source: https://www.nngroup.com/articles/tesla-big-touchscreen/
- **Rivian** — driver display is a dedicated driving composite (360° Drive
  View, Highway Assist state in one stable place), separate from the centre
  infotainment screen. We take: one stable driving composite, status never
  paged away (R-EXT-14/15). Detail in `external.md`.
- **Polestar / Android Automotive** — dark negative-polarity UI, four-part
  grid, anti-reflective centre display for sun. We take: light-on-dark night
  mode, sun legibility = brightness + contrast, tested in direct sun
  (R-EXT-8/28). Source: https://www.polestar.com/au/configure/polestar-3/versions/dual-motor?customerSubtype=None&customerType=B2C&productType=Cash
- **Apple CarPlay** — template-constrained: the system owns layout, apps
  supply content into fixed components with fixed type/target sizes;
  glanceable widgets, video only parked. We take: features supply content
  into fixed templates, never custom driving screens (R-EXT-26).
  Source: https://developer.apple.com/carplay
- **Android Auto / Design for Driving** — the most usable numbers: primary
  text 32dp-equivalent, secondary 24dp, ≤120 characters per text item,
  ≥4.5:1 contrast, 76×76dp targets, taller-than-wide targets for vibration.
  We take all of these as floors (R-EXT-5/6/7/10/12).
  Sources: https://developers.google.com/cars/design/design-foundations/visual-principles
  and https://developers.google.com/cars/design/android-auto/design-system/sizing
- **comma four / mici** — driving view separated from the driver/status
  stack; night dimming. We take: status beside, not over, the road view
  (R-EXT-15). Source: https://blog.comma.ai/1.0release/

## 2. openpilot forks

- **FrogPilot** — Tuning Level (Minimal→Developer) progressive disclosure;
  contextual panels hidden when the car lacks the hardware (Gas/Brake);
  Manage-beside-toggle sub-settings; every tuneable in real units with
  bounded range (Following Distance 1.00–3.00 s). We take R-EXT-18/19/20/21.
  Source: http://github.com:443/FrogAi/FrogPilot
- **sunnypilot** — settings grouped by driver task (Steering, Longitudinal,
  Vehicle, Models, Visuals, Display, Trips), Advanced Controls toggle, MADS
  independent lateral/longitudinal states, individually toggleable overlays,
  screen-off wakes for alerts. We take task grouping + independent
  steering/speed states (R-EXT-16/19/23) — critical on this car, where
  steering-stays-on and regen-only following are separate facts.
  Sources: https://github.com/sunnypilot/sunnypilot/releases/tag/v2025.001.000
  and https://github.com/sunnypilot/user-docs/blob/HEAD/docs/features/steering/mads.md

## 3. Published guidance (rules we adopt)

Full list with sources: `external.md` R-EXT-1…28. The load-bearing ones:

- Glances: design for the brief's ~1 s; never require >2 s single glance or
  >12 s cumulative eyes-off-road while moving (NHTSA/DOT, R-EXT-1);
  validate moving tasks occlusion-style, 1.5 s glances / 12 s cumulative
  (ISO 16673:2017 method, R-EXT-3).
  Sources: https://www.transportation.gov/briefing-room/us-dot-releases-guidelines-minimize-vehicle-distractions
  · https://www.iso.org/standard/71508.html
- Disable settings editing and text entry while moving; one-tap state
  toggles excepted (R-EXT-2, same DOT source). Search is parked-only.
- Contrast ≥4.5:1 for all information-bearing text/icons, day and night —
  Google's car figure, stricter than WCAG AA large-text 3:1 (R-EXT-7).
  Sources: https://developers.google.com/cars/design/design-foundations/visual-principles
  · https://www.w3.org/TR/mwbp-wcag/mwbp-wcag20.html
- Never encode state by colour alone (R-EXT-9).
  Source: https://w3c.github.io/wcag/understanding/use-of-color.html
- Auditory alerts: intelligible, no overload (ISO 15006:2011, R-EXT-24);
  legibility checked against ISO 15008:2017 — its arcmin figures are from a
  secondary summary and must be verified against the purchased standard
  before use as pass/fail (R-EXT-25, flagged honestly in `external.md`).
- dp/pt→comma-pixel conversion is **not** sourced; rules use dp-equivalents
  plus the physical ≥1 cm floor (≈158 px on 3X by derived panel arithmetic
  from comma's sourced 6″ 2160×1080 spec, labelled as calculation).

## 4. The 20 worst problems on our screens today, worst first

Screen = 3X (2160×1080) / comma 4 mici (536×240). Paths relative to
`openpilot/selfdrive/ui/` unless prefixed. Contrast ratios computed from
code values (method in `audit-3x.md`).

1. **comma 4 shows no current speed, ever; set speed vanishes after 2.5 s.**
   `_draw_current_speed` is dead code, never called, geometry would clip.
   For stalk-following the set speed *is* the state. mici —
   `mici/onroad/hud_renderer.py:21,248-277`.
2. **Full alert blanks 91.8% of the road view** (2100×1020), and the
   selfdriveState-timeout path escalates to it while moving. 3X —
   `onroad/alert_renderer.py:101-106,170-172`.
3. **Engagement is colour/alpha only on both screens; steering-only vs
   speed-only indistinguishable.** Override ≡ disengaged (#919B95) in the
   3X HUD; mici wheel green/white/dim, confidence ball colour+position,
   nothing labelled. The words exist only in the off-by-default dev HUD.
   3X `onroad/hud_renderer.py:36-38`; mici `mici/onroad/hud_renderer.py:230-243`,
   `lib/dev_hud.py:51-65`. (Violates R-EXT-9/16.)
4. **Small alerts silently drop text2** — "Steering Stays On" headline
   shows, its how-to-turn-it-off instruction never does. 3X —
   `onroad/alert_renderer.py:188-189`; `selfdrived/events.py:1175-1181`.
   Mici banners drop text2 too (`mici/onroad/alert_renderer.py:222-235`).
5. **Frozen speed/MAX/path/lead/face on stale data, no stale indication.**
   No timeout at all, vs LIMIT's good 5 s pattern. 3X —
   `onroad/hud_renderer.py:68-92`, `onroad/model_renderer.py:93-112`.
6. **"Why won't it engage" has no normal-UI answer.** Plain-words blockers
   exist only in the dev HUD at 19–24 px; offroad alerts mostly aren't
   tappable to the fix (code TODO admits it). Both —
   `lib/dev_hud.py:13-40`, `mici/layouts/offroad_alerts.py:113,326-359`.
7. **Driver-monitoring toggle is a one-tap safety switch hidden in the
   mici driving screen's top-left**, beside tap-anywhere-to-go-home;
   feedback is a 22 px toast for 2.5 s. mici —
   `mici/onroad/driver_state.py:200-256`.
8. **Mid/banner alerts cover the bottom third** incl. near-field path and
   close lead; driver icon + "Monitor off" pill draw *over* the alert.
   3X — `onroad/alert_renderer.py:28,46,170-176`,
   `onroad/augmented_road_view.py:94-95`.
9. **Alert text never wraps/shrinks** (3X small/mid/banner; mici banner
   shrink has no floor). Long text2 + 12 locales overflow; a long mici
   banner can shrink arbitrarily small. 3X `onroad/alert_renderer.py:187-215`;
   mici `mici/onroad/alert_renderer.py:229-230`. Claude's 4:24 PM log entry
   confirms the same class live: "Put them back" touches button edges (3X),
   "experimental, parked" cut off (comma 4).
10. **Warning contrast fails the 4.5:1 car floor**: white on userPrompt
    orange 3.34:1; white on 60%-red banner over bright road ~2.5–3.5:1;
    mici alert body white at 65% over a fading gradient. 3X
    `onroad/alert_renderer.py:37,44-45`; mici `mici/onroad/alert_renderer.py:241-263,334`.
11. **Mici multi-toggle pill stack overflows card and screen; selected
    state invisible for index ≥6** (lane position centre!). 13 pills drawn
    to y+420 on a 180 px card / 240 px screen. mici —
    `mici/widgets/button.py:347-356`, `mici/layouts/settings/nap.py:353`.
12. **Settings: 88 mici cards / 77+ 3X rows, no search anywhere.**
    Mici steering = 31 flat cards ≈24 screenfuls, no headers; scroll resets
    to card 1 every entry. Both — counts/method in
    `audit-mici-settings.md`; `mici/layouts/settings/nap.py:387-419`.
13. **Long-press help is undiscoverable and incomplete**: no affordance,
    29/80 mici cards have no description and just shake; missing on the
    flagship follow toggle. mici — `mici/widgets/button.py:33-41`.
14. **Cycle-only multi-toggles, up to 13 values, no reverse, no picker**
    — overshoot costs a full lap. mici — `mici/widgets/button.py:337-345`.
15. **Cross-screen naming/order mismatch + feature gaps per screen**
    (steering/driving/firehose vs Preferences/Data; steering 1st vs 5th;
    no Disengage-on-Accelerator/language/reset-defaults on mici). Both —
    `mici/layouts/settings/settings.py:52-60`,
    `layouts/settings/settings.py:56-64`.
16. **Smallest type carries the biggest consequences**: guided EPAS setup
    body 20 px truncated to 4 lines (mici), DM-off pill 13–18 px, offroad
    alert body 28 px — while category cards shout at 64 px. Hierarchy
    inverted vs importance. mici — `mici/layouts/settings/nap_setup.py:197-202`,
    `mici/onroad/driver_state.py:189-191`.
17. **Any road tap toggles the sidebar and reflows the whole 3X driving
    view 2160→1860 wide** — accidental tap moves speed/alerts. 3X —
    `onroad/augmented_road_view.py:108-112`, `layouts/main.py:71-75`.
18. **Unset MAX dash / "car set" grey vanishes over bright road**
    (1.46:1 / ~2.4:1 worst case); MAX vs LIMIT are near-identical stacked
    boxes, no units, metric width mismatch. 3X —
    `onroad/hud_renderer.py:39-41,121-122`, `onroad/speed_limit.py:17,76-90`.
19. **Night is brightness-only**: 30% backlight floor, no palette change,
    stale light sensor → fixed 50% while driving; offroad fixed 50 with
    no ambient adaptation. 3X — `ui_state.py:20-23,212-213,394-409`.
20. **Missing-data states look like valid states**: speed 0 before
    carState, no-lead ≡ nothing drawn, camera loss = blank blue, no-model
    = plain video; lead chevron fill α=0 beyond 40 m with no
    distance/speed text. 3X — `onroad/hud_renderer.py:71-75`,
    `onroad/model_renderer.py:75-76,90,217-236`.

Also recorded (audit files): font-scale trap — on-device glyphs render at
×1.16 not the big-UI ×1.242, so BIG=1 test screenshots don't match the car
(`application.py:32,67,82`); warning-memory inconsistency (DM-off remembered
forever, lane-change warnings repeat every enable); update-available card
reboots on one tap with no confirmation (mici); terms QR-only on mici;
sound collisions (prompt≡promptRepeat file, engage chime at 10% gain in a
quiet cabin, 4 s/8 s critical ramp — regen brake alerts already skip the
ramp at full volume, keep that).

## 5. What is already good (don't regress)

Regen brake banner see-through, never full-screen, instant-max sound;
LIMIT stale pattern (5 s → "no map", HELD labelled); onroad touch padding
so near misses don't open the sidebar; selfdriveState watchdog; mici card
size (402×180) and slide-to-confirm for destructive actions; guided-setup
safety gating; dev HUD blocker translations (content for problem 6 exists).
Claude's checks (agent-log 4:24 PM): rainbow path pixel-identical with the
option off — but it hides the path's green→red slowing cue when on, so its
descriptions must say so; that cue must survive any new look too.
