#!/usr/bin/env python3
"""Direction B quick-controls driving view pictures, 2160x1080, SVG + PNG twins.
Geometry here is the geometry newlook/layout.py encodes for the build."""
import os, sys, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
from render_pictures import road, txt, tw, rr, F, OUT, WHITE

W, H = 2160, 1080
GREEN = (64, 224, 150); SUB = (178, 192, 202); LINE = (70, 86, 100)
AMBER = (255, 176, 64); RED = (255, 84, 84)
# geometry (x, y, w, h)
MAX_C = (48, 40, 320, 252); LIMIT_C = (1792, 40, 320, 252)
SPEED = (780, 16, 600, 300)
STEER_PILL = (396, 96, 360, 88); FOLLOW_PILL = (1404, 96, 360, 88)
RAIL_L, RAIL_R, RAIL_W = 48, 1584, 528
CARD_Y = (304, 544); CARD_H = 224; BTN_Y, BTN_H = 784, 160
LEAD_CHIP = (730, 952, 700, 96)

def panel(d, box, night, outline=LINE, width=3):
    x, y, w, h = box
    fill = (18, 24, 30, 238 if night else 218)
    rr(d, [x, y, x + w, y + h], 36, fill=fill, outline=outline, width=width)

def label(d, box, s, color=SUB):
    size = 38
    while tw(d, s, size) > box[2] - 56 and size > 28:
        size -= 2
    txt(d, (box[0] + 28, box[1] + 10), s, size, color)

def stepper(d, box, value, night, vsize=64, vcolor=WHITE):
    """- [value] + with 28px gaps; buttons 132x160 (target height 160)."""
    x, y, w, h = box
    by = y + 56
    for bx, glyph in ((x + 16, "−"), (x + w - 16 - 132, "+")):
        rr(d, [bx, by, bx + 132, by + 160], 28, fill=(44, 56, 68, 255), outline=LINE, width=3)
        txt(d, (bx + 66, by + 80), glyph, 84, WHITE, anchor="mm")
    txt(d, (x + w / 2, by + 80), value, vsize, vcolor, anchor="mm")

def segments(d, box, names, selected, night):
    x, y, w, h = box
    by = y + 56
    for i, name in enumerate(names):
        bx = x + 16 + i * (152 + 20)
        sel = i == selected
        rr(d, [bx, by, bx + 152, by + 160], 28,
           fill=(16, 60, 42, 255) if sel else (44, 56, 68, 255),
           outline=GREEN if sel else LINE, width=5 if sel else 3)
        txt(d, (bx + 76, by + 80), name, 28, GREEN if sel else WHITE, anchor="mm")

def toggle_card(d, box, title, on, night, tag=None):
    dm = title.startswith("Driver")
    panel(d, box, night, outline=GREEN if on else RED if dm else LINE,
          width=5 if (on or dm) else 3)
    label(d, box, title)
    if tag:
        txt(d, (box[0] + box[2] - 28, box[1] + box[3] - 46), tag, 34, AMBER, anchor="ra")
    # big state word left, switch right; whole card is the target
    txt(d, (box[0] + 36, box[1] + 132), "ON" if on else "OFF", 92,
        GREEN if on else RED if dm else SUB, anchor="lm")
    sx, sy = box[0] + box[2] - 236, box[1] + 84
    rr(d, [sx, sy, sx + 200, sy + 96], 48,
       fill=(18, 120, 80, 255) if on else (90, 24, 24, 255) if dm else (56, 66, 76, 255),
       outline=GREEN if on else RED if dm else LINE, width=4)
    cx = sx + 152 if on else sx + 48
    d.ellipse([cx - 36, sy + 12, cx + 36, sy + 84], fill=WHITE)

def big_button(d, box, title, sub, night, accent=WHITE):
    panel(d, box, night, outline=accent, width=4)
    size = 56
    while tw(d, title, size) > box[2] - 48 and size > 36:
        size -= 4
    txt(d, (box[0] + box[2] / 2, box[1] + 58), title, size, accent, anchor="ma")
    txt(d, (box[0] + box[2] / 2, box[1] + 122), sub, 34, SUB, bold=False, anchor="ma")

