#!/usr/bin/env python3
"""Minimal diagnostics screen. Only raylib + diag_state + stdlib.

Must start on fresh install before build, large-file fonts, symlinks.
AGNOS means device operating system; its logo runs before repo code.

Font: raylib's built-in font is a tiny bitmap font; scaled to title size
it is unreadable (device photo 2026-12-22). Load the real Inter font at
a large base size with bilinear filtering instead. On a fresh install
the font files are large-file placeholders until the download step, so
retry loading every 2 seconds and swap in the clean font as soon as the
real file lands. System fonts are the next fallback; the built-in font
is only the last resort for the first seconds.
"""
import os, subprocess, time
import raylib_nb as rl
from openpilot.common.diag_state import PID_PATH, STATE_PATH, format_elapsed, last_log_lines, point_in_reboot_button, read_diag_state, reboot_button_rect, stale_level

def model():
  try: return open('/sys/firmware/devicetree/base/model','rb').read().decode(errors='ignore')
  except OSError: return ''
BIG = 'mici' not in model()
W,H = (2160,1080) if BIG else (536,240)
# Clean, large, high contrast. Verified to fit both screens with the
# layout simulation in the commit notes (title/step/detail/meta/hint/log
# all inside 2160x1080 and 536x240, log lines dropped first if tight).
M = 72 if BIG else 16          # margin
TS = 92 if BIG else 30         # title
SS = 60 if BIG else 23         # step
MS = 44 if BIG else 17         # detail / meta / hint
LS = 34 if BIG else 16         # log lines
WHITE=rl.Color(255,255,255,255); GRAY=rl.Color(205,205,205,255); AMBER=rl.Color(255,200,70,255); RED=rl.Color(255,110,100,255); BG=rl.Color(0,0,0,255)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
FONT_CANDIDATES = [
  os.path.join(ROOT, 'openpilot/selfdrive/assets/fonts/Inter-Bold.ttf'),
  os.path.join(ROOT, 'openpilot/selfdrive/assets/fonts/Inter-Regular.ttf'),
  os.path.join(ROOT, 'selfdrive/assets/fonts/Inter-Bold.ttf'),
  os.path.join(ROOT, 'selfdrive/assets/fonts/Inter-Regular.ttf'),
  '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
  '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
]
_font = None
_font_is_real = False
_font_retry_at = 0.0

def _real_font_file(path):
  try:
    if os.path.getsize(path) < 10000:  # large-file placeholder is ~131 bytes
      return False
    with open(path, 'rb') as f:
      return f.read(4) in (b'\x00\x01\x00\x00', b'OTTO', b'true', b'ttcf')
  except OSError:
    return False

