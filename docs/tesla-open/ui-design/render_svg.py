#!/usr/bin/env python3
"""SVG (text, pushable) versions of the design pictures, exact viewBox sizes.
Simplified vector twins of the PNGs; same layout, colors, words."""
import os, html
OUT=os.path.expanduser("~/workspace/ui-design/pictures")
def esc(s): return html.escape(s)
class S:
  def __init__(s,w,h,bg="#0a0e12"):
    s.w,s.h=w,h; s.p=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
      f'<rect width="{w}" height="{h}" fill="{bg}"/>']
  def rect(s,x,y,w,h,fill,rx=0,op=None,stroke=None,sw=3):
    o=f' fill-opacity="{op}"' if op else ''; st=f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
    s.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{o}{st}/>')
  def poly(s,pts,fill,op=None):
    o=f' fill-opacity="{op}"' if op else ''
    s.p.append(f'<polygon points="{" ".join(f"{x},{y}" for x,y in pts)}" fill="{fill}"{o}/>')
  def circ(s,cx,cy,r,fill,stroke=None,sw=4):
    st=f' stroke="{stroke}" stroke-width="{sw}" fill="none"' if stroke else f' fill="{fill}"'
    s.p.append(f'<circle cx="{cx}" cy="{cy}" r="{r}"{st}/>')
  def line(s,x1,y1,x2,y2,stroke,w=4):
    s.p.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{w}"/>')
  def text(s,x,y,t,size,fill="#fff",bold=True,anchor="middle"):
    s.p.append(f'<text x="{x}" y="{y}" font-family="Inter,DejaVu Sans,sans-serif" font-size="{size}" '
               f'font-weight="{"700" if bold else "400"}" fill="{fill}" text-anchor="{anchor}">{esc(t)}</text>')
  def save(s,name):
    s.p.append('</svg>'); open(os.path.join(OUT,name),'w').write("\n".join(s.p)); print(name,s.w,s.h)

W,H,MW,MH=2160,1080,536,240
G="#40e096"; SUB="#b2c0ca"; CARD="#1e2730"; LINE="#465664"; AMB="#ffb040"; RED="#ff5454"
def road(s,night=False):
  w,h=s.w,s.h; hz=int(h*0.42); cx=w//2
  s.rect(0,0,w,hz,"#18202e" if night else "#7fb2d9")
  s.rect(0,hz,w,h-hz,"#101612" if night else "#5c804a")
  s.poly([(cx-w*0.055,hz),(cx+w*0.055,hz),(cx+w*0.46,h),(cx-w*0.46,h)],"#26282e" if night else "#46484e")
  s.poly([(cx-w*0.02,hz),(cx+w*0.02,hz),(cx+w*0.22,h),(cx-w*0.22,h)],"#46dc96",op=0.45)
  cw,ch=w*0.115,h*0.20; x0,y1=cx-cw/2,hz+h*0.155
  s.rect(x0,y1-ch*0.68,cw,ch*0.68,"#343a46",rx=int(cw*0.1))
  s.rect(x0+cw*0.14,y1-ch,cw*0.72,ch*0.45,"#343a46",rx=int(cw*0.09))
  s.rect(x0+cw*0.2,y1-ch*0.92,cw*0.6,ch*0.26,"#78a0be",rx=8)