def top_cluster(d, night):
    # MAX left, LIMIT right, speed centre no box, pills beside speed
    panel(d, MAX_C, night, outline=GREEN, width=5)
    txt(d, (208, 62), "MAX", 44, GREEN, anchor="ma")
    txt(d, (208, 112), "65", 130, WHITE, anchor="ma")
    txt(d, (208, 242), "your limit", 36, SUB, bold=False, anchor="ma")
    panel(d, LIMIT_C, night, outline=GREEN, width=5)
    txt(d, (1952, 62), "LIMIT", 44, GREEN, anchor="ma")
    txt(d, (1952, 112), "60", 130, WHITE, anchor="ma")
    txt(d, (1952, 242), "follow: ON +3", 36, GREEN, anchor="ma")
    for box, s in ((STEER_PILL, "STEERING ON"), (FOLLOW_PILL, "FOLLOWING ON")):
        x, y, w, h = box
        rr(d, [x, y, x + w, y + h], 44, fill=(16, 60, 42, 235), outline=GREEN, width=4)
        txt(d, (x + w / 2, y + h / 2), s, 38, GREEN, anchor="mm")
    # speed digits with dark edge, no box, above horizon
    for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4)):
        txt(d, (1080 + ox, 152 + oy), "58", 230, (5, 8, 10), anchor="mm")
    txt(d, (1080, 152), "58", 230, WHITE, anchor="mm")
    txt(d, (1080, 292), "mph", 54, WHITE, bold=False, anchor="mm")

def lead_chip(d, night):
    x, y, w, h = LEAD_CHIP
    rr(d, [x, y, x + w, y + h], 48, fill=(18, 24, 30, 232), outline=(255, 255, 255, 90), width=3)
    txt(d, (x + w / 2, y + h / 2), "Car ahead  3.0 s  ·  57 mph", 44, WHITE, anchor="mm")

def driving_B(night=False, more=False, dm_on=True):
    img = road(W, H, night)
    d = ImageDraw.Draw(img, "RGBA")
    top_cluster(d, night)
    L = [(RAIL_L, CARD_Y[0], RAIL_W, CARD_H), (RAIL_L, CARD_Y[1], RAIL_W, CARD_H)]
    R = [(RAIL_R, CARD_Y[0], RAIL_W, CARD_H), (RAIL_R, CARD_Y[1], RAIL_W, CARD_H)]
    if not more:
        toggle_card(d, L[0], "Driver monitoring", dm_on, night)
        panel(d, L[1], night); label(d, L[1], "Lane position")
        stepper(d, L[1], "Center", night, vsize=52)
        # lane bar under value would crowd; marker row inside value area omitted in picture
        panel(d, R[0], night); label(d, R[0], "Following distance")
        stepper(d, R[0], "3.0 s", night)
        panel(d, R[1], night); label(d, R[1], "Acceleration")
        segments(d, R[1], ("Gentle", "Standard", "Quick"), 1, night)
        big_button(d, (RAIL_L, BTN_Y, RAIL_W, BTN_H), "MORE", "offset · steering · dimming", night)
        big_button(d, (RAIL_R, BTN_Y, RAIL_W, BTN_H), "TUNE", "standard", night)
    else:
        panel(d, L[0], night); label(d, L[0], "Limit offset")
        stepper(d, L[0], "+3 mph", night, vsize=48)
        toggle_card(d, L[1], "Steering stays on braking", True, night)
        toggle_card(d, R[0], "Lane change on signal", False, night, tag="warning first")
        panel(d, R[1], night); label(d, R[1], "Screen dimming")
        segments(d, R[1], ("Stock", "Dimmer", "Dimmest"), 0, night)
        big_button(d, (RAIL_L, BTN_Y, RAIL_W, BTN_H), "BACK", "monitoring · lane · gap", night)
        big_button(d, (RAIL_R, BTN_Y, RAIL_W, BTN_H), "Save last minute", "for a report", night)
    lead_chip(d, night)
    # engagement border
    d.rounded_rectangle([15, 15, W - 15, H - 15], 60, outline=(22, 127, 64), width=30)
    return img

