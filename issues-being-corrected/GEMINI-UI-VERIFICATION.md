# Gemini UI notes, checked claim by claim

Gemini's notes ("Tesla AP1 openpilot 1.0 UI Architecture and Verified Patches for comma 3X", given to the project by Evan on 2026-12-18; copy in the project files as `openpilot-ap1-audit/inputs/gemini-ap1-ui-notes.txt`) were written against openpilot 6ccc6aba and opendbc 164418b5. Claude re-checked every claim against openpilot 7179e07 (teslaopen `ap1`) and opendbc 95420ad on 2026-12-18. The UI files did not change between those commits except for the Extra Cameras row in `device.py`, so the line references mostly still hold.

Verdicts: **confirmed** (the code says so), **wrong** (the code says otherwise), **not checkable** (needs the car, a render, or a source not in this tree).

| # | Gemini claim | Verdict | Evidence at 7179e07 / 95420ad | Used? |
|---|---|---|---|---|
| G1 | "A light hold only pauses steering" is false | confirmed | `controlsd.py` latActive ignores steeringPressed; `carcontroller.py` stops only at hands_on_level 3. Old text `ap1_setup_state.py` step 8, locked in by `test_ap1_setup_state.py:43` | Yes, step "How to turn it off" |
| G2 | Step 0 says "It is off" next to a live "is ON" | confirmed | `ap1_setup_state.py` step 0 body + `speed_control_text` | Yes |
| G2b | Developer hides the speed-control toggle before the car is recognised, so a leftover ON cannot be turned off | confirmed | `developer.py:136-139` sets it invisible when `ui_state.CP is None`, without clearing the param | Yes, `alpha_long_toggle_visible` |
| G2c | Developer text promises "Autospeed ... stopping and going" | confirmed | `developer.py:25` | Yes, removed |
| G2d | New Developer text: "the car may creep or roll at stops, recovery after pressing gas is slow" | not checkable | No code or capture shows this behaviour; it is a guess | No. Text says "how it slows, stops and starts again has not been checked" |
| G2e | Speed-control toggle should be locked to parked in both directions | wrong (as a design) | Blocking OFF while driving keeps a risky feature on. Kept: ON only parked, OFF always | Partly |
| G3 | Guide omits the 1 s double-down, the 10 s silent arm, the 1.5 s gap, and that downs in the window count | confirmed | `tesla_legacy.h:29-31, 38-66` | Yes, two steps |
| G3b | Engaged cue on the 3X is a green border and green MAX | confirmed | `augmented_road_view.py:22-25` BORDER_COLORS, `hud_renderer.py:117-126` | Yes. The disengaged border is dark blue, so the guide does not say "blue means Tesla" about this screen |
| G3c | Tesla's cue is a blue wheel on the dash | not checkable | Car behaviour, not code. Guide keeps "Tesla's dashboard wheel" | Wording only |
| G4 | Blocked alert is 66 characters and explains the cause, not the hazard | confirmed (count) | `events.py:393,406`: 34 + 32 characters | Yes: "Nothing Is Steering" / "Cancel cruise now" |
| G4b | Glance-time estimates (2.80 s, 1.05 s) and the "smallest 32 px mici tier" | not checkable | Reading-speed model and render tiers not verified | No |
| G5 | Calibration only learns above 15 mph | confirmed | `calibrationd.py:24, 191` | Yes |
| G5b | A mock boot or remount can keep stale calibration | not checked by Claude (Robot's issue 010 says confirmed) | | Guide says reset after moving the mount |
| G6 | Guide says "mount high"; AP1.md says about 4-5 fingers down on Model S | confirmed | old step 3 vs `AP1.md` Mounting | Yes |
| G6b | "4-5 fingers **below the mirror**" | not checkable | AP1.md says "4-5 fingers down" and that higher can be mirror-blocked; it does not say below the mirror | Kept AP1.md's wording |
| G6c | Model X plugs in behind the glovebox and is untested | confirmed | `AP1.md` What you need / Harness pitfalls | Yes |
| G7 | Close disappears after the first screen | confirmed | `ap1_setup.py:98-104` | Yes, Close on every step |
| G7b | AP1 Setup shows on recognised non-AP1 cars | confirmed | `device.py:61-62` unconditional | Yes, `show_ap1_setup_entry` |
| G7c | Close can pop twice if the car starts while Close is tapped | not checkable (render) | Plausible; guarded anyway with `_closed` | Yes |
| G8 | Panda runs the forward hook before the rx hook in `fdcan.h` | not checkable | xnor panda a797998 not in this sweep | No |
| G9 | Fingerprints: "only 2 Model S HW1 EPS FWs known (fingerprints.py:95-100)" | confirmed, with a new finding | One is a part number, the other is the 3-byte `\x10\x00A`, which looks like an ISO-TP header (issue 025) | Issue 025 |
| G10 | Two-column layout, 12 steps in 3 chapters, 11 vector diagrams | not checkable here | Needs a render on a 3X or workstation; Gemini says its own final layout refactor was not render-checked | Not built. Left for a follow-up with a screenshot test |
| G11 | Readability numbers (FK grade 3.71, 0 jargon by regex) | not checkable | Its banned list includes "stalk", which the guide defines on first use | No |
| G12 | "12/12 tests executed and passing" | not checkable | Its patch targets 6ccc6ab; not reproduced | No |

What was built from this: branch `ui/ap1-guide-honest` (see START-HERE.md). 20 guide tests pass; 10 of them fail on 7179e07's text.
