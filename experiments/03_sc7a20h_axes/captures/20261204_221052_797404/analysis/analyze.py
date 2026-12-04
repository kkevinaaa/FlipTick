import csv,json,math,statistics,hashlib,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'analysis'
session=json.loads((ROOT/'session.json').read_text(encoding='utf-8'))
cal=session['metadata']['calibration'];bias=cal['bias'];scale=cal['scale']
def norm(v):return math.sqrt(sum(x*x for x in v))
def q(v,p):
 v=sorted(v);return v[min(len(v)-1,int((len(v)-1)*p))] if v else None
def replay(rows,period=0,phase=0,clip=False,blocked=False,offset=0):
 peaks=0;window=-offset;previous=False;events=[];next_t=phase
 for r in rows:
  t=r['t_us']/1000
  if period:
   if t<next_t:continue
   if blocked and (t-phase)%200>=80:continue
   next_t=t+period
  raw=[r[k] for k in ['x_g','y_g','z_g']]
  if clip:raw=[min(32767/16384,max(-2,v)) for v in raw]
  g=[(v-bias[i])/scale[i] for i,v in enumerate(raw)]
  peak=abs(norm(g)-1)>.65
  if t-window>900:peaks=0;window=t
  if peak and not previous:
   peaks+=1
   if peaks>=3:events.append(t);peaks=0;window=t
  previous=peak
 return events
results=[]
for index,trial in enumerate(t for t in session['trials'] if t['accepted']):
 f=ROOT/(trial['file_stem']+'_samples.csv');assert f.resolve().parent==ROOT and not f.is_symlink() and f.stat().st_size<64*1024*1024
 if not (OUT/f'profile_{index+1}.json').exists(): subprocess.run([sys.executable,'C:/Users/YE/.codex/skills/exploratory-data-analysis/scripts/tabular_profile.py',str(f),'--root',str(ROOT),'--output',str(OUT/f'profile_{index+1}.json')],check=True,stdout=subprocess.DEVNULL)
 with f.open(encoding='utf-8') as stream: rows=[{k:float(v) if v!='' else None for k,v in r.items()} for r in csv.DictReader(stream)]
 assert len(rows)<100000
 assert all(all(v is None or math.isfinite(v) for v in r.values()) for r in rows)
 dt=[b['t_us']-a['t_us'] for a,b in zip(rows,rows[1:])]
 assert all(d>0 for d in dt)
 detail=json.loads((ROOT/(trial['file_stem']+'_details.json')).read_text(encoding='utf-8'))
 dev=[abs(r['cal_magnitude_g']-1) for r in rows]
 middle=[r for r in rows if 2e6<=r['t_us']<=rows[-1]['t_us']-2e6]
 peaks=[r['t_us']/1000 for i,r in enumerate(rows) if dev[i]>.65 and (i==0 or dev[i-1]<=.65)]
 freq=[1000/(b-a) for a,b in zip(peaks,peaks[1:]) if 100<=b-a<=2000]
 middev=[abs(r['cal_magnitude_g']-1) for r in middle]
 raw=[r['magnitude_g'] for r in rows]
 limits=sum(any(abs(r[k])>=2 for k in ['x_g','y_g','z_g']) for r in rows)
 # Exploratory direct Fourier projection at recorded times; no resampling.
 times=[r['t_us']/1e6 for r in middle]
 vectors=[[r[k] for k in ['cal_x_g','cal_y_g','cal_z_g']] for r in middle]
 means=[statistics.mean(v[i] for v in vectors) for i in range(3)]
 dynamic=[[v[i]-means[i] for i in range(3)] for v in vectors]
 span=times[-1]-times[0]
 weights=[.5-.5*math.cos(2*math.pi*(t-times[0])/span) for t in times]
 powers=[]
 for j in range(151):
  frequency=.5+j*.05
  power=0
  for axis in range(3):
   real=sum(w*v[axis]*math.cos(2*math.pi*frequency*(t-times[0])) for t,w,v in zip(times,weights,dynamic))
   imag=sum(w*v[axis]*math.sin(2*math.pi*frequency*(t-times[0])) for t,w,v in zip(times,weights,dynamic))
   power+=real*real+imag*imag
  powers.append((power,frequency))
 main_frequency=max(powers)[1]
 rms=math.sqrt(statistics.mean(sum(x*x for x in v) for v in dynamic))
 rates={}
 for label,period,clip,blocked in [('native',0,False,False),('50Hz',20,False,False),('50Hz_clip2g',20,True,False),('oled_gaps_clip2g',20,True,True)]:
  counts=[len(replay(rows,period,phase,clip,blocked,offset)) for phase in ([0] if period==0 else range(20)) for offset in [0,225,450,675]]
  rates[label]=dict(hit_runs=sum(c>0 for c in counts),runs=len(counts),events_min=min(counts),events_max=max(counts))
 res=dict(group=trial['action'],round=trial['repetition'],samples=len(rows),hz=1e6/statistics.mean(dt),max_gap_ms=max(dt)/1000,i2c_errors=detail['device_END']['i2c_errors'],sequence_gaps=sum(b['seq']-a['seq']!=1 for a,b in zip(rows,rows[1:])),count_matches_END=detail['device_END']['samples_sent']==len(rows),near8g=trial['near_clip_samples'],raw_magnitude_max=max(raw),cal_deviation_max=max(dev),cal_deviation_median=statistics.median(dev),cal_deviation_p95=q(dev,.95),middle_p95=q(middev,.95),crossings=len(peaks),median_crossing_interval_ms=1000/statistics.median(freq) if freq else None,clip2g_pct=100*limits/len(rows),replay=rates,sha256=hashlib.sha256(f.read_bytes()).hexdigest())
 res.update(main_frequency_hz=main_frequency,centered_vector_rms_g=rms,middle_duration_s=span)
 results.append(res)
print(json.dumps([{k:r[k] for k in ['group','round','main_frequency_hz','centered_vector_rms_g','middle_duration_s','replay']} for r in results],ensure_ascii=False,indent=2))
(OUT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
