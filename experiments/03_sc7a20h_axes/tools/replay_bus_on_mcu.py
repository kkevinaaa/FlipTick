"""Run recorded samples through the actual compiled MotionInput on MCU.

lab_bus_bench replay uses an isolated detector and virtual timestamps. It does
not drive the lifecycle or pretend to be a new physical gesture experiment.
"""
import argparse
import bisect
import csv
import json
import math
from pathlib import Path
from benchmark_lab_bus import Link
from replay_bus_traces import detect


def main():
    p=argparse.ArgumentParser();p.add_argument('--capture',type=Path,required=True)
    p.add_argument('--bench',type=Path,required=True);p.add_argument('--port',default='COM7')
    args=p.parse_args()
    session=json.loads((args.capture/'session.json').read_text(encoding='utf-8'))
    cal=session['metadata']['calibration']
    conditions=json.loads((args.bench/'results.json').read_text(encoding='utf-8'))
    trace=next(c['sample_times'] for c in conditions if c['partial'] and c['requested_hz']==15)
    readings=[t-trace[0] for t in trace]
    link=Link(args.port,args.bench);results=[]
    try:
        link.command(cmd='hello')
        for trial in session['trials']:
            if not trial['accepted']:continue
            with (args.capture/(trial['file_stem']+'_samples.csv')).open(encoding='utf-8') as stream:
                rows=list(csv.DictReader(stream))
            times=[float(r['t_us'])/1000 for r in rows]
            samples=[];points=[]
            for t in readings:
                if t>times[-1]:break
                index=bisect.bisect_right(times,math.floor(t/20)*20)-1
                if index<0:continue
                raw=[max(-32768,min(32767,round(float(rows[index][k])*16384))) for k in ('x_g','y_g','z_g')]
                samples.append([t]+raw)
                g=[(v/16384-cal['bias'][i])/cal['scale'][i] for i,v in enumerate(raw)]
                points.append((t,math.sqrt(sum(v*v for v in g))))
            expected=detect(points,0);actual=[]
            for offset in range(0,len(samples),8):
                ack,_=link.command(cmd='replay',reset=offset==0,samples=samples[offset:offset+8])
                actual+=ack['events']
            assert actual==expected and actual, (trial,expected,actual)
            results.append(dict(group=trial['action'],round=trial['repetition'],samples=len(samples),expected_events=expected,mcu_events=actual))
            print(json.dumps(results[-1]),flush=True)
        # Deliberately isolated quiet/single/two/three-peak controls, calibrated ~1g baseline.
        for count in range(4):
            samples=[[0,0,2080,18656]]
            for i in range(count):samples += [[100+150*i,0,2080,32767],[120+150*i,0,2080,18656]]
            ack,_=link.command(cmd='replay',reset=True,samples=samples)
            assert len(ack['events'])==(1 if count==3 else 0),ack
        (args.bench/'mcu_replay.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
        print('MCU replay and isolated peak controls passed')
    finally:link.close()


if __name__=='__main__':main()
