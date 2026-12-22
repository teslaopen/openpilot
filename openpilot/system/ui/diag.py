#!/usr/bin/env python3
"""Minimal diagnostics screen. Only raylib + diag_state + stdlib.

Must start on fresh install before build, large-file fonts, symlinks.
AGNOS means device operating system; its logo runs before repo code.
"""
import os, subprocess, time
import raylib_nb as rl
from openpilot.common.diag_state import PID_PATH, STATE_PATH, format_elapsed, last_log_lines, read_diag_state, stale_level

def model():
  try: return open('/sys/firmware/devicetree/base/model','rb').read().decode(errors='ignore')
  except OSError: return ''
BIG = 'mici' not in model()
W,H = (2160,1080) if BIG else (536,240)
M=80 if BIG else 24; TS=72 if BIG else 28; SS=54 if BIG else 24; MS=40 if BIG else 18
WHITE=rl.Color(255,255,255,255); GRAY=rl.Color(170,170,170,255); AMBER=rl.Color(255,190,60,255); RED=rl.Color(255,90,80,255); BG=rl.Color(0,0,0,255)
TITLES={'launch':'Starting up','agnos':'Updating device system','overlay':'Installing update','build':'Building software','manager':'Starting software','restarting':'Restarting','failed':'Something stopped','done':'Starting software'}

def wrap(text,size):
  font=rl.get_font_default(); lines=[]
  for para in str(text).split('\n'):
    cur=''
    for word in para.split():
      trial=(cur+' '+word).strip()
      if cur and rl.measure_text_ex(font,trial,size,0).x>W-2*M: lines.append(cur); cur=word
      else: cur=trial
    if cur: lines.append(cur)
  return lines

def draw(text,x,y,size,color=WHITE):
  for line in wrap(text,size):
    rl.draw_text_ex(rl.get_font_default(),line,rl.Vector2(x,y),size,0,color); y+=size*1.2
  return y

def main():
  try: open(PID_PATH,'w').write(str(os.getpid()))
  except OSError: pass
  rl.init_window(W,H,'Tesla Open diagnostics'); rl.set_target_fps(20)
  started=time.time(); state=None; mtime=0
  try:
    while not rl.window_should_close():
      try:
        mt=os.stat(STATE_PATH).st_mtime
        if mt!=mtime: mtime=mt; state=read_diag_state() or state
      except OSError: pass
      state=state or {}; phase=state.get('phase','launch')
      if phase=='done': break
      now=time.time(); updated=state.get('updated_at') or started; age=now-updated
      level='red' if phase=='failed' else stale_level(age)
      rl.begin_drawing(); rl.clear_background(BG)
      y=M*0.6; y=draw(TITLES.get(phase,'Starting up'),M,y,TS,RED if phase=='failed' else WHITE)
      y=draw(state.get('step') or 'Waiting for first step...',M,y+8,SS)
      if state.get('detail'): y=draw(state['detail'],M,y,MS,GRAY)
      pct=state.get('percent')
      if pct is not None: y=draw(f"{pct:.0f}%",M,y+6,MS)
      meta=f"Elapsed {format_elapsed(now-(state.get('started_at') or started))} - last update {format_elapsed(age)} ago"
      y=draw(meta,M,y+6,MS,{'ok':GRAY,'amber':AMBER,'red':RED}[level])
      if state.get('hint'): y=draw(state['hint'],M,y+6,MS)
      lines=last_log_lines(6 if BIG else 3); ly=max(H-M*0.5-len(lines)*MS*1.2,y+10)
      for line in lines:
        rl.draw_text_ex(rl.get_font_default(),line[:120],rl.Vector2(M,ly),MS,0,GRAY); ly+=MS*1.2
      if phase=='failed':
        bw,bh=(340,110) if BIG else (150,44); bx,by=W-M-bw,H-M*0.5-bh
        rl.draw_rectangle_lines(int(bx),int(by),bw,bh,WHITE); draw('Reboot',bx+30,by+20,SS)
        pos=rl.get_mouse_position()
        if rl.is_mouse_button_pressed(0) and bx<=pos.x<=bx+bw and by<=pos.y<=by+bh:
          subprocess.run(['sudo','reboot']); break
      rl.end_drawing()
  finally:
    try: os.unlink(PID_PATH)
    except OSError: pass
    rl.close_window()
if __name__=='__main__': main()
