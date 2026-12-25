# Step 2 — One design for everything (both screens, day + night)

Pictures: `docs/tesla-open/ui-design/*.svg` (exact viewBox 2160×1080 /
536×240, text so they push through the connector) with PNG twins for the
owner. "Before" pictures are faithful recreations from code values, labelled
as recreations, not device screenshots. Font in pictures is a proxy; device
uses Inter. Nothing here changes what an option does, its code name, or its
default. Warnings are never smaller, later, quieter, or easier to miss;
speed, engagement, and take-control are never hidden; driving screens need
at most one tap and no typing.

## Directions shown, and my choice

**Driving view — A "Calm cluster" (chosen) vs B "Edge rails".**
A keeps speed centre-top where drivers already look (learned position,
R-EXT-27), engagement pills in words above it, MAX left, LIMIT right as a
sign, car-ahead chip bottom. B clears the centre but splits the glance
left/right and shrinks the road view behind two opaque rails. A wins on
glance time and habit; B's one good idea (lead gap as a big number) is
folded into A's chip. Pictures: `after-3x-driving-A-day/night`,
`after-3x-driving-B-day/night`, `after-comma4-driving-A-day/night`,
`after-comma4-driving-B-day`; befores `before-3x-driving-day/night`,
`before-comma4-driving-day`.

