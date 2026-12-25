"""New look for the driving screens (Muse UI workstream, Step 3).

One switch, NAPNewLook, off by default. With it off, every screen looks and
works exactly as before: the handover in augmented_road_view.py returns
before drawing anything and the stock path runs untouched.

Layout and colours live apart from drawing code (layout.py, colors.py) so
direction B can reuse them if the owner picks it over A. state.py turns
messages into what the screen may honestly say, including missing/stale
data. driving.py is the comma 3X driving view, direction A "Calm cluster"
with Claude's fixes (agent-log, 2026-12-24).
"""
