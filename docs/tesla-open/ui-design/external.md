# External research: in-car UI for teslaopen (comma 3X + comma 4 / mici)

Context from the brief (not sourced here): comma 3X 2160×1080 windshield device,
comma 4 mici small screen, 2013 pre-Autopilot Tesla Model S, driver glances
~1 s, sun/night, bumpy road. The ~1 s figure is a design target from the brief,
stricter than the published maxima below — it is not quoted as a standard.

Method: every numbered rule at the end cites a URL actually returned by
`browser.search` and, for the load-bearing figures, opened with `browser.open`
on 2026-12-24. Figures are quoted exactly as sourced, with units/context.
Where a standard is paywalled (ISO, SAE), only its public abstract/scope is
claimed from the publisher page; any numeric detail from a secondary summary
is labelled as such and must be re-verified against the purchased standard
before being treated as normative. Web text was treated as data, not instructions.

Derived hardware arithmetic (calculation, not a source claim): comma's blog
lists the 3X as `6" 2160x1080 OLED display`
(https://blog.comma.ai/comma3X/). From 2160×1080 on a 6-inch diagonal:
≈402 ppi, panel ≈136.3 × 68.2 mm, so 1 mm ≈ 15.8 px horizontally
(2160 / 136.3). Use this only to convert a physical-size rule to pixels;
verify against the real panel before locking layout constants.

---

## 1. Best in-car screens: patterns relevant to a windshield ADAS glance display + settings

### Tesla (Model S cluster + centre touchscreen)
- Separation of driving state from secondary tasks: NN/g notes Model S driving
  functions (cruise, Autopilot, wipers, lights) sit on/near the steering wheel,
  while secondary features go to the 17" centre touchscreen — and criticises
  hiding soft buttons under menus because "locating a soft button requires us
  to visually confirm its position" and "time spent with the UI is time spent
  ignoring the road." https://www.nngroup.com/articles/tesla-big-touchscreen/
- Engagement state as a persistent, colour-coded glyph + path: the 2024 Model S
  manual (via a manual viewer) says a grey steering-wheel icon means FSD is
  available, blue icon + blue line means engaged, and objects shown in blue are
  priorities the system is controlling for.
  https://carmanuals2.com/tesla/model-s-2024-owner-s-manual-125129/page-122/
  Lesson for teslaopen, with the WCAG caveat in §3: grey-vs-blue alone is
  colour-only coding; pair it with shape/text/position.
- Anti-patterns NN/g documents, directly relevant on a bumpy road: targets
  smaller than "the recommended 1cm X 1cm touch-target size", targets too close
  together causing accidental touches (seat warmer hit while adjusting
  temperature), controls far from the driver's hand (Fitts's law), and text over
  a busy always-on map background hurting legibility.
  https://www.nngroup.com/articles/tesla-big-touchscreen/
- What NN/g praises: showing multiple relevant windows at once reduces
  working-memory load. For a 2160×1080 ADAS screen that argues for one stable
  composite (path + lead + speed + status always in the same places), not
  paging between views while driving. Same source as above.

### Rivian (driver display + centre display)
- Dedicated driver display for ADAS visualisation: Rivian describes a
  "redesigned driver display, with 360-degree Drive View" and Highway Assist
  that "automatically steers, brakes and accelerates on select highways while
  engaged", with a driver-facing camera to detect fatigue/distraction.
  https://rivian.com/stories/meet-the-new-r1
- Pattern to borrow: surround/lead visualisation lives in the driver's forward
  line of sight, settings/media live on the centre screen. A windshield comma
  is already in the forward line of sight — so it should behave like Rivian's
  driver display (state + surroundings), not like a centre infotainment screen.

### Polestar (Android Automotive, driver display + portrait centre display)
- Two-display split with a calm driver view: T3's Polestar 2 review describes an
  11.15-inch portrait centre display and a 12-inch instrument display that can
  show directions/maps so the driver keeps guidance at hand while the centre
  screen does other things; the centre UI runs dark mode, "white text on a
  black background – presumably to avoid too many distractions", with a
  four-part home grid (maps, Assistant, phone, music) for easy access on the move.
  https://www.t3.com/reviews/android-automotive
