#!/usr/bin/env python3
"""Before/after UI pictures at real panel sizes. Before = recreation from code values.
After = proposed design. Font here is DejaVu Sans (proxy); device uses Inter."""
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import os, math
OUT = os.path.expanduser("~/workspace/ui-design/pictures")
os.makedirs(OUT, exist_ok=True)
B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def F(s, bold=True): return ImageFont.truetype(B if bold else R, int(s))
def txt(d, xy, s, size, fill, bold=True, anchor="la"):
    d.text(xy, s, font=F(size, bold), fill=fill, anchor=anchor)
def tw(d, s, size, bold=True): return d.textlength(s, font=F(size, bold))
def rr(d, box, rad, fill=None, outline=None, width=1):
    d.rounded_rectangle(box, rad, fill=fill, outline=outline, width=width)
def save(img, name):
    img.convert("RGB").save(os.path.join(OUT, name)); print(name, img.size)

# ---------- synthetic road scene (original drawing) ----------
def road(w, h, night=False, lead=True, path=True):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img, "RGBA")
    horizon = int(h*0.42)
    sky_top = (8,12,26) if night else (96,150,205)
    sky_bot = (24,32,52) if night else (196,220,238)
    for y in range(horizon):
        t = y/max(horizon,1)
        d.line([(0,y),(w,y)], fill=tuple(int(sky_top[i]+(sky_bot[i]-sky_top[i])*t) for i in range(3)))
    ground = (16,22,18) if night else (92,128,74)
    d.rectangle([0,horizon,w,h], fill=ground)
    # distant hills
    d.polygon([(0,horizon),(w*0.25,horizon-h*0.10),(w*0.5,horizon),(w*0.78,horizon-h*0.13),(w,horizon)],
              fill=(20,30,34) if night else (110,140,120))
    cx = w//2
    road_col = (38,40,46) if night else (70,72,78)
    d.polygon([(cx-w*0.055,horizon),(cx+w*0.055,horizon),(cx+w*0.46,h),(cx-w*0.46,h)], fill=road_col)
    # lane edges + dashes
    for sgn in (-1,1):
        d.line([(cx+sgn*w*0.055,horizon),(cx+sgn*w*0.46,h)], fill=(235,235,225), width=max(2,int(w*0.004)))
    for i in range(7):
        t0, t1 = i/7, i/7+0.055
        y0 = horizon+(h-horizon)*t0**1.7; y1 = horizon+(h-horizon)*t1**1.7
        wd = max(2,int(w*0.006*(0.3+t0)))
        d.line([(cx,y0),(cx,y1)], fill=(240,240,230), width=wd)
    if path:  # planned path ribbon
        pts_l, pts_r = [], []
        for i in range(21):
            t = i/20; y = horizon+(h-horizon)*t**1.6
            half = w*(0.018+0.20*t**1.6)
            pts_l.append((cx-half,y)); pts_r.append((cx+half,y))
        d.polygon(pts_l+pts_r[::-1], fill=(70,220,150,105) if not night else (60,200,140,120))
    if lead:  # car ahead silhouette
        cw, ch = w*0.115, h*0.20
        x0, y1 = cx-cw/2, horizon+h*0.155
        y0 = y1-ch
        body = (28,30,38) if night else (52,58,70)
        rr(d,[x0,y0+ch*0.32,x0+cw,y1],int(cw*0.10),fill=body)
        rr(d,[x0+cw*0.14,y0,x0+cw*0.86,y0+ch*0.45],int(cw*0.09),fill=body)
        rr(d,[x0+cw*0.20,y0+ch*0.08,x0+cw*0.80,y0+ch*0.34],int(cw*0.05),
           fill=(120,160,190) if not night else (60,80,110))
        for sgn in (0.08,0.82):
            rr(d,[x0+cw*sgn,y1-ch*0.22,x0+cw*(sgn+0.10),y1-ch*0.10],4,fill=(255,70,60))
        d.rectangle([x0+cw*0.38,y1-ch*0.20,x0+cw*0.62,y1-ch*0.08],fill=(225,228,232))
    if night:  # headlight pool
        glow = Image.new("L",(w,h),0); gd=ImageDraw.Draw(glow)
        gd.polygon([(cx-w*0.05,horizon),(cx+w*0.05,horizon),(cx+w*0.34,h),(cx-w*0.34,h)],fill=70)
        glow = glow.filter(ImageFilter.GaussianBlur(w*0.03))
        img = Image.composite(Image.new("RGB",(w,h),(255,244,200)), img, glow.point(lambda v:int(v*0.35)))
    return img

W,H = 2160,1080
MW,MH = 536,240
WHITE=(255,255,255); ENG=(128,216,166); GREY=(166,166,166); DGREY=(114,114,114)