def font():
  global _font, _font_is_real, _font_retry_at
  now = time.time()
  if not _font_is_real and now >= _font_retry_at:
    _font_retry_at = now + 2.0
    for path in FONT_CANDIDATES:
      if _real_font_file(path):
        try:
          loaded = rl.load_font_ex(path, 200 if BIG else 96, None, 0)
          rl.set_texture_filter(loaded.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
          _font, _font_is_real = loaded, True
          break
        except Exception:
          pass
  return _font if _font_is_real else rl.get_font_default()

TITLES={'launch':'Starting up','agnos':'Updating device system','overlay':'Installing update','build':'Building software','manager':'Starting software','restarting':'Restarting','failed':'Something stopped','done':'Starting software'}

def wrap(text,size,max_lines=None):
  f=font(); lines=[]
  for para in str(text).split('\n'):
    cur=''
    for word in para.split():
      trial=(cur+' '+word).strip()
      if cur and rl.measure_text_ex(f,trial,size,0).x>W-2*M: lines.append(cur); cur=word
      else: cur=trial
    if cur: lines.append(cur)
  return lines[:max_lines] if max_lines else lines

def draw(text,x,y,size,color=WHITE,max_lines=None):
  f=font()
  for line in wrap(text,size,max_lines):
    rl.draw_text_ex(f,line,rl.Vector2(x,y),size,0,color); y+=size*1.18
  return y

def main():
  try: open(PID_PATH,'w').write(str(os.getpid()))
  except OSError: pass
  rl.init_window(W,H,'Tesla Open diagnostics'); rl.set_target_fps(60)
  started=time.time(); state=None; mtime=0
  reboot_msg=''; reboot_tried=False; last_touch=None
  try:
    while not rl.window_should_close():
      try:
        mt=os.stat(STATE_PATH).st_mtime
        if mt!=mtime: mtime=mt; state=read_diag_state() or state
      except OSError: pass
      state=state or {}; phase=state.get('phase','launch')
      if phase=='done': break
      now=time.time()
      # Sane times only: a stale state file or clock jump must never
      # show nonsense like "last update 1624h ago" (device photo).
      started_at=state.get('started_at'); updated=state.get('updated_at')
      elapsed=now-started_at if isinstance(started_at,(int,float)) and 0<=now-started_at<=86400 else now-started
      age=now-updated if isinstance(updated,(int,float)) and 0<=now-updated<=elapsed+60 else 0
      level='red' if phase=='failed' else stale_level(age)
      rl.begin_drawing(); rl.clear_background(BG)
      y=M*0.55; y=draw(TITLES.get(phase,'Starting up'),M,y,TS,RED if phase=='failed' else WHITE,max_lines=1)
      y=draw(state.get('step') or 'Waiting for first step...',M,y+6,SS,max_lines=2 if BIG else 1)
      if state.get('detail'): y=draw(state['detail'],M,y,MS,GRAY,max_lines=2 if BIG else 1)
      pct=state.get('percent')
      if pct is not None and phase!='failed': y=draw(f"{pct:.0f}%",M,y+4,SS,max_lines=1)
      meta=f"Elapsed {format_elapsed(elapsed)} - last update {format_elapsed(age)} ago"
      y=draw(meta,M,y+4,MS,{'ok':GRAY,'amber':AMBER,'red':RED}[level],max_lines=1)
      if state.get('hint'): y=draw(state['hint'],M,y+4,MS,WHITE,max_lines=2 if BIG else 1)
      # Log tail only in the space actually left; never overlap the
      # text above or the Reboot button below.
      reserve=(150 if BIG else 56) if phase=='failed' else M*0.4
      avail=H-reserve-(y+10)
      count=max(0,min(6 if BIG else 3,int(avail//(LS*1.3))))
      lines=last_log_lines(count) if count else []
      ly=H-reserve-len(lines)*LS*1.3
      for line in lines:
        # Trim to fit the width instead of running off the screen.
        while line and rl.measure_text_ex(font(),line,LS,0).x>W-2*M: line=line[:-4]
        rl.draw_text_ex(font(),line,rl.Vector2(M,ly),LS,0,GRAY); ly+=LS*1.3
      if phase=='failed':
        # Touch, the way the main interface reads it (application.py):
        # get_touch_position(slot) + is_mouse_button_down(slot), slots
        # 0 and 1. The old code used get_mouse_position() +
        # is_mouse_button_pressed(0) at 20 frames per second: on these
        # touch screens the mouse position does not follow the finger
        # and the one-frame pressed edge is easily missed, so the
        # button never registered a tap or a hold (device report
        # 2026-12-22, both screens).
        bx,by,bw,bh=reboot_button_rect(BIG)
        # Poll input ourselves every frame: the main interface has a
        # dedicated 140-per-second polling thread; this screen does
        # not, and nothing else polls for it, so touch state can stay
        # frozen forever without this call.
        try: rl.poll_input_events()
        except Exception: pass
        points=[]
        for slot in (0,1):
          try:
            if rl.is_mouse_button_down(slot):
              tp=rl.get_touch_position(slot); points.append((tp.x,tp.y))
          except Exception: pass
        try:
          if rl.is_mouse_button_down(0):
            mp=rl.get_mouse_position(); points.append((mp.x,mp.y))
        except Exception: pass
        try:
          for slot in range(min(2,rl.get_touch_point_count())):
            tp=rl.get_touch_position(slot); points.append((tp.x,tp.y))
        except Exception: pass
        if points: last_touch=points[0]
        pressed=any(point_in_reboot_button(x,y,BIG) for x,y in points)
        rl.draw_rectangle(int(bx),int(by),int(bw),int(bh),AMBER if pressed else WHITE)
        label=reboot_msg or 'Reboot'; tw=rl.measure_text_ex(font(),label,SS,0).x
        rl.draw_text_ex(font(),label,rl.Vector2(bx+(bw-tw)/2,by+(bh-SS)/2),SS,0,BG)
        if last_touch is not None:
          rl.draw_circle(int(last_touch[0]),int(last_touch[1]),14 if BIG else 7,AMBER)
        if pressed and not reboot_tried:
          reboot_tried=True; reboot_msg='Rebooting...'
          # Never silent: log the tap and every reboot attempt, try
          # each way in turn, and say plainly if all of them fail.
          for cmd in (['sudo','-n','reboot'],['reboot'],['systemctl','reboot'],['sudo','reboot']):
            try:
              with open('/data/install-debug.log','a') as f: f.write(f"diag: Reboot tapped at {last_touch}, trying {' '.join(cmd)}\n")
            except OSError: pass
            try:
              r=subprocess.run(cmd,timeout=10,capture_output=True,text=True)
              if r.returncode==0: break
            except Exception: pass
          else:
            reboot_msg='Reboot failed - hold power'
            reboot_tried=False
      rl.end_drawing()
  finally:
    try: os.unlink(PID_PATH)
    except OSError: pass
    rl.close_window()
if __name__=='__main__': main()