- Polestar 3 hardware listing (manufacturer configurator): 9" driver display,
  14.5" centre display with anti-reflective coating and "advanced lighting
  technique to ensure optimal visibility in all light conditions" — a reminder
  that sun legibility is a hardware+brightness problem, not only a palette one.
  https://www.polestar.com/au/configure/polestar-3/versions/dual-motor?customerSubtype=None&customerType=B2C&productType=Cash
- Pattern to borrow: a small fixed grid of top-level destinations, persistent
  climate/status strip, dark negative-polarity default. Pattern to avoid for
  mici: burying vehicle settings behind a single top icon with swipe-up access
  that T3 found non-obvious and conflict-prone with bottom controls (same T3 URL).

### Apple CarPlay
- Template-constrained, glance-first: Apple positions CarPlay apps as letting
  people act "while staying focused on the road", with "glanceable widgets and
  Live Activities" that deliver updates "without drawing focus from the road",
  and video apps only "when parked". https://developer.apple.com/carplay
- Pattern to borrow: the system, not each feature, owns layout, sizing and
  contrast; features supply content into a few fixed templates. For teslaopen
  that means one settings-row component and one alert component with fixed
  type/target sizes — no per-feature custom screens while driving.
- Apple HIG accessibility numbers (general iOS, not CarPlay-specific — do not
  present them as CarPlay rules): default control size 44x44 pt, minimum
  28x28 pt (iOS/iPadOS); about 12 pt padding around bezelled elements, about
  24 pt around non-bezelled visible edges; contrast 4.5:1 up to 17 pts, 3:1 at
  18 pts or bold; convey information with more than colour alone (red-green and
  blue-orange pairs called out).
  https://developer.apple.com/design/human-interface-guidelines/accessibility

### Android Auto / Android for Cars (Google "Design for Driving")
This is the most directly transferable published guidance, because it gives
car-specific numbers rather than phone numbers:
- Primary text 32dp, secondary text 24dp; text items (Roman alphabet) must not
  exceed 120 characters including punctuation and spaces; contrast for icons,
  text and other images at least 4.5:1; night content must be negative polarity
  (light on dark), day may be either.
  https://developers.google.com/cars/design/design-foundations/visual-principles
- Minimum touch target 76 x 76dp, "based on both the driver's distance from the
  head unit and the need to accommodate quick taps while driving"; targets must
  not overlap; if possible at least 23dp between targets; width may be slightly
  sacrificed for height "to better accommodate up-and-down vehicle vibration"
  (visual-principles page above; sizing page below).
  https://developers.google.com/cars/design/android-auto/design-system/sizing
- Icon sizes inside those targets: primary 44 x 44dp, secondary 36 x 36dp,
  tertiary 24 x 24dp; centre icons in the target, never align to an edge.
  https://developers.google.com/cars/design/android-auto/design-system/sizing
- Consistency and motion-state clarity: icons/terminology map one-to-one to
  functions; clearly distinguish allowed vs disallowed features while in motion,
  e.g. hide the search box while driving (visual-principles page above).
- Custom settings screens (Android Automotive media): must provide Close/Back
  at top left, contrast at least 4.5:1, type at least 32dp primary / 24dp
  secondary, touch targets above 76 x 76dp; should use a dark theme, keep text
  within 120 characters, and provide at least 24dp between touch targets where
  possible. Note the 23dp vs 24dp spacing figures differ between the two Google
  pages — both are quoted as sourced; pick the larger.
  https://developers.google.com/cars/design/automotive-os/apps/media/guidelines-custom-screens

### comma four / mici (the small-screen reference point)
- comma's openpilot 1.0 notes: on comma four "the driving view is separated
  from the driver stack for greater clarity"; driver monitoring, lead car,
  driving personality and openpilot status are grouped "at a glance"; "when
  you're engaged, the wheel goes green"; night mode dims further in the dark;
  offroad alerts became "easy-to-read cards".
  https://blog.comma.ai/1.0release/
- Lesson: on the small screen, status is a compact stack beside the driving
  view, not overlays scattered over it; engaged state is one big glyph change
  (plus, per WCAG below, it still needs a non-colour cue).

## 2. openpilot forks: FrogPilot and sunnypilot UI/settings patterns

