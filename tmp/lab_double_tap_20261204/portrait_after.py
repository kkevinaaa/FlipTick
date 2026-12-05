from pathlib import Path
exec(Path(__file__).with_name('verify.py').read_text(encoding='utf-8').split('\ntry:\n    for attempt')[0])
for attempt in range(3):
 try:api('connect',{'port':'COM7'});break
 except RuntimeError:
  if attempt==2:raise
  time.sleep(.5)
time.sleep(.5)
try:
 for face,v in [(2,[-1,0,0]),(4,[1,0,0])]:
  cmd(cmd='mode',value='sim');wait(lambda s:s['state']=='Clock');vector(v);wait(lambda s:s['state']=='Ready');time.sleep(.5)
  (out/f'portrait_ready_{face}.json').write_text(json.dumps(api('state')),encoding='utf-8')
  wait(lambda s:s['state']=='Countdown');time.sleep(.6)
  snap=api('state');(out/f'portrait_after_{face}.json').write_text(json.dumps(snap),encoding='utf-8')
  tap();deadline=time.monotonic()+1
  while time.monotonic()<deadline:
   m=api('motion')['motion']
   if m['tap_ms']>0:break
   time.sleep(.04)
  assert m['tap_ms']>0 and m['face']==face,m
  ok('portrait_frame_and_motion_event',face=face,rotation=snap['frame']['rotation'])
finally:
 cmd(cmd='mode',value='real');cmd(cmd='clock',epoch=int(time.time()))