# ---------- SVG twin (same geometry/words) ----------
def esc(s): return html.escape(s)
class S:
    def __init__(s, night):
        s.night = night
        s.p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">']
    def rect(s, box, fill, rx=0, op=None, stroke=None, sw=3):
        x, y, w, h = box
        o = f' fill-opacity="{op}"' if op else ''
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
        s.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{o}{st}/>')
    def poly(s, pts, fill, op=None):
        o = f' fill-opacity="{op}"' if op else ''
        s.p.append(f'<polygon points="{" ".join(f"{x},{y}" for x,y in pts)}" fill="{fill}"{o}/>')
    def circ(s, cx, cy, r, fill):
        s.p.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>')
    def text(s, x, y, t, size, fill="#fff", bold=True, anchor="middle"):
        s.p.append(f'<text x="{x}" y="{y}" font-family="Inter,DejaVu Sans,sans-serif" font-size="{size}" '
                   f'font-weight="{"700" if bold else "400"}" fill="{fill}" text-anchor="{anchor}">{esc(t)}</text>')
    def save(s, name):
        s.p.append('</svg>')
        open(os.path.join(OUT, name), 'w').write("\n".join(s.p)); print(name, W, H)

G, SUBH, LINEH, AMBH, REDH = "#40e096", "#b2c0ca", "#465664", "#ffb040", "#ff5454"
def svg_road(s):
    hz, cx = int(H * 0.42), W // 2
    s.rect((0, 0, W, hz), "#18202e" if s.night else "#7fb2d9")
    s.rect((0, hz, W, H - hz), "#101612" if s.night else "#5c804a")
    s.poly([(cx - W*0.055, hz), (cx + W*0.055, hz), (cx + W*0.46, H), (cx - W*0.46, H)],
           "#26282e" if s.night else "#46484e")
    s.poly([(cx - W*0.02, hz), (cx + W*0.02, hz), (cx + W*0.22, H), (cx - W*0.22, H)], "#46dc96", op=0.45)
    cw, ch = W*0.115, H*0.20; x0, y1 = cx - cw/2, hz + H*0.155
    s.rect((x0, y1 - ch*0.68, cw, ch*0.68), "#343a46", rx=int(cw*0.1))
    s.rect((x0 + cw*0.14, y1 - ch, cw*0.72, ch*0.45), "#343a46", rx=int(cw*0.09))
    s.rect((x0 + cw*0.2, y1 - ch*0.92, cw*0.6, ch*0.26), "#78a0be", rx=8)

def svg_panel(s, box, stroke=LINEH, sw=3):
    s.rect(box, "#12181e", rx=36, op=0.93 if s.night else 0.85, stroke=stroke, sw=sw)
def svg_label(s, box, t):
    size = 38
    while len(t) * size * 0.58 > box[2] - 56 and size > 28:
        size -= 2
    s.text(box[0] + 28, box[1] + 42, t, size, SUBH, anchor="start")
def svg_stepper(s, box, value, vsize=64):
    x, y, w, h = box; by = y + 56
    for bx, glyph in ((x + 16, "−"), (x + w - 148, "+")):
        s.rect((bx, by, 132, 160), "#2c3844", rx=28, stroke=LINEH)
        s.text(bx + 66, by + 108, glyph, 84)
    s.text(x + w/2, by + 102, value, vsize)
def svg_segments(s, box, names, sel):
    x, y, w, h = box; by = y + 56
    for i, name in enumerate(names):
        bx = x + 16 + i * 172
        s.rect((bx, by, 152, 160), "#103c2a" if i == sel else "#2c3844", rx=28,
               stroke=G if i == sel else LINEH, sw=5 if i == sel else 3)
        s.text(bx + 76, by + 92, name, 28, G if i == sel else "#fff")
def svg_toggle(s, box, title, on, tag=None):
    dm = title.startswith("Driver")
    svg_panel(s, box, stroke=G if on else REDH if dm else LINEH,
              sw=5 if (on or dm) else 3)
    svg_label(s, box, title)
    if tag: s.text(box[0] + box[2] - 28, box[1] + box[3] - 14, tag, 34, AMBH, anchor="end")
    s.text(box[0] + 36, box[1] + 164, "ON" if on else "OFF", 92, G if on else REDH if dm else SUBH, anchor="start")
    sx, sy = box[0] + box[2] - 236, box[1] + 84
    s.rect((sx, sy, 200, 96), "#127850" if on else "#5a1818" if dm else "#38424c", rx=48, stroke=G if on else REDH if dm else LINEH, sw=4)
    s.circ(sx + 152 if on else sx + 48, sy + 48, 36, "#fff")