# ---------- BEFORE 3X driving (hud_renderer.py values) ----------
def before_3x_driving(night=False):
    img = road(W,H,night); d = ImageDraw.Draw(img,"RGBA")
    for y in range(300):  # header gradient 114->0
        d.line([(0,y),(W,y)], fill=(0,0,0,int(114*(1-y/300))))
    # MAX box x=60 y=45 172x204, black a=166, border white a=75 w=6
    rr(d,[60,45,232,249],60,fill=(0,0,0,166),outline=(255,255,255,75),width=6)
    txt(d,(146,72),"MAX",40,ENG,anchor="ma")
    txt(d,(146,122),"65",90,WHITE,anchor="ma")
    # LIMIT box under it (speed_limit.py: y=45+204+24, same size)
    rr(d,[60,273,232,477],60,fill=(0,0,0,166),outline=ENG,width=6)
    txt(d,(146,287),"LIMIT",36,ENG,anchor="ma")
    txt(d,(146,323),"60",80,WHITE,anchor="ma")
    txt(d,(146,415),"FOLLOW",30,ENG,anchor="ma")
    # current speed 176px centered y~180, unit 66 y~290
    txt(d,(W//2,180),"58",176,WHITE,anchor="mm")
    txt(d,(W//2,290),"mph",66,(255,255,255,200),bold=False,anchor="mm")
    return img

def before_mici_driving():
    img = road(MW,MH,False); d = ImageDraw.Draw(img,"RGBA")
    txt(d,(MW//2,58),"58",64,WHITE,anchor="mm")
    txt(d,(MW//2,104),"mph",24,(255,255,255,200),bold=False,anchor="mm")
    rr(d,[14,14,86,78],14,fill=(0,0,0,166),outline=(255,255,255,75),width=3)
    txt(d,(50,20),"MAX",16,ENG,anchor="ma"); txt(d,(50,38),"65",30,WHITE,anchor="ma")
    return img

# ---------- design tokens ----------
INK=(10,14,18); PANEL=(18,24,30,232); PANEL_N=(10,13,18,238)
GREEN=(64,224,150); GREEN_D=(18,120,80); AMBER=(255,176,64); RED=(255,84,84)
BLUE=(110,190,255); SUB=(178,192,202); FAINT=(130,146,158); CARD=(30,39,48,255); LINE=(70,86,100)

def scrim_top(d,w,h,alpha=205):
    for y in range(h):
        d.line([(0,y),(w,y)], fill=(6,10,14,int(alpha*(1-y/h))))
def pill(d,box,fill,outline=None,width=3):
    rr(d,box,(box[3]-box[1])//2,fill=fill,outline=outline,width=width)
def wheel_icon(d,cx,cy,r,color,width=10):
    d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=color,width=width)
    d.line([(cx-r,cy),(cx+r,cy)],fill=color,width=width)
    d.line([(cx,cy),(cx,cy+r)],fill=color,width=width)
    d.ellipse([cx-r*0.22,cy-r*0.22,cx+r*0.22,cy+r*0.22],fill=color)

def lead_chip(d,cx,y,scale=1.0,night=False):
    s=scale; label="Car ahead  2.1 s  ·  57 mph"; fs=int(44*s)
    w,h=int(tw(d,label,fs)+150*s),int(96*s)
    pill(d,[cx-w//2,y,cx+w//2,y+h],PANEL_N if night else PANEL,outline=(255,255,255,90),width=max(2,int(3*s)))
    # mini car glyph: body + cabin + dark windows/wheels, clear gap before text
    gx=cx-w//2+int(58*s); gy=y+h//2
    rr(d,[gx-int(36*s),gy-int(12*s),gx+int(36*s),gy+int(20*s)],int(10*s),fill=WHITE)
    rr(d,[gx-int(22*s),gy-int(30*s),gx+int(22*s),gy-int(8*s)],int(8*s),fill=WHITE)
    rr(d,[gx-int(15*s),gy-int(24*s),gx+int(15*s),gy-int(12*s)],int(5*s),fill=(24,32,40))
    for wx in (-22,22):
        d.ellipse([gx+int((wx-8)*s),gy+int(10*s),gx+int((wx+8)*s),gy+int(26*s)],fill=(24,32,40))
    txt(d,(cx+int(58*s),y+h//2),label,fs,WHITE,anchor="mm")

# AFTER driving A: calm cluster
def after_3x_driving_A(night=False,chip=True):
    img=road(W,H,night); d=ImageDraw.Draw(img,"RGBA")
    scrim_top(d,W,340,215 if not night else 190)
    # engagement pill top center-left of speed? speed center, pill above-left
    pill(d,[W//2-520,52,W//2-40,140],(16,60,42,235),outline=GREEN,width=4)
    wheel_icon(d,W//2-452,96,30,GREEN,9)
    txt(d,(W//2-400,96),"STEERING ON",40,GREEN,anchor="lm")
    pill(d,[W//2+40,52,W//2+520,140],(16,60,42,235),outline=GREEN,width=4)
    txt(d,(W//2+280,96),"FOLLOWING ON",40,GREEN,anchor="mm")
    rr(d,[W//2-290,176,W//2+390,430],52,fill=(8,12,16,140))
    txt(d,(W//2,300),"58",230,WHITE,anchor="mm")
    txt(d,(W//2+205,330),"mph",64,WHITE,bold=False,anchor="lm")
    # MAX left card
    rr(d,[56,180,392,470],44,fill=PANEL,outline=GREEN,width=6)
    txt(d,(224,214),"MAX",46,GREEN,anchor="ma")
    txt(d,(224,262),"65",150,WHITE,anchor="ma")
    txt(d,(224,406),"your limit",38,SUB,bold=False,anchor="ma")
    # LIMIT button right, sign-like, one tap
    rr(d,[W-392,180,W-56,470],44,fill=PANEL,outline=(255,255,255,110),width=5)
    rr(d,[W-330,206,W-118,392],26,fill=WHITE)
    txt(d,(W-224,222),"LIMIT",40,(20,20,20),anchor="ma")
    txt(d,(W-224,268),"60",104,(20,20,20),anchor="ma")
    txt(d,(W-224,402),"follow limit: ON",33,GREEN,anchor="ma")
    if chip: lead_chip(d,W//2,H-150,1.0,night)
    return img

# AFTER driving B: edge rails
def after_3x_driving_B(night=False):
    img=road(W,H,night); d=ImageDraw.Draw(img,"RGBA")
    d.rectangle([0,0,470,H],fill=(8,12,16,215))
    d.rectangle([W-470,0,W,H],fill=(8,12,16,215))
    txt(d,(235,90),"58",220,WHITE,anchor="ma")
    txt(d,(235,330),"mph",58,SUB,bold=False,anchor="ma")
    rr(d,[70,470,400,720],40,fill=CARD,outline=GREEN,width=6)
    txt(d,(235,500),"MAX",44,GREEN,anchor="ma"); txt(d,(235,548),"65",130,WHITE,anchor="ma")
    pill(d,[40,790,430,890],(16,60,42,255),outline=GREEN,width=4)
    wheel_icon(d,92,840,30,GREEN,9); txt(d,(140,840),"STEERING ON",37,GREEN,anchor="lm")
    rr(d,[W-400,90,W-70,420],40,fill=CARD,outline=(255,255,255,110),width=5)
    rr(d,[W-340,120,W-130,310],24,fill=WHITE)
    txt(d,(W-235,136),"LIMIT",38,(20,20,20),anchor="ma"); txt(d,(W-235,180),"60",96,(20,20,20),anchor="ma")
    txt(d,(W-235,332),"tap: follow  ON",34,GREEN,anchor="ma")
    txt(d,(W-235,520),"Car ahead",46,WHITE,anchor="ma")
    txt(d,(W-235,580),"2.1 s",96,WHITE,anchor="ma")
    txt(d,(W-235,690),"57 mph",48,SUB,anchor="ma")
    pill(d,[W-410,790,W-60,890],(16,60,42,255),outline=GREEN,width=4)
    txt(d,(W-235,840),"FOLLOWING ON",38,GREEN,anchor="mm")
    return img

def after_mici_driving(night=False,rail=False,chip=True):
    img=road(MW,MH,night); d=ImageDraw.Draw(img,"RGBA")
    if not rail:
        scrim_top(d,MW,120,215)
        pill(d,[14,10,212,54],(16,60,42,240),outline=GREEN,width=3)
        wheel_icon(d,40,32,15,GREEN,5); txt(d,(64,32),"STEER ON",23,GREEN,anchor="lm")
        pill(d,[MW-206,10,MW-14,54],(16,60,42,240),outline=GREEN,width=3)
        txt(d,(MW-110,32),"FOLLOW ON",24,GREEN,anchor="mm")
        rr(d,[MW//2-84,58,MW//2+150,152],26,fill=(8,12,16,165))
        txt(d,(MW//2-6,104),"58",80,WHITE,anchor="mm")
        txt(d,(MW//2+66,126),"mph",28,WHITE,anchor="lm")
        rr(d,[14,66,118,150],18,fill=PANEL,outline=GREEN,width=4)
        txt(d,(66,74),"MAX",22,GREEN,anchor="ma"); txt(d,(66,98),"65",48,WHITE,anchor="ma")
        rr(d,[MW-118,66,MW-14,150],18,fill=PANEL,outline=(255,255,255,110),width=3)
        txt(d,(MW-66,74),"LIMIT",22,WHITE,anchor="ma"); txt(d,(MW-66,98),"60",48,WHITE,anchor="ma")
        if chip: lead_chip(d,MW//2,MH-58,0.52,night)
    else:
        d.rectangle([0,0,150,MH],fill=(8,12,16,220)); d.rectangle([MW-150,0,MW,MH],fill=(8,12,16,220))
        txt(d,(75,26),"58",84,WHITE,anchor="ma"); txt(d,(75,118),"mph",26,SUB,bold=False,anchor="ma")
        txt(d,(75,162),"MAX 65",30,GREEN,anchor="ma")
        txt(d,(MW-75,34),"LIMIT",24,WHITE,anchor="ma"); txt(d,(MW-75,62),"60",64,WHITE,anchor="ma")
        txt(d,(MW-75,150),"2.1 s",40,WHITE,anchor="ma"); txt(d,(MW-75,196),"ahead",24,SUB,anchor="ma")
        wheel_icon(d,MW//2,32,19,GREEN,6); txt(d,(MW//2,58),"ON",20,GREEN,anchor="ma")
    return img

# regen banner after (see-through, bottom, road visible above)
def after_regen(mici=False):
    if mici:
        img=after_mici_driving(False,chip=False); d=ImageDraw.Draw(img,"RGBA")
        d.rectangle([0,MH-92,MW,MH],fill=(190,24,36,150))
        d.rectangle([0,MH-92,MW,MH-86],fill=RED)
        txt(d,(MW//2,MH-62),"BRAKE NOW",44,WHITE,anchor="mm")
        txt(d,(MW//2,MH-22),"Regen won't stop in time",24,WHITE,bold=False,anchor="mm")
        return img
    img=after_3x_driving_A(False,chip=False); d=ImageDraw.Draw(img,"RGBA")
    d.rectangle([0,H-360,W,H],fill=(190,24,36,138))
    d.rectangle([0,H-360,W,H-348],fill=RED)
    txt(d,(W//2,H-268),"BRAKE NOW",150,WHITE,anchor="mm")
    txt(d,(W//2,H-170),"Regen alone won't stop in time — you brake",58,WHITE,bold=False,anchor="mm")
    return img

def before_regen():
    img=before_3x_driving(False); d=ImageDraw.Draw(img,"RGBA")
    # alert_renderer: BANNER_HEIGHT 440, color #C92231 a=0x99, font big 130
    d.rectangle([0,H-440,W,H],fill=(201,34,49,153))
    txt(d,(W//2,H-300),"BRAKE NOW",130,WHITE,anchor="mm")
    txt(d,(W//2,H-160),"Regen only — brake to stop",66,WHITE,bold=False,anchor="mm")
    return img

# ---------- settings ----------
GROUPS=[("Driving","Steering, following, speed"),("Safety","Warnings, driver watch"),
        ("Screen & sound","Brightness, chimes"),("Car setup","Pedal, radar, EPAS"),
        ("Software","Updates, version"),("Developer","Tests, logs, tuning")]
OPTS=[("Follow the car in front","Slows with cruise taps + regen. Never brakes.",True),
      ("Following gap","How much space to leave. 1.5 s now.",None),
      ("Lane position","Ride left / center / right in the lane.",None),
      ("Speed limit assist","Follow the road limit, never above your MAX.",True),
      ("Curve speed","Slow for sharp curves ahead. Experimental.",False)]

def toggle(d,x,y,on,s=1.0):
    w,h=int(150*s),int(68*s)
    pill(d,[x,y,x+w,y+h],GREEN_D if on else (70,80,90),outline=GREEN if on else LINE,width=max(2,int(3*s)))
    cx=x+w-int(36*s) if on else x+int(36*s)
    d.ellipse([cx-int(26*s),y+int(8*s),cx+int(26*s),y+h-int(8*s)],fill=WHITE)
    txt(d,(x+int(34*s) if on else x+w-int(34*s),y+h//2),"ON" if on else "OFF",int(30*s),WHITE,anchor="mm")

def before_settings():
    img=Image.new("RGB",(W,H),(41,41,41)); d=ImageDraw.Draw(img,"RGBA")
    d.rectangle([0,0,500,H],fill=(0,0,0))
    for i,name in enumerate(["Device","Network","Preferences","Software","Steering","Data","Developer"]):
        y=60+i*110
        if name=="Steering": d.rectangle([0,y-14,500,y+92],fill=(41,41,41))
        txt(d,(60,y),name,54,WHITE if name=="Steering" else (128,128,128),bold=False,anchor="la")
    txt(d,(W-84,60),"×",90,GREY,anchor="mm")
    rows=["Follow the car in front","Following gap","Lane position","Speed limit assist",
          "Curve speed (experimental)","Driver Monitoring (testing off switch)","Rainbow driving path"]
    for i,r in enumerate(rows):
        y=90+i*138
        txt(d,(600,y),r,52,WHITE,bold=False,anchor="la")
        toggle(d,W-300,y-6,i%2==0,0.9)
        d.line([(600,y+92),(W-120,y+92)],fill=(70,70,70),width=2)
    return img

def after_settings_A():
    img=Image.new("RGB",(W,H),INK); d=ImageDraw.Draw(img,"RGBA")
    txt(d,(64,48),"Settings",76,WHITE,anchor="la")
    rr(d,[760,44,W-64,150],53,fill=CARD,outline=LINE,width=3)
    d.ellipse([806,74,846,114],outline=SUB,width=6); d.line([(838,106),(866,134)],fill=SUB,width=7)
    txt(d,(896,97),"Search settings — parked only",44,FAINT,bold=False,anchor="lm")
    # group rail
    for i,(g,sub) in enumerate(GROUPS):
        y=196+i*142
        sel = i==0
        rr(d,[48,y,560,y+124],32,fill=(22,52,40) if sel else CARD,outline=GREEN if sel else LINE,width=4 if sel else 2)
        txt(d,(92,y+16),g,50,GREEN if sel else WHITE,anchor="la")
        txt(d,(92,y+74),sub,34,SUB,bold=False,anchor="la")
    txt(d,(640,196),"Driving",62,WHITE,anchor="la")
    txt(d,(640,268),"Changes apply right away. Warnings ask first.",38,SUB,bold=False,anchor="la")
    for i,(t,sub,on) in enumerate(OPTS):
        y=340+i*146
        rr(d,[640,y,W-56,y+128],30,fill=CARD,outline=LINE,width=2)
        txt(d,(692,y+18),t,50,WHITE,anchor="la")
        txt(d,(692,y+76),sub,36,SUB,bold=False,anchor="la")
        if on is None: txt(d,(W-150,y+64),"›",76,SUB,anchor="mm")
        else: toggle(d,W-300,y+30,on,1.15)
    return img

def after_settings_B():
    img=Image.new("RGB",(W,H),INK); d=ImageDraw.Draw(img,"RGBA")
    txt(d,(64,44),"Settings",72,WHITE,anchor="la")
    rr(d,[640,40,W-64,142],51,fill=CARD,outline=LINE,width=3)
    txt(d,(700,91),"Search settings — parked only",42,FAINT,bold=False,anchor="lm")
    x=64
    for i,(g,_) in enumerate(GROUPS):
        wdt=int(tw(d,g,42))+72
        pill(d,[x,178,x+wdt,268],(22,52,40) if i==0 else CARD,outline=GREEN if i==0 else LINE,width=4 if i==0 else 2)
        txt(d,(x+wdt//2,223),g,42,GREEN if i==0 else WHITE,anchor="mm"); x+=wdt+24
    # two-column cards
    short={"Follow the car in front":"Slows with cruise taps + regen.",
           "Speed limit assist":"Follow the limit, never above your MAX.",
           "Steering stays on":"Keep steering when you brake."}
    for i,(t,sub,on) in enumerate(OPTS+[("Steering stays on","Keep steering when you brake. Experimental.",False)]):
        sub=short.get(t,sub)
        cx=64+(i%2)*1036; cy=320+(i//2)*248
        rr(d,[cx,cy,cx+980,cy+216],32,fill=CARD,outline=LINE,width=2)
        txt(d,(cx+44,cy+30),t,48,WHITE,anchor="la")
        txt(d,(cx+44,cy+96),sub,35,SUB,bold=False,anchor="la")
        if on is None: txt(d,(cx+900,cy+150),"›",72,SUB,anchor="mm")
        else: toggle(d,cx+790,cy+128,on,1.1)
    return img

def after_mici_settings():
    img=Image.new("RGB",(MW,MH),INK); d=ImageDraw.Draw(img,"RGBA")
    txt(d,(18,12),"Settings",34,WHITE,anchor="la")
    rr(d,[210,10,MW-14,58],24,fill=CARD,outline=LINE,width=2)
    txt(d,(236,34),"Search — parked",24,FAINT,bold=False,anchor="lm")
    for i,(g,sub) in enumerate(GROUPS[:3]):
        y=72+i*56
        rr(d,[14,y,MW-14,y+48],16,fill=(22,52,40) if i==0 else CARD,outline=GREEN if i==0 else LINE,width=3 if i==0 else 2)
        txt(d,(34,y+24),g,28,GREEN if i==0 else WHITE,anchor="lm")
        txt(d,(MW-60,y+24),"›",36,SUB,anchor="mm")
    return img

def before_mici_settings():
    img=Image.new("RGB",(MW,MH),(20,20,20)); d=ImageDraw.Draw(img,"RGBA")
    rows=["driving","safety","screen","developer"]
    for i,r in enumerate(rows):
        y=16+i*56; txt(d,(24,y),r,30,WHITE,bold=False,anchor="la")
        txt(d,(MW-40,y+16),"›",36,GREY,anchor="mm")
    return img

# option page + warning accept
def after_option(mici=False):
    if mici:
        img=Image.new("RGB",(MW,MH),INK); d=ImageDraw.Draw(img,"RGBA")
        txt(d,(18,14),"Curve speed",32,WHITE,anchor="la")
        txt(d,(18,58),"Slows for sharp curves. Regen only —",24,SUB,bold=False,anchor="la")
        txt(d,(18,90),"it cannot brake. You still brake.",24,SUB,bold=False,anchor="la")
        rr(d,[14,132,258,216],20,fill=CARD,outline=LINE,width=2); txt(d,(136,174),"Keep it off",28,WHITE,anchor="mm")
        rr(d,[278,132,MW-14,216],20,fill=(120,60,16),outline=AMBER,width=3); txt(d,((278+MW-14)//2,174),"Turn on",28,WHITE,anchor="mm")
        return img
    img=Image.new("RGB",(W,H),INK); d=ImageDraw.Draw(img,"RGBA")
    txt(d,(96,70),"‹  Driving",46,SUB,anchor="la")
    txt(d,(96,150),"Curve speed",92,WHITE,anchor="la")
    pill(d,[900,168,1300,244],(70,48,14),outline=AMBER,width=3)
    txt(d,(1100,206),"EXPERIMENTAL",38,AMBER,anchor="mm")
    lines=["Slows down for sharp curves ahead, using cruise taps and regen only.",
           "It cannot use the brakes, so it cannot promise any curve speed.",
           "You still brake whenever the curve needs it. Following and steering",
           "keep working the same; turn this off any time, it applies right away."]
    for i,l in enumerate(lines): txt(d,(96,300+i*64),l,46,SUB,bold=False,anchor="la")
    rr(d,[96,586,W-96,824],36,fill=(52,36,14),outline=AMBER,width=4)
    txt(d,(150,624),"⚠  Before you turn it on",52,AMBER,anchor="la")
    txt(d,(150,694),"Not tested on every road. First drives: daylight, foot ready,",44,WHITE,bold=False,anchor="la")
    txt(d,(150,748),"and cancel with the stalk if it slows too late or too much.",44,WHITE,bold=False,anchor="la")
    rr(d,[96,856,1010,1000],40,fill=CARD,outline=LINE,width=3)
    txt(d,(553,928),"Keep it off",54,WHITE,anchor="mm")
    rr(d,[1060,856,W-96,1000],40,fill=(140,74,18),outline=AMBER,width=4)
    txt(d,((1060+W-96)//2,928),"I understand — turn on",54,WHITE,anchor="mm")
    return img

# live tuning 3X
def after_live_tuning():
    img=road(W,H,False); d=ImageDraw.Draw(img,"RGBA")
    scrim_top(d,W,300,200)
    txt(d,(W//2,215),"58",150,WHITE,anchor="mm")
    pill(d,[W//2-430,28,W//2+430,108],PANEL,outline=AMBER,width=4)
    txt(d,(W//2,68),"LIVE TUNING — passenger only",38,AMBER,anchor="mm")
    # bottom sheet, road visible above
    rr(d,[120,H-430,W-120,H-40],44,fill=(14,20,26,242),outline=LINE,width=3)
    items=[("Following gap","1.5 s"),("Lane position","20 cm left"),("Slowing","Standard")]
    for i,(t,v) in enumerate(items):
        cx=300+i*620
        txt(d,(cx+190,H-400),t,42,SUB,anchor="ma") #,SUB,anchor="la")
        txt(d,(cx+190,H-300),v,64,WHITE,anchor="ma")
        for sgn,sym in ((-1,"−"),(1,"+")):
            bx=cx+190+sgn*235
            d.ellipse([bx-64,H-364,bx+64,H-236],fill=CARD,outline=LINE,width=3)
            txt(d,(bx,H-300),sym,84,WHITE,anchor="mm")
    txt(d,(W//2,H-128),"One tap changes one step · applies now · Done saves nothing extra — values are already saved",38,SUB,bold=False,anchor="mm")
    pill(d,[W-520,H-116,W-180,H-56],GREEN_D,outline=GREEN,width=3)
    txt(d,(W-350,H-86),"Done",42,WHITE,anchor="mm")
    return img

# setup / updates / why won't engage
def after_setup():
    img=Image.new("RGB",(W,H),INK); d=ImageDraw.Draw(img,"RGBA")
    txt(d,(W//2,110),"Welcome — 3 quick checks",84,WHITE,anchor="ma")
    steps=[("1","Your car","2013 Model S, before\nAutopilot. Steering help\nonly until following is on."),
           ("2","Parked checks","Stalk cancel, firm\nsteering, brake. We walk\nyou through each, parked."),
           ("3","First drive","Daylight, empty road,\nhands on. Following can't\nbrake or stop — you brake.")]
    for i,(n,t,sub) in enumerate(steps):
        x=120+i*660
        rr(d,[x,300,x+600,760],40,fill=CARD,outline=GREEN if i==0 else LINE,width=5 if i==0 else 2)
        d.ellipse([x+44,344,x+164,464],fill=GREEN_D,outline=GREEN,width=4)
        txt(d,(x+104,404),n,72,WHITE,anchor="mm")
        txt(d,(x+44,510),t,56,WHITE,anchor="la")
        for j,l in enumerate(sub.split("\n")): txt(d,(x+44,586+j*50),l,38,SUB,bold=False,anchor="la")
    rr(d,[W//2-420,850,W//2+420,990],70,fill=(24,90,200),outline=BLUE,width=4)
    txt(d,(W//2,920),"Start parked checks",56,WHITE,anchor="mm")
    return img

def after_updates():
    img=Image.new("RGB",(W,H),INK); d=ImageDraw.Draw(img,"RGBA")
    txt(d,(96,70),"Software update",84,WHITE,anchor="la")
    txt(d,(96,190),"New version ready. Installs parked, takes about 10 minutes.",46,SUB,bold=False,anchor="la")
    rr(d,[96,300,W-96,700],40,fill=CARD,outline=LINE,width=2)
    rows=[("Downloading","Done"),("Checking the download","Done"),("Installing","Step 3 of 5 — keep power on"),("Restart","Not yet")]
    for i,(t,s) in enumerate(rows):
        y=348+i*88
        col=GREEN if s=="Done" else AMBER if i==2 else FAINT
        d.ellipse([150,y,196,y+46],fill=col)
        txt(d,(173,y+23),"✓" if s=="Done" else str(i+1),32,INK,anchor="mm")
        txt(d,(240,y),t,50,WHITE,anchor="la"); txt(d,(W-160,y),s,42,col,anchor="ra")
    rr(d,[96,760,W-96,830],35,fill=(40,52,64))
    rr(d,[96,760,96+int((W-192)*0.58),830],35,fill=GREEN)
    txt(d,(W//2,880),"58% · about 4 minutes left · safe to leave it parked",44,SUB,bold=False,anchor="ma")
    txt(d,(W//2,960),"If it stops, this screen says why and what to do — never a silent logo.",40,AMBER,bold=False,anchor="ma")
    return img

def after_why(mici=False):
    if mici:
        img=Image.new("RGB",(MW,MH),INK); d=ImageDraw.Draw(img,"RGBA")
        txt(d,(18,14),"Why won't it engage?",32,WHITE,anchor="la")
        rows=[("Car recognized",True),("Steering ready (EPAS)",True),("Cruise set on stalk",False)]
        for i,(t,ok) in enumerate(rows):
            y=66+i*48
            txt(d,(24,y),"✓" if ok else "✗",30,GREEN if ok else RED,anchor="la")
            txt(d,(64,y),t,27,WHITE if ok else AMBER,bold=False,anchor="la")
        txt(d,(18,MH-42),"Fix: set cruise on the stalk, pull twice.",22,SUB,bold=False,anchor="la")
        return img
    img=Image.new("RGB",(W,H),INK); d=ImageDraw.Draw(img,"RGBA")
    txt(d,(96,70),"Why won't it engage?",88,WHITE,anchor="la")
    txt(d,(96,190),"Checked just now, in order. Fix the first ✗, then pull the stalk twice.",46,SUB,bold=False,anchor="la")
    rows=[("Car recognized","2013 Model S, before Autopilot",True),
          ("Steering ready","EPAS (electric steering) answering",True),
          ("Cruise speed set","No speed set on the stalk yet",False),
          ("Driver watching","Face seen, hands-on checks pass",True),
          ("Speed high enough","Following needs about 18 mph or more",True)]
    for i,(t,sub,ok) in enumerate(rows):
        y=290+i*128
        rr(d,[96,y,W-96,y+118],30,fill=(22,52,40) if ok else (58,38,14),outline=GREEN if ok else AMBER,width=3)
        txt(d,(170,y+54),"✓" if ok else "✗",64,GREEN if ok else AMBER,anchor="mm")
        txt(d,(260,y+14),t,50,WHITE,anchor="la")
        txt(d,(260,y+62),sub,38,SUB,bold=False,anchor="la")
    txt(d,(96,H-138),"Fix: set a cruise speed with the stalk, then pull twice.",40,AMBER,bold=False,anchor="la")
    txt(d,(96,H-86),"Still stuck? Settings › Car setup › Parked checks.",40,AMBER,bold=False,anchor="la")
    return img

def after_live_tuning_m1():
    img=after_3x_driving_A(False); d=ImageDraw.Draw(img,"RGBA")
    # TUNE/CLOSE button under LIMIT (left per M1; LIMIT is right in direction A, button sits under MAX-left stack edge)
    rr(d,[56,500,392,620],36,fill=(52,36,14,240),outline=AMBER,width=5)
    txt(d,(224,560),"CLOSE",52,AMBER,anchor="mm")
    # bottom sheet: one setting at a time
    rr(d,[440,H-470,W-80,H-40],44,fill=(14,20,26,255),outline=LINE,width=3)
    txt(d,(520,H-430),"Slowing down, how strong",54,WHITE,anchor="la")
    txt(d,(W-160,H-430),"1 of 5",44,SUB,anchor="ra")
    # position track 7 steps, standard=3rd, current=4th
    x0,x1,y=620,W-300,H-300
    d.line([(x0,y),(x1,y)],fill=LINE,width=10)
    for i in range(7):
        cx=x0+(x1-x0)*i//6
        col=GREEN if i==3 else AMBER if i==2 else SUB
        r=34 if i==3 else 22
        d.ellipse([cx-r,y-r,cx+r,y+r],fill=col)
        if i==2: txt(d,(cx,y+64),"standard",34,AMBER,anchor="ma")
    txt(d,(x0,y+64),"Softer",40,SUB,anchor="ma"); txt(d,(x1,y+64),"Stronger",40,SUB,anchor="ma")
    for bx,sym in ((532,"−"),(W-180,"+")):
        d.ellipse([bx-72,y-72,bx+72,y+72],fill=CARD,outline=LINE,width=3)
        txt(d,(bx,y),sym,88,WHITE,anchor="mm")
    # presets
    presets=["From test drives","As before this drive","Standard"]
    px=520
    for p in presets:
        wdt=int(tw(d,p,40))+72
        pill(d,[px,H-150,px+wdt,H-70],CARD,outline=LINE,width=3)
        txt(d,(px+wdt//2,H-110),p,40,WHITE,anchor="mm"); px+=wdt+28
    txt(d,(W-120,H-110),"‹ › next",36,SUB,anchor="rm")
    return img

def before_live_tuning_m1():
    # recreation from M1 description only: TUNE under LIMIT, five rows listed
    img=before_3x_driving(False); d=ImageDraw.Draw(img,"RGBA")
    rr(d,[60,501,232,621],40,fill=(0,0,0,200),outline=AMBER,width=5)
    txt(d,(146,561),"CLOSE",44,AMBER,anchor="mm")
    rr(d,[300,300,1500,1000],36,fill=(20,20,20,235),outline=LINE,width=3)
    rows=[("Slowing down, how strong","4 / 7"),("Slowing down, how it starts","3 / 5"),
          ("Speeding up, how strong","4 / 7"),("Speeding up, how it starts","3 / 5"),
          ("Speeding up, how soon","3 / 5")]
    for i,(t,v) in enumerate(rows):
        y=360+i*110
        txt(d,(360,y),t,44,WHITE,bold=False,anchor="la")
        txt(d,(1240,y),v,44,SUB,anchor="ma")
        txt(d,(1360,y),"−  +",52,WHITE,anchor="ma")
    txt(d,(360,930),"From test drives · As before this drive · Standard",38,SUB,bold=False,anchor="la")
    return img

if __name__=="__main__":
    save(before_3x_driving(False),"before-3x-driving-day.png")
    save(before_3x_driving(True),"before-3x-driving-night.png")
    save(before_mici_driving(),"before-comma4-driving-day.png")
    save(before_settings(),"before-3x-settings.png")
    save(before_mici_settings(),"before-comma4-settings.png")
    save(before_regen(),"before-3x-regen-banner.png")
    save(after_3x_driving_A(False),"after-3x-driving-A-day.png")
    save(after_3x_driving_A(True),"after-3x-driving-A-night.png")
    save(after_3x_driving_B(False),"after-3x-driving-B-day.png")
    save(after_3x_driving_B(True),"after-3x-driving-B-night.png")
    save(after_mici_driving(False),"after-comma4-driving-A-day.png")
    save(after_mici_driving(True),"after-comma4-driving-A-night.png")
    save(after_mici_driving(False,rail=True),"after-comma4-driving-B-day.png")
    save(after_settings_A(),"after-3x-settings-A.png")
    save(after_settings_B(),"after-3x-settings-B.png")
    save(after_mici_settings(),"after-comma4-settings-A.png")
    save(after_option(False),"after-3x-option-warning.png")
    save(after_option(True),"after-comma4-option-warning.png")
    save(after_live_tuning_m1(),"after-3x-live-tuning.png")
    save(before_live_tuning_m1(),"before-3x-live-tuning.png")
    save(after_regen(False),"after-3x-regen-banner.png")
    save(after_regen(True),"after-comma4-regen-banner.png")
    save(after_setup(),"after-3x-first-setup.png")
    save(after_updates(),"after-3x-updates.png")
    save(after_why(False),"after-3x-why-wont-engage.png")
    save(after_why(True),"after-comma4-why-wont-engage.png")

# --- live tuning per Claude M1 answer (4:25 PM): exact rows/names/steps ---