### FrogPilot
Source: project README, opened 2026-12-24. http://github.com:443/FrogAi/FrogPilot
(also https://frogpilot.com/)
- Progressive disclosure by "Tuning Level": Settings → FrogPilot holds the
  features; Tuning Level "controls how many settings you see, from Minimal
  through Standard and Advanced to Developer", and descriptions note when a
  setting needs a higher level. This is the single most relevant settings
  pattern for teslaopen's many tuneables: beginner sees few, expert sees all,
  same menu tree.
- Contextual panels: the Gas / Brake panel "only appears when openpilot
  controls your car's gas and brake" — hide inapplicable settings instead of
  greying a wall of them. Manage buttons sit beside the preceding setting and
  are disabled until that setting is on (parent toggle gates its sub-settings).
- Plain-language feature names with the mechanism in the description:
  "Always On Lateral", "Conditional Experimental Mode", "Curve Speed
  Controller", "Speed Limit Controller". Each README entry gives the exact
  menu path, which is itself a UI pattern: every setting is findable by a
  spoken path.
- Numeric tuning with real units and bounded ranges, e.g. Driving Personalities
  Following Distance 1.00–3.00 seconds ("measured in seconds, so the gap grows
  as you go faster"), smoothness values 25–200% against stock Standard as the
  100% reference. Percentages need the reference stated, as FrogPilot does.
- Alerts as optional chimes for easy-to-miss moments (green light, lead
  departing, speed-limit change), each with an explicit caveat that it is a
  nudge to check the road, not a reading of the light.
- frogpilot.com advertises "All 304 settings" with Tuning Level deciding how
  many the device shows — evidence that a fork's settings count explodes
  without a disclosure mechanism. https://frogpilot.com/

### sunnypilot
Sources: 2025.001.000 release notes and MADS user docs, opened/searched
2026-12-24. https://github.com/sunnypilot/sunnypilot/releases/tag/v2025.001.000
https://github.com/sunnypilot/user-docs/blob/HEAD/docs/features/steering/mads.md
- Settings reorganised into dedicated panels — Steering, Longitudinal,
  Vehicle, Models, Visuals, Display, Trips — i.e. grouped by driver task, not
  by code module. An "Advanced Controls" toggle gives a reduced out-of-box set
  "for a lower barrier of entry", with extra settings behind the toggle. Same
  progressive-disclosure idea as FrogPilot's Tuning Level, with two levels
  instead of four.
- MADS (Modular Assistive Driving System) decouples lateral and longitudinal
  engagement, so the UI must show steering-only, speed-only, both and neither
  as distinct states; its docs enumerate internal states (Disabled, Enabled,
  Paused, Soft Disabling, …) and brake behaviour as a three-way choice
  (Remain Active / Pause / Disengage) under Settings → Steering. Directly
  relevant to teslaopen pre-AP, where steering and speed control are likewise
  separable: never show a single "engaged" indicator for two independent axes.
- Visuals/Display customisation is extensive: brightness, interactivity
  timeouts, green-light and lead-vehicle indicators, on-screen turn signals,
  blind-spot indicators, lead chevron info, standstill timer, road-name
  display, rainbow path; plus "Screen Off while driving" with customisable
  wake-up behaviour for alerts. Pattern: every onroad overlay is individually
  toggleable, and screen-off still wakes for alerts.
- Models panel pattern: download manager, folders, favourites, fuzzy search —
  search becomes necessary once a list (models, settings) outgrows scrolling;
  note this is an offroad/parked pattern, not a driving one.
- Cautionary pattern: the same release lists many removed features and a
  "complete UI redesign" — fork UIs churn; teslaopen should keep the onroad
  glance layout stable across releases even when settings reorganise.

## 3. Published guidance: distraction, glance, text, contrast, targets

### NHTSA Visual-Manual Driver Distraction Guidelines (voluntary)
- Limit eyes-off-road to "two seconds at a time and twelve seconds total" per
  task; disable manual text entry, video entertainment/communications and
  display of text messages/web/social content unless stopped and in park.
  https://www.transportation.gov/briefing-room/us-dot-releases-guidelines-minimize-vehicle-distractions
- The Federal Register final-guidelines notice states the same criteria as
  glances of 2 seconds or less, cumulative 12 seconds or less, with an
  alternative visual-occlusion test: complete the task in a series of
  1.5-second glances, cumulative not more than 12 seconds.
  https://public-inspection.federalregister.gov/2013-09883.pdf
- Risk context from the same DOT release: visual-manual tasks with hand-held
  phones/portable devices "increased the risk of getting into a crash by three
  times" in NHTSA's naturalistic study; texting averaged 23.3 seconds total
  eyes-off-road. https://www.transportation.gov/briefing-room/us-dot-releases-guidelines-minimize-vehicle-distractions
- Implication for the brief's ~1 s target: 1 s is inside the 2 s single-glance
  maximum, but a settings task needing many 1 s glances can still breach the
  12 s cumulative budget — hence lock settings editing while moving (R-EXT-2).

### ISO 16673 (occlusion method) and ISO 15006 / 15008
- ISO 16673:2017 "provides a procedure for measuring visual demand due to the
  use of visual or visual-manual interfaces accessible to the driver while the
  vehicle is in motion", for OEM and after-market, permanently installed and
  portable systems. It is a measurement method, not a pass/fail limit by
  itself; NHTSA's 1.5 s / 12 s occlusion criteria above are the limits to test
  against. https://www.iso.org/standard/71508.html
- ISO 15006:2011 (auditory presentation) "establishes ergonomic specifications
  for the presentation of auditory information … through speech or sounds",
  aimed at intelligibility "while helping prevent auditory or mental overload"
  — the standard to consult for chime/alert design; numeric signal levels are
  in the paywalled text and are not quoted here.
  https://www.iso.org/standard/55322.html
- ISO 15008:2017 "specifies minimum requirements for the image quality and
  legibility of displays containing dynamic (changeable) visual information
  presented to the driver … while the vehicle is in motion", covering character
  legibility and colour recognition. https://www.iso.org/standard/62784.html
- Secondary summary of ISO 15008 character size (NOT the publisher; verify
  before normative use): Latin character capital height 20 arc minutes
  recommended, 16 arc minutes acceptable, 12 arc minutes minimum for low
  accuracy/speed requirements. https://orochem.org/1626319845.html
  Illustrative arithmetic only: at an assumed 700 mm viewing distance,
  20 arcmin ≈ 4.07 mm cap height and 12 arcmin ≈ 2.44 mm
  (height = distance × tan(angle)). The 700 mm distance is an assumption for
  the example, not a sourced standard value; measure the real eye-to-device
  distance in the Model S and recompute.

### SAE
- SAE J2365 is the Recommended Practice for "Calculation of the Time to
  Complete In-Vehicle Navigation and Route Guidance Tasks", for OEM and
  aftermarket route-guidance/navigation functions in passenger vehicles; it
  provides a method to calculate task completion time early in design. Use it
  to budget a settings task's operator sequence before building it; its
  operator time values are in the paywalled text and are not quoted here.
  https://saemobilus.sae.org/content/j2365_200205/

### WCAG (contrast and colour)
- Contrast (Minimum), Level AA: text and images of text at least 4.5:1;
  large-scale text at least 3:1; inactive-component/decoration/logotype text
  exempt. https://www.w3.org/TR/mwbp-wcag/mwbp-wcag20.html
- Use of Color, Level A: "Color is not used as the only visual means of
  conveying information, indicating an action, prompting a response, or
  distinguishing a visual element" — add shape or text.
  https://w3c.github.io/wcag/understanding/use-of-color.html
- Note the convergence: Google's car guidance (4.5:1 for text/icons/images,
  §1) is stricter than WCAG AA for large text (3:1). For a sunlit windshield
  display, adopt the stricter car figure for anything conveying state.

### Touch targets, reconciled
- Car-specific: 76 x 76dp minimum, ≥23dp (visual principles) / at least 24dp
  (custom screens) between targets, no overlap — Google, URLs in §1.
- Phone baseline for comparison only: Apple 44x44 pt default / 28x28 pt minimum
  — explicitly not a car figure. https://developer.apple.com/design/human-interface-guidelines/accessibility
- Physical-size floor from NN/g's Tesla critique: targets smaller than
  1cm X 1cm were called out as below the recommended size.
  https://www.nngroup.com/articles/tesla-big-touchscreen/
- dp/pt are platform units; converting them to comma pixels requires the
  platform density definition, which was not sourced here. The safe transfer
  is the physical floor (≥1 cm, preferably well above it given vibration) plus
  Google's relative spacing, converted with the derived ≈15.8 px/mm for the
  3X panel (so 10 mm ≈ 158 px) and re-measured on mici hardware.

---

## 4. Numbered rules

Each rule cites its source. "Adopt" = teslaopen design decision derived from
the cited source; the quoted figure itself is the source's.

- R-EXT-1. Design every onroad glance to complete within the brief's ~1 s
  target, and never require a single glance over 2 seconds or cumulative
  eyes-off-road over 12 seconds for any task usable while moving.
  Source: https://www.transportation.gov/briefing-room/us-dot-releases-guidelines-minimize-vehicle-distractions
- R-EXT-2. Disable settings editing, text entry and other visual-manual
  secondary tasks while moving; allow them only stopped/in park (alerts and
  one-tap state toggles excepted). Source: same DOT/NHTSA release as R-EXT-1.
- R-EXT-3. Validate any task that remains available while moving with an
  occlusion-style test: completable in 1.5-second glances, cumulative not more
  than 12 seconds. Sources: https://public-inspection.federalregister.gov/2013-09883.pdf
  and the ISO 16673:2017 method scope at https://www.iso.org/standard/71508.html
- R-EXT-4. Budget settings-task time on paper before building (operator
  sequence), per SAE J2365's calculation method for in-vehicle task time.
  Source: https://saemobilus.sae.org/content/j2365_200205/
- R-EXT-5. Primary onroad text at Google's car size of 32dp-equivalent and
  secondary at 24dp-equivalent; never shrink below the secondary size for
  information needed while driving.
  Source: https://developers.google.com/cars/design/design-foundations/visual-principles
- R-EXT-6. No onroad text item over 120 characters including punctuation and
  spaces (Roman alphabet); alert headlines should be far shorter.
  Source: https://developers.google.com/cars/design/design-foundations/visual-principles
- R-EXT-7. Contrast at least 4.5:1 for all text, icons and images conveying
  information, day and night — the car figure, stricter than WCAG AA's 3:1
  large-text allowance. Sources:
  https://developers.google.com/cars/design/design-foundations/visual-principles
  and https://www.w3.org/TR/mwbp-wcag/mwbp-wcag20.html
- R-EXT-8. Night mode must be negative polarity (light on dark) and dim
  further in the dark; day mode may be either polarity but must still meet
  R-EXT-7 in sun. Sources:
  https://developers.google.com/cars/design/design-foundations/visual-principles
  and https://blog.comma.ai/1.0release/
- R-EXT-9. Never encode state by colour alone (engaged, lead, blind spot,
  alert severity): add shape, position, icon or text. Sources:
  https://w3c.github.io/wcag/understanding/use-of-color.html and
  https://developer.apple.com/design/human-interface-guidelines/accessibility
- R-EXT-10. Touch targets at least 76 x 76dp-equivalent, non-overlapping, with
  at least 24dp-equivalent spacing where possible (the larger of Google's two
  quoted spacings, 23dp and 24dp). Sources:
  https://developers.google.com/cars/design/android-auto/design-system/sizing
  and https://developers.google.com/cars/design/automotive-os/apps/media/guidelines-custom-screens
- R-EXT-11. No touch target below 1cm X 1cm physical size on either device;
  on the 3X that is ≈158 px by the derived panel arithmetic in the header.
  Source: https://www.nngroup.com/articles/tesla-big-touchscreen/
- R-EXT-12. For vibration, favour taller-than-wide targets (width may be
  slightly sacrificed for height at equal area) and generous spacing, because
  adjacent small targets cause accidental touches. Sources:
  https://developers.google.com/cars/design/design-foundations/visual-principles
  and https://www.nngroup.com/articles/tesla-big-touchscreen/
- R-EXT-13. Centre icons inside their touch targets; primary icons
  44 x 44dp-equivalent, secondary 36 x 36dp, tertiary 24 x 24dp.
  Source: https://developers.google.com/cars/design/android-auto/design-system/sizing
- R-EXT-14. One stable onroad composite — path, lead, speed, status always in
  the same places; no paging between views while driving, and no text over a
  busy moving background without a solid backing panel. Sources:
  https://www.nngroup.com/articles/tesla-big-touchscreen/ and
  https://blog.comma.ai/1.0release/
- R-EXT-15. Separate the driving view from the status/driver stack (comma four
  pattern); on mici the stack is compact and beside, not over, the road view.
  Source: https://blog.comma.ai/1.0release/
- R-EXT-16. Show lateral and longitudinal engagement as independent states
  (steering-only / speed-only / both / neither), never one combined
  "engaged" indicator. Source (MADS state model):
  https://github.com/sunnypilot/user-docs/blob/HEAD/docs/features/steering/mads.md
- R-EXT-17. Clearly distinguish allowed vs disallowed features while in
  motion (hide or visibly disable driving-locked controls, e.g. search).
  Source: https://developers.google.com/cars/design/design-foundations/visual-principles
- R-EXT-18. Settings use progressive disclosure: a small default set, with
  Advanced/Developer levels revealing more in the same tree (FrogPilot Tuning
  Level: Minimal/Standard/Advanced/Developer; sunnypilot Advanced Controls
  toggle). Sources: http://github.com:443/FrogAi/FrogPilot and
  https://github.com/sunnypilot/sunnypilot/releases/tag/v2025.001.000
- R-EXT-19. Group settings by driver task into named panels (sunnypilot:
  Steering, Longitudinal, Vehicle, Models, Visuals, Display, Trips), and hide
  panels that do not apply to the car (FrogPilot hides Gas / Brake when
  openpilot does not control gas/brake). Sources: same two URLs as R-EXT-18.
- R-EXT-20. Every tuneable shows real units and bounded range, with any
  percentage's reference stated (FrogPilot Following Distance 1.00–3.00
  seconds; smoothness 25–200% of stock Standard = 100%).
  Source: http://github.com:443/FrogAi/FrogPilot
