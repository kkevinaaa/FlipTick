from pathlib import Path
import statistics
exec(Path(__file__).with_name('verify.py').read_text(encoding='utf-8').split('\ntry:\n    for attempt')[0])
for attempt in range(3):
 try:api('connect',{'port':'COM7'});break
 except RuntimeError:
  if attempt==2:raise
  time.sleep(.5)
time.sleep(.5)
initial=state();restore={k:initial[k] for k in ['oled_hz','mirror_hz','screen_off_seconds','tap_threshold_mg']}
records=[]
def phase(name,oled,mirror):
 cmd(cmd='rates',oled=oled,mirror=mirror)
 end=time.monotonic()+8;start=time.monotonic();laststate=lastcmd=0;seen={};ages=[];acks=[];queues=[];samples=[];frames=[];sages=[];gap=[]
 while time.monotonic()<end:
  now=time.monotonic();m=api('motion');v=m['motion'];assert m['connected'] and v,m
  ages.append(m['age']);seen[v['ms']]=v
  gap.append((v['ms']-v['sample_ms'])/1000)
  if now-laststate>.2:
   snap=api('state');s=snap['state'];assert not snap['stale'];sages.append(snap['age']);queues.append(s['tx_pending_bytes']);samples.append(s['sample_hz']);frames.append(s['frame_hz']);records.append(snap);laststate=now
  if now-lastcmd>.7:
   t=time.monotonic();cmd(cmd='clock',epoch=int(time.time()));acks.append(time.monotonic()-t);lastcmd=now
  time.sleep(.02)
 times=sorted(seen);rate=(len(times)-1)/((times[-1]-times[0])/1000)
 result=dict(test=name,observed_motion_hz=round(rate,2),max_motion_age=round(max(ages),3),max_sample_age=round(max(gap),3),max_state_age=round(max(sages),3),max_ack_seconds=round(max(acks),3),max_queue_bytes=max(queues),min_sample_hz=min(samples),max_frames_hz=max(frames),max_motion_gap_ms=max(b-a for a,b in zip(times,times[1:])))
 if name.startswith('countdown'):assert max(frames)>=4 and state()['display_on'] and state()['state']=='Countdown',result
 assert max(acks)<1 and max(ages)<.5 and max(sages)<.6 and max(queues)<7000,result
 assert state()['i2c_errors']==initial['i2c_errors']
 checks.append(result);print(json.dumps(result),flush=True)
try:
 cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=60)
 cmd(cmd='mode',value='real');wait(lambda s:s['mode']=='real');phase('real_idle_5_2',5,2)
 cmd(cmd='mode',value='sim');wait(lambda s:s['mode']=='sim');vector([1,0,0]);wait(lambda s:s['state']=='Countdown')
 phase('countdown_5_2',5,2)
 for a,b in [(10,5),(20,5)]:
  cmd(cmd='mode',value='sim');wait(lambda s:s['state']=='Clock');vector([1,0,0]);wait(lambda s:s['state']=='Countdown');phase(f'countdown_{a}_{b}',a,b)
 t=time.monotonic();cmd(cmd='rates',oled=5,mirror=2);ok('restore_command_under_load',seconds=round(time.monotonic()-t,3))
finally:
 cmd(cmd='rates',oled=restore['oled_hz'],mirror=restore['mirror_hz'],screen_off_seconds=restore['screen_off_seconds'],tap_threshold_mg=restore['tap_threshold_mg'])
 cmd(cmd='mode',value='real');cmd(cmd='clock',epoch=int(time.time()))
 (out/'motion_load_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
 (out/'motion_load_telemetry.json').write_text(json.dumps(records),encoding='utf-8')
