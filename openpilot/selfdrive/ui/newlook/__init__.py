"""New look for the driving screens (Muse UI workstream, Step 3).

One switch, NAPNewLook, off by default. With it off, every screen looks and
works exactly as before: the handover in augmented_road_view.py returns
before drawing anything and the stock path runs untouched.

Layout and colours live apart from drawing code (layout.py, colors.py).
state.py turns messages into what the screen may honestly say, including
missing/stale data. controls.py is the quick-control logic. driving.py is
the comma 3X driving view, direction B "Edge rails" with the most-used
controls on it (owner pick via Claude, agent-log 2026-12-24 4:51 PM);
direction A is left out.
"""