def wheel(s,cx,cy,r,col=G):
  s.circ(cx,cy,r,"none",stroke=col,sw=max(4,r//3)); s.line(cx-r,cy,cx+r,cy,col,max(4,r//3)); s.line(cx,cy,cx,cy+r,col,max(4,r//3))
def pill(s,x,y,w,h,fill,stroke=None):
  s.rect(x,y,w,h,fill,rx=h//2,stroke=stroke,sw=4)
def toggle(s,x,y,on,sc=1.0):
  w,h=int(150*sc),int(68*sc); pill(s,x,y,w,h,"#127850" if on else "#46505a",G if on else LINE)
  cx=x+w-int(36*sc) if on else x+int(36*sc); s.circ(cx,y+h//2,int(26*sc),"#fff")
  s.text(x+int(40*sc) if on else x+w-int(40*sc),y+h//2+int(11*sc),"ON" if on else "OFF",int(30*sc))

def driving_A(night=False,mici=False,chip=True):
  s=S(MW,MH) if mici else S(W,H); road(s,night)
  if mici:
    pill(s,14,10,198,44,"#103c2a",G); wheel(s,40,32,15); s.text(128,40,"STEER ON",23,G)
    pill(s,MW-206,10,192,44,"#103c2a",G); s.text(MW-110,41,"FOLLOW ON",24,G)
    s.rect(MW//2-84,58,234,94,"#080c10",rx=26,op=0.68)
    s.text(MW//2-6,132,"58",80); s.text(MW//2+66,132,"mph",28,"#fff",True,"start")
    s.rect(14,66,104,84,"#12181e",rx=18,stroke=G,sw=4); s.text(66,92,"MAX",22,G); s.text(66,140,"65",48)
    s.rect(MW-118,66,104,84,"#12181e",rx=18,stroke=LINE); s.text(MW-66,92,"LIMIT",22); s.text(MW-66,140,"60",48)
    if chip:
      pill(s,MW//2-205,MH-58,410,50,"#12181e",LINE)
      s.rect(MW//2-186,MH-42,34,18,"#fff",rx=6); s.rect(MW//2-178,MH-50,18,12,"#fff",rx=4)
      s.text(MW//2+24,MH-24,"Car ahead  2.1 s · 57 mph",23)
  else:
    s.rect(0,0,W,300,"#060a0e",op=0.75)
    pill(s,W//2-520,52,480,88,"#103c2a",G); wheel(s,W//2-452,96,30); s.text(W//2-230,110,"STEERING ON",40,G)
    pill(s,W//2+40,52,480,88,"#103c2a",G); s.text(W//2+280,110,"FOLLOWING ON",40,G)
    s.rect(W//2-290,176,680,254,"#080c10",rx=52,op=0.58)
    s.text(W//2,380,"58",230); s.text(W//2+205,380,"mph",64,anchor="start")
    s.rect(56,180,336,290,"#12181e",rx=44,stroke=G,sw=6); s.text(224,262,"MAX",46,G); s.text(224,410,"65",150); s.text(224,444,"your limit",38,SUB,False)
    s.rect(W-392,180,336,290,"#12181e",rx=44,stroke=LINE,sw=5); s.rect(W-330,206,212,186,"#fff",rx=26)
    s.text(W-224,264,"LIMIT",40,"#141414"); s.text(W-224,372,"60",104,"#141414"); s.text(W-224,440,"follow limit: ON",33,G)
    if chip:
      pill(s,W//2-430,H-150,860,96,"#12181e",LINE)
      s.rect(W//2-398,H-118,72,34,"#fff",rx=10); s.rect(W//2-384,H-136,44,24,"#fff",rx=8)
      s.rect(W//2-376,H-130,28,14,"#182028",rx=5)
      s.text(W//2+58,H-86,"Car ahead  2.1 s · 57 mph",44)
  return s
def driving_B(night=False,mici=False):
  s=S(MW,MH) if mici else S(W,H); road(s,night)
  if mici:
    s.rect(0,0,150,MH,"#080c10",op=0.9); s.rect(MW-150,0,150,MH,"#080c10",op=0.9)
    s.text(75,105,"58",84); s.text(75,145,"mph",26,SUB,False); s.text(75,195,"MAX 65",30,G)
    s.text(MW-75,58,"LIMIT",24); s.text(MW-75,122,"60",64); s.text(MW-75,185,"2.1 s",40); s.text(MW-75,218,"ahead",24,SUB,False)
    wheel(s,MW//2,32,19); s.text(MW//2,78,"ON",20,G)
  else:
    s.rect(0,0,470,H,"#080c10",op=0.88); s.rect(W-470,0,470,H,"#080c10",op=0.88)
    s.text(235,300,"58",220); s.text(235,380,"mph",58,SUB,False)
    s.rect(70,470,330,250,CARD,rx=40,stroke=G,sw=6); s.text(235,545,"MAX",44,G); s.text(235,680,"65",130)
    pill(s,40,790,390,100,"#103c2a",G); wheel(s,92,840,30); s.text(272,853,"STEERING ON",37,G)
    s.rect(W-400,90,330,330,CARD,rx=40,stroke=LINE,sw=5); s.rect(W-340,120,210,190,"#fff",rx=24)
    s.text(W-235,178,"LIMIT",38,"#141414"); s.text(W-235,282,"60",96,"#141414"); s.text(W-235,376,"tap: follow  ON",34,G)
    s.text(W-235,565,"Car ahead",46); s.text(W-235,672,"2.1 s",96); s.text(W-235,735,"57 mph",48,SUB)
    pill(s,W-410,790,350,100,"#103c2a",G); s.text(W-235,853,"FOLLOWING ON",38,G)
  return s
def before_driving(night=False,mici=False):
  s=S(MW,MH) if mici else S(W,H); road(s,night)
  if mici:
    s.text(MW//2,80,"58",64); s.text(MW//2,124,"mph",24,SUB,False)
    s.rect(14,14,72,64,"#000",rx=14,stroke=LINE); s.text(50,38,"MAX",16,"#80d8a6"); s.text(50,70,"65",30)
  else:
    s.rect(0,0,W,300,"#000",op=0.4)
    s.rect(60,45,172,204,"#000",rx=60,stroke=LINE,sw=6); s.text(146,112,"MAX",40,"#80d8a6"); s.text(146,200,"65",90)
    s.rect(60,273,172,204,"#000",rx=60,stroke="#80d8a6",sw=6); s.text(146,322,"LIMIT",36,"#80d8a6"); s.text(146,402,"60",80); s.text(146,452,"FOLLOW",30,"#80d8a6")
    s.text(W//2,245,"58",176); s.text(W//2,312,"mph",66,SUB,False)
  return s

GROUPS=[("Driving","Steering, following, speed"),("Safety","Warnings, driver watch"),("Screen & sound","Brightness, chimes"),
("Car setup","Pedal, radar, EPAS"),("Software","Updates, version"),("Developer","Tests, logs, tuning")]
OPTS=[("Follow the car in front","Slows with cruise taps + regen. Never brakes.",True),
("Following gap","How much space to leave. 1.5 s now.",None),("Lane position","Ride left / center / right in the lane.",None),
("Speed limit assist","Follow the road limit, never above your MAX.",True),
("Curve speed","Slow for sharp curves ahead. Experimental.",False)]
def settings_A(mici=False):
  if mici:
    s=S(MW,MH); s.text(18,46,"Settings",34,anchor="start")
    s.rect(210,10,MW-224,48,CARD,rx=24,stroke=LINE); s.text(236,43,"Search — parked",24,"#82929e",False,"start")
    for i,(g,_) in enumerate(GROUPS[:3]):
      y=72+i*56; s.rect(14,y,MW-28,48,"#163428" if i==0 else CARD,rx=16,stroke=G if i==0 else LINE)
      s.text(34,y+34,g,28,G if i==0 else "#fff",anchor="start"); s.text(MW-40,y+36,"›",36,SUB)
    return s
  s=S(W,H); s.text(64,118,"Settings",76,anchor="start")
  s.rect(760,44,W-824,106,CARD,rx=53,stroke=LINE); s.text(896,112,"Search settings — parked only",44,"#82929e",False,"start")
  for i,(g,sub) in enumerate(GROUPS):
    y=196+i*142; s.rect(48,y,512,124,"#163428" if i==0 else CARD,rx=32,stroke=G if i==0 else LINE,sw=4 if i==0 else 2)
    s.text(92,y+58,g,50,G if i==0 else "#fff",anchor="start"); s.text(92,y+106,sub,34,SUB,False,"start")
  s.text(640,256,"Driving",62,anchor="start"); s.text(640,304,"Changes apply right away. Warnings ask first.",38,SUB,False,"start")
  for i,(t,sub,on) in enumerate(OPTS):
    y=340+i*146; s.rect(640,y,W-696,128,CARD,rx=30,stroke=LINE,sw=2)
    s.text(692,y+62,t,50,anchor="start"); s.text(692,y+110,sub,36,SUB,False,"start")
    if on is None: s.text(W-150,y+84,"›",76,SUB)
    else: toggle(s,W-300,y+30,on,1.15)
  return s
def settings_B():
  s=S(W,H); s.text(64,112,"Settings",72,anchor="start")
  s.rect(640,40,W-704,102,CARD,rx=51,stroke=LINE); s.text(700,106,"Search settings — parked only",42,"#82929e",False,"start")
  x=64
  for i,(g,_) in enumerate(GROUPS):
    wdt=len(g)*26+90; pill(s,x,178,wdt,90,"#163428" if i==0 else CARD,G if i==0 else LINE)
    s.text(x+wdt//2,237,g,42,G if i==0 else "#fff"); x+=wdt+24
  short={"Follow the car in front":"Slows with cruise taps + regen.",
         "Speed limit assist":"Follow the limit, never above your MAX.",
         "Steering stays on":"Keep steering when you brake."}
  for i,(t,sub,on) in enumerate(OPTS+[("Steering stays on","Keep steering when you brake. Experimental.",False)]):
    sub=short.get(t,sub)
    cx=64+(i%2)*1036; cy=320+(i//2)*248
    s.rect(cx,cy,980,216,CARD,rx=32,stroke=LINE,sw=2)
    s.text(cx+44,cy+78,t,48,anchor="start"); s.text(cx+44,cy+132,sub,35,SUB,False,"start")
    if on is None: s.text(cx+900,cy+178,"›",72,SUB)
    else: toggle(s,cx+790,cy+128,on,1.1)
  return s
def before_settings(mici=False):
  if mici:
    s=S(MW,MH,"#141414")
    for i,r in enumerate(["driving","safety","screen","developer"]):
      s.text(24,48+i*56,r,30,anchor="start"); s.text(MW-40,52+i*56,"›",36,"#a6a6a6")
    return s
  s=S(W,H,"#292929"); s.rect(0,0,500,H,"#000")
  for i,name in enumerate(["Device","Network","Preferences","Software","Steering","Data","Developer"]):
    y=60+i*110
    if name=="Steering": s.rect(0,y-14,500,106,"#292929")
    s.text(60,y+52,name,54,"#fff" if name=="Steering" else "#808080",False,"start")
  rows=["Follow the car in front","Following gap","Lane position","Speed limit assist","Curve speed (experimental)","Driver Monitoring (testing off switch)","Rainbow driving path"]
  for i,r in enumerate(rows):
    y=90+i*138; s.text(600,y+48,r,52,anchor="start"); toggle(s,W-300,y-6,i%2==0,0.9)
  return s
def option(mici=False):
  if mici:
    s=S(MW,MH); s.text(18,48,"Curve speed",32,anchor="start")
    s.text(18,84,"Slows for sharp curves. Regen only —",24,SUB,False,"start")
    s.text(18,116,"it cannot brake. You still brake.",24,SUB,False,"start")
    s.rect(14,132,244,84,CARD,rx=20,stroke=LINE); s.text(136,186,"Keep it off",28)
    s.rect(278,132,MW-292,84,"#783c10",rx=20,stroke=AMB); s.text((278+MW-14)//2,186,"Turn on",28)
    return s
  s=S(W,H); s.text(96,112,"‹  Driving",46,SUB,anchor="start"); s.text(96,238,"Curve speed",92,anchor="start")
  pill(s,900,168,400,76,"#46300e",AMB); s.text(1100,218,"EXPERIMENTAL",38,AMB)
  for i,l in enumerate(["Slows down for sharp curves ahead, using cruise taps and regen only.",
    "It cannot use the brakes, so it cannot promise any curve speed.",
    "You still brake whenever the curve needs it. Following and steering",
    "keep working the same; turn this off any time, it applies right away."]):
    s.text(96,348+i*64,l,46,SUB,False,"start")
  s.rect(96,586,W-192,238,"#34240e",rx=36,stroke=AMB,sw=4)
  s.text(150,680,"⚠  Before you turn it on",52,AMB,anchor="start")
  s.text(150,742,"Not tested on every road. First drives: daylight, foot ready,",44,anchor="start")
  s.text(150,796,"and cancel with the stalk if it slows too late or too much.",44,anchor="start")
  s.rect(96,856,914,144,CARD,rx=40,stroke=LINE); s.text(553,946,"Keep it off",54)
  s.rect(1060,856,W-1156,144,"#8c4a12",rx=40,stroke=AMB,sw=4); s.text((1060+W-96)//2,946,"I understand — turn on",54)
  return s
def live_tuning():
  s=driving_A(); s.rect(0,0,W,300,"#060a0e",op=0.55)
  pill(s,W//2-430,28,860,80,"#12181e",AMB); s.text(W//2,82,"LIVE TUNING — passenger only",38,AMB)
  s.rect(120,H-430,W-240,390,"#0e141a",rx=44,stroke=LINE); s.p[-1]=s.p[-1].replace('fill="#0e141a"','fill="#0e141a" fill-opacity="0.95"')
  for i,(t,v) in enumerate([("Following gap","1.5 s"),("Lane position","20 cm left"),("Slowing","Standard")]):
    cx=490+i*620; s.text(cx,H-356,t,42,SUB); s.text(cx,H-268,v,64)
    for sgn,sym in ((-1,"−"),(1,"+")):
      bx=cx+sgn*235; s.circ(bx,H-300,64,CARD,stroke=LINE); s.text(bx,H-272,sym,84)
  s.text(W//2,H-104,"One tap changes one step · applies now · values are already saved",38,SUB,False)
  pill(s,W-520,H-116,340,60,"#127850",G); s.text(W-350,H-74,"Done",42)
  return s
def regen(mici=False,before=False):
  s=before_driving() if before else driving_A(mici=mici,chip=False)
  if mici:
    s.rect(0,MH-92,MW,92,"#be1824",op=0.62); s.rect(0,MH-92,MW,6,RED)
    s.text(MW//2,MH-36,"BRAKE NOW",44); s.text(MW//2,MH-8,"Regen won't stop in time",24,False)
  elif before:
    s.rect(0,H-440,W,440,"#c92231",op=0.6); s.text(W//2,H-240,"BRAKE NOW",130)
    s.text(W//2,H-110,"Regen only — brake to stop",66,False)
  else:
    s.rect(0,H-360,W,360,"#be1824",op=0.56); s.rect(0,H-360,W,12,RED)
    s.text(W//2,H-190,"BRAKE NOW",150); s.text(W//2,H-80,"Regen alone won't stop in time — you brake",58,False)
  return s
def setup():
  s=S(W,H); s.text(W//2,180,"Welcome — 3 quick checks",84)
  steps=[("1","Your car",["2013 Model S, before","Autopilot. Steering help","only until following is on."]),
         ("2","Parked checks",["Stalk cancel, firm","steering, brake. We walk","you through each, parked."]),
         ("3","First drive",["Daylight, empty road,","hands on. Following can't","brake or stop — you brake."])]
  for i,(n,t,sub) in enumerate(steps):
    x=120+i*660; s.rect(x,300,600,460,CARD,rx=40,stroke=G if i==0 else LINE,sw=5 if i==0 else 2)
    s.circ(x+104,404,60,"#127850",stroke=G); s.text(x+104,430,n,72)
    s.text(x+44,565,t,56,anchor="start")
    for j,l in enumerate(sub): s.text(x+44,624+j*50,l,38,SUB,False,"start")
  s.rect(W//2-420,850,840,140,"#185ac8",rx=70,stroke="#6ebeFF",sw=4); s.text(W//2,940,"Start parked checks",56)
  return s
def updates():
  s=S(W,H); s.text(96,150,"Software update",84,anchor="start")
  s.text(96,232,"New version ready. Installs parked, takes about 10 minutes.",46,SUB,False,"start")
  s.rect(96,300,W-192,400,CARD,rx=40,stroke=LINE,sw=2)
  for i,(t,st) in enumerate([("Downloading","Done"),("Checking the download","Done"),
      ("Installing","Step 3 of 5 — keep power on"),("Restart","Not yet")]):
    y=348+i*88; col=G if st=="Done" else AMB if i==2 else "#82929e"
    s.circ(173,y+23,23,col); s.text(173,y+35,"✓" if st=="Done" else str(i+1),32,"#0a0e12")
    s.text(240,y+42,t,50,anchor="start"); s.text(W-160,y+42,st,42,col,anchor="end")
  s.rect(96,760,W-192,70,"#283440",rx=35); s.rect(96,760,int((W-192)*0.58),70,G,rx=35)
  s.text(W//2,915,"58% · about 4 minutes left · safe to leave it parked",44,SUB,False)
  s.text(W//2,990,"If it stops, this screen says why and what to do — never a silent logo.",40,AMB,False)
  return s
def why(mici=False):
  if mici:
    s=S(MW,MH); s.text(18,46,"Why won't it engage?",32,anchor="start")
    for i,(t,ok) in enumerate([("Car recognized",True),("Steering ready (EPAS)",True),("Cruise set on stalk",False)]):
      y=66+i*48; s.text(24,y+28,"✓" if ok else "✗",30,G if ok else RED,anchor="start")
      s.text(64,y+28,t,27,"#fff" if ok else AMB,False,"start")
    s.text(18,MH-16,"Fix: set cruise on the stalk, pull twice.",22,SUB,False,"start")
    return s
  s=S(W,H); s.text(96,150,"Why won't it engage?",88,anchor="start")
  s.text(96,232,"Checked just now, in order. Fix the first ✗, then pull the stalk twice.",46,SUB,False,"start")
  rows=[("Car recognized","2013 Model S, before Autopilot",True),("Steering ready","EPAS (electric steering) answering",True),
        ("Cruise speed set","No speed set on the stalk yet",False),("Driver watching","Face seen, hands-on checks pass",True),
        ("Speed high enough","Following needs about 18 mph or more",True)]
  for i,(t,sub,ok) in enumerate(rows):
    y=290+i*128; s.rect(96,y,W-192,118,"#163428" if ok else "#3a260e",rx=30,stroke=G if ok else AMB)
    s.text(170,y+80,"✓" if ok else "✗",64,G if ok else AMB)
    s.text(260,y+56,t,50,anchor="start"); s.text(260,y+96,sub,38,SUB,False,"start")
  s.text(96,H-96,"Fix: set a cruise speed with the stalk, then pull twice.",40,AMB,False,"start")
  s.text(96,H-44,"Still stuck? Settings › Car setup › Parked checks.",40,AMB,False,"start")
  return s

def live_tuning_m1(before=False):
  if before:
    s=before_driving()
    s.rect(60,501,172,120,"#000",rx=40,stroke=AMB,sw=5); s.text(146,576,"CLOSE",44,AMB)
    s.rect(300,300,1200,700,"#141414",rx=36,stroke=LINE)
    rows=[("Slowing down, how strong","4 / 7"),("Slowing down, how it starts","3 / 5"),
          ("Speeding up, how strong","4 / 7"),("Speeding up, how it starts","3 / 5"),
          ("Speeding up, how soon","3 / 5")]
    for i,(t,v) in enumerate(rows):
      y=404+i*110; s.text(360,y,t,44,anchor="start"); s.text(1240,y,v,44,SUB); s.text(1360,y,"−  +",52)
    s.text(360,968,"From test drives · As before this drive · Standard",38,SUB,False,"start")
    return s
  s=driving_A()
  s.rect(56,500,336,120,"#34240e",rx=36,stroke=AMB,sw=5); s.text(224,578,"CLOSE",52,AMB)
  s.rect(440,H-470,W-520,430,"#0e141a",rx=44,stroke=LINE)
  s.text(520,H-376,"Slowing down, how strong",54,anchor="start"); s.text(W-160,H-376,"1 of 5",44,SUB,anchor="end")
  x0,x1,y=620,W-300,H-300; s.line(x0,y,x1,y,LINE,10)
  for i in range(7):
    cx=x0+(x1-x0)*i//6; col=G if i==3 else AMB if i==2 else SUB
    s.circ(cx,y,34 if i==3 else 22,col)
    if i==2: s.text(cx,y+100,"standard",34,AMB)
  s.text(x0,y+100,"Softer",40,SUB); s.text(x1,y+100,"Stronger",40,SUB)
  for bx,sym in ((532,"−"),(W-180,"+")):
    s.circ(bx,y,72,CARD,stroke=LINE); s.text(bx,y+30,sym,88)
  px=520
  for p in ["From test drives","As before this drive","Standard"]:
    wdt=len(p)*24+72; pill(s,px,H-150,wdt,80,CARD,LINE); s.text(px+wdt//2,H-98,p,40); px+=wdt+28
  s.text(W-120,H-98,"‹ › next",36,SUB,anchor="end")
  return s

if __name__=="__main__":
  jobs=[(before_driving(),"before-3x-driving-day.svg"),(before_driving(True),"before-3x-driving-night.svg"),
    (before_driving(mici=True),"before-comma4-driving-day.svg"),(before_settings(),"before-3x-settings.svg"),
    (before_settings(True),"before-comma4-settings.svg"),(regen(before=True),"before-3x-regen-banner.svg"),
    (driving_A(),"after-3x-driving-A-day.svg"),(driving_A(True),"after-3x-driving-A-night.svg"),
    (driving_B(),"after-3x-driving-B-day.svg"),(driving_B(True),"after-3x-driving-B-night.svg"),
    (driving_A(mici=True),"after-comma4-driving-A-day.svg"),(driving_A(True,True),"after-comma4-driving-A-night.svg"),
    (driving_B(mici=True),"after-comma4-driving-B-day.svg"),(settings_A(),"after-3x-settings-A.svg"),
    (settings_B(),"after-3x-settings-B.svg"),(settings_A(True),"after-comma4-settings-A.svg"),
    (option(),"after-3x-option-warning.svg"),(option(True),"after-comma4-option-warning.svg"),
    (live_tuning_m1(),"after-3x-live-tuning.svg"),(live_tuning_m1(True),"before-3x-live-tuning.svg"),(regen(),"after-3x-regen-banner.svg"),
    (regen(True),"after-comma4-regen-banner.svg"),(setup(),"after-3x-first-setup.svg"),
    (updates(),"after-3x-updates.svg"),(why(),"after-3x-why-wont-engage.svg"),(why(True),"after-comma4-why-wont-engage.svg")]
  for s,n in jobs: s.save(n)