**Settings home — A "Group rail + cards" (chosen) vs B "Top tabs + grid".**
A: six named groups always visible on the left (Driving, Safety,
Screen & sound, Car setup, Software, Developer — same names/order both
screens, fixing Step 1 #15), search on top (parked only), every option a
card with a one-line plain subtitle and its control. B hides groups behind
a tab row that scrolls and halves card width. A wins: no hidden groups,
subtitle always readable, one tap to any group. Pictures:
`after-3x-settings-A/B`, `after-comma4-settings-A`; befores
`before-3x-settings`, `before-comma4-settings`.

## Tokens

### Colour (day = same palette, higher backing opacity; night = dimmed)
| Token | Value | Use |
|---|---|---|
| ink | `#0A0E12` | settings/setup background |
| panel | `#12181E` α232 day / α238 night | driving cards, pills |
| card | `#1E2730` | settings cards |
| line | `#465664` | card borders |
| text | `#FFFFFF` | primary (≥12:1 on panel/card) |
| sub | `#B2C0CA` | subtitles (≥7:1 on card) |
| faint | `#82929E` | placeholders only, never driving info |
| green | `#40E096` on `#103C2A` | steering/following ON, engaged |
| amber | `#FFB040` on `#34240E` | experimental, caution, held/unknown |
| red | `#FF5454`, banner `#BE1824` α~0.56 + solid top edge | brake-now, critical |
| blue | `#6EBEFF` | held limit, primary setup button `#185AC8` |

Rules: every information pair ≥4.5:1 (R-EXT-7) — this fixes userPrompt
3.34:1 and banner ~2.5–3.5:1 (Step 1 #10) by darkening backing, never by
shrinking text. State is never colour alone (R-EXT-9): ON/OFF words,
✓/✗, pill shape + icon + text. Path keeps its green→red slowing cue
(Claude, agent-log 4:24 PM: rainbow hides it, descriptions must say so —
the new look does not hide it).

### Type (nominal px; remember device renders ×1.16, Step 1 audit)
3X: speed 230, MAX/LIMIT number 150/104, pill text 40, card title 50,
subtitle 36, alert headline ≥130 (banner) — never below today's sizes for
warnings. Comma 4: speed 80, MAX/LIMIT 48, pill 24, card title 28–32,
subtitle 24. No driving text below 24 px on comma 4 / 36 px on 3X.
Alert text wraps or shrinks to a floor, never overflows, never drops
text2 (fixes Step 1 #4/#9); button labels are measured and fit-checked
(Claude's "Put them back" / "experimental, parked" clipping class).

### Spacing, targets, cards, buttons
8 px grid (3X) / 4 px (comma 4). Driving touch targets ≥160 px tall on 3X
(≥1 cm physical, R-EXT-11), ≥64 px on comma 4, taller-than-wide where
possible (R-EXT-12), padded so near misses hit nothing dangerous — in
particular no safety toggle beside a tap-anywhere zone (Step 1 #7), and no
road tap that reflows the driving view (Step 1 #17: sidebar opens from an
edge handle/button, content does not shrink under speed/alerts).
Cards: radius 30–44 (3X) / 16–20 (comma 4), 2–6 px border, title +
one-line subtitle + control right. Toggles say ON/OFF in words. Multi-value
controls are pickers or −/+ steppers with the value in real units, never
cycle-only, never a pill stack that can overflow (Step 1 #11/#14).

### Icons (all original, drawn from primitives)
Steering wheel (ring + spoke), car-ahead glyph, magnifier, ✓/✗, ⚠,
chevron ›, −/+. No copied logos/icons/fonts/pictures. Icons always paired
with a word on driving screens.

### Warnings and sounds
Banner (regen won't be enough): see-through red, bottom band only
(360 px 3X / 92 px comma 4), solid red top edge, road and lead visible
above it, headline 150/44 px, one plain sub-line, speed/MAX/LIMIT/pills
stay visible, lead chip suppressed under the banner so nothing competes.
Never full-screen for brake-soon/now; take-control keeps today's size,
timing, and sound or better. Sounds: keep today's mapping and the regen
instant-max behaviour; fix collisions (prompt vs promptRepeat, soft vs
immediate) with distinct patterns; engage/disengage distinct and audible
in a quiet cabin (not 10% gain); optional chimes opt-in with a safety
floor, per-alert volumes never below it. No new chime without checking
ISO 15006 aims (R-EXT-24).

## The six screens

1. **Driving view** — A chosen, above. Speed centre, STEERING ON /
   FOLLOWING ON pills in words (independent states, R-EXT-16; OFF states
   grey with the word OFF, never just dimmer), MAX card left ("your
   limit"), LIMIT sign-button right, one tap toggles follow-limit, state
   in words ("follow limit: ON", HELD/unknown in amber/blue with reason),
   car-ahead chip "Car ahead 2.1 s · 57 mph" (absent = no chip, and
   "no car ahead" is not faked). Comma 4 gets current speed back
   (Step 1 #1) and persistent MAX. Stale data: value greys + "—" after
   the LIMIT-style 5 s pattern, never frozen-as-live (Step 1 #5/#20).
2. **Settings home** — A chosen, above. Search parked-only (disabled with
   reason while moving, R-EXT-2/17), subtitle under every option, group
   rail identical both screens, "changed from default" dot, recently used
   row. 88 cards become 6 groups; steering's 31 get section headers on
   comma 4 too.
3. **Option page + warning** — `after-3x-option-warning`,
   `after-comma4-option-warning`: plain what-it-does, what it cannot do
   ("cannot use the brakes"), EXPERIMENTAL pill, amber warning card,
   "Keep it off" / "I understand — turn on" equal-size buttons. One
   warning-memory policy for all warned features, stated on screen
   (Step 1 audit: DM-off remembered vs lane-change repeated).
4. **Live tuning (3X only; rows/names/steps per Claude's M1 answer,
   4:25 PM)** — `after-3x-live-tuning` next to `before-3x-live-tuning`
   (recreation from M1's description of the present panel). TUNE/CLOSE
   button, bottom sheet off the road ahead and alert area, five settings
   one at a time in M1 order (slowing how strong 7 steps standard 3rd;
   slowing how it starts 5; speeding how strong 7; speeding how it starts
   5; speeding how soon 5), position track with standard marked, −/+
   ≥144 px, one step per tap eased in, three presets (From test drives /
   As before this drive → Back to my changes / Standard), auto-close when
   left alone, gone under full-screen alert. No typing, no drag slider.
5. **Regen banner** — above; `after-3x-regen-banner`,
   `after-comma4-regen-banner`, before `before-3x-regen-banner`.
6. **First setup / updates / why-won't-it-engage** —
   `after-3x-first-setup` (3 checks, one big blue primary button, EPAS
   defined first use, parked checks before first drive, "following cannot
   brake" up front), `after-3x-updates` (steps with ✓, %, minutes left,
   "never a silent logo" failure line), `after-3x-why-wont-engage` +
   comma 4 twin (ordered ✓/✗ checklist from the existing dev-HUD blocker
   words, first ✗ highlighted with the fix in plain words).

## Step 3 shape (after Claude answers READY)
One switch, off by default; off = every screen looks/works exactly as
today (Claude's test: both driving screens on made-up drives old vs new
all-off, pixel-identical; both settings pages every row drawn + buttons
pressed; each message missing in turn). New files only; shared settings
files untouched until Claude says free; held cruise-tuning/live_tune and
speedlimit files untouched. Frame time measured before/after on device;
missing-data states tested per message. One screen per commit, each
marked READY.