def svg_button(s, box, title, sub):
    svg_panel(s, box, stroke="#fff", sw=4)
    size = 56
    while len(title) * size * 0.58 > box[2] - 48 and size > 36:
        size -= 4
    s.text(box[0] + box[2]/2, box[1] + 82, title, size)
    s.text(box[0] + box[2]/2, box[1] + 132, sub, 34, SUBH, bold=False)

def driving_B_svg(night=False, more=False, dm_on=True):
    s = S(night); svg_road(s)
    svg_panel(s, MAX_C, stroke=G, sw=5)
    s.text(208, 106, "MAX", 44, G); s.text(208, 226, "65", 130)
    s.text(208, 274, "your limit", 36, SUBH, bold=False)
    svg_panel(s, LIMIT_C, stroke=G, sw=5)
    s.text(1952, 106, "LIMIT", 44, G); s.text(1952, 226, "60", 130)
    s.text(1952, 274, "follow: ON +3", 36, G)
    for box, t in ((STEER_PILL, "STEERING ON"), (FOLLOW_PILL, "FOLLOWING ON")):
        s.rect(box, "#103c2a", rx=44, op=0.92, stroke=G, sw=4)
        s.text(box[0] + box[2]/2, box[1] + 58, t, 38, G)
    for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4)):
        s.text(1080 + ox, 230 + oy, "58", 230, "#05080a")
    s.text(1080, 230, "58", 230)
    s.text(1080, 318, "mph", 54, bold=False)
    L = [(RAIL_L, CARD_Y[0], RAIL_W, CARD_H), (RAIL_L, CARD_Y[1], RAIL_W, CARD_H)]
    R = [(RAIL_R, CARD_Y[0], RAIL_W, CARD_H), (RAIL_R, CARD_Y[1], RAIL_W, CARD_H)]
    if not more:
        svg_toggle(s, L[0], "Driver monitoring", dm_on)
        svg_panel(s, L[1]); svg_label(s, L[1], "Lane position"); svg_stepper(s, L[1], "Center", 52)
        svg_panel(s, R[0]); svg_label(s, R[0], "Following distance"); svg_stepper(s, R[0], "3.0 s")
        svg_panel(s, R[1]); svg_label(s, R[1], "Acceleration")
        svg_segments(s, R[1], ("Gentle", "Standard", "Quick"), 1)
        svg_button(s, (RAIL_L, BTN_Y, RAIL_W, BTN_H), "MORE", "offset · steering · dimming")
        svg_button(s, (RAIL_R, BTN_Y, RAIL_W, BTN_H), "TUNE", "standard")
    else:
        svg_panel(s, L[0]); svg_label(s, L[0], "Limit offset"); svg_stepper(s, L[0], "+3 mph", 48)
        svg_toggle(s, L[1], "Steering stays on braking", True)
        svg_toggle(s, R[0], "Lane change on signal", False, tag="warning first")
        svg_panel(s, R[1]); svg_label(s, R[1], "Screen dimming")
        svg_segments(s, R[1], ("Stock", "Dimmer", "Dimmest"), 0)
        svg_button(s, (RAIL_L, BTN_Y, RAIL_W, BTN_H), "BACK", "monitoring · lane · gap")
        svg_button(s, (RAIL_R, BTN_Y, RAIL_W, BTN_H), "Save last minute", "for a report")
    x, y, w, h = LEAD_CHIP
    s.rect(LEAD_CHIP, "#12181e", rx=48, op=0.91, stroke="#5a646e")
    s.text(x + w/2, y + 62, "Car ahead  3.0 s  ·  57 mph", 44)
    s.rect((15, 15, W - 30, H - 30), "none", rx=60, stroke="#167f40", sw=30)
    return s

if __name__ == "__main__":
    for night, more, dm_on, name in (
        (False, False, True, "after-3x-driving-B-quick-day"),
        (True, False, False, "after-3x-driving-B-quick-night"),   # DM OFF shown: must stand out
        (False, True, True, "after-3x-driving-B-more-day"),
        (True, True, True, "after-3x-driving-B-more-night"),
    ):
        img = driving_B(night, more, dm_on)
        img.convert("RGB").save(os.path.join(OUT, name + ".png")); print(name + ".png", img.size)
        driving_B_svg(night, more, dm_on).save(name + ".svg")