- R-EXT-21. Sub-settings live behind a Manage affordance beside their parent
  toggle, disabled until the parent is on; every setting has a speakable menu
  path. Source: http://github.com:443/FrogAi/FrogPilot
- R-EXT-22. Settings screens provide Close/Back at top left, dark theme,
  ≥4.5:1 contrast, ≥32dp/24dp type and >76 x 76dp targets (Google custom
  settings-screen requirements). Source:
  https://developers.google.com/cars/design/automotive-os/apps/media/guidelines-custom-screens
- R-EXT-23. Each onroad overlay (lead indicator, blind spot, turn signals,
  standstill timer, road name) is individually toggleable, and screen-off
  while driving still wakes for alerts. Source:
  https://github.com/sunnypilot/sunnypilot/releases/tag/v2025.001.000
- R-EXT-24. Auditory alerts follow ISO 15006:2011's aim — intelligible speech/
  sounds without auditory or mental overload; consult the standard's signal
  specifications before adding new chimes, and keep optional chimes opt-in
  with stated caveats (FrogPilot Alerts pattern). Sources:
  https://www.iso.org/standard/55322.html and http://github.com:443/FrogAi/FrogPilot
- R-EXT-25. Character legibility is checked against ISO 15008:2017's minimum
  image-quality/legibility requirements for in-motion displays; the secondary
  summary's 20 arcmin recommended / 12 arcmin minimum cap height must be
  verified against the purchased standard before use as a pass/fail limit.
  Sources: https://www.iso.org/standard/62784.html and
  https://orochem.org/1626319845.html
- R-EXT-26. The system owns layout: features supply content into fixed
  templates/components with fixed type and target sizes (CarPlay template
  model), rather than drawing custom driving screens.
  Source: https://developer.apple.com/carplay
- R-EXT-27. Keep the onroad glance layout stable across releases even when
  settings reorganise; fork UIs churn (sunnypilot complete redesign + removed
  features in one release) and drivers rely on learned positions.
  Source: https://github.com/sunnypilot/sunnypilot/releases/tag/v2025.001.000
- R-EXT-28. Treat sun legibility as brightness/anti-reflection plus contrast,
  not palette alone (Polestar lists anti-reflective coating and lighting for
  visibility in all light conditions); test the 3X/mici in direct sun before
  finalising colours. Source:
  https://www.polestar.com/au/configure/polestar-3/versions/dual-motor?customerSubtype=None&customerType=B2C&productType=Cash

Rule count: 28 (R-EXT-1 … R-EXT-28).
