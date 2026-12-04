"""Replay six accepted captures at measured physical read timestamps.

This estimates shake-event coverage; it is NOT a hardware gesture success rate
and does not bypass/validate lifecycle wake/arming gates. Sensor conversion phase
and detector-window phase are swept; +/-2g clipping precedes calibration.
"""
import argparse
import bisect
import csv
import itertools
import json
import math
from pathlib import Path


def detect(points, offset):
    peaks=0;window=-offset;previous=False;events=[]
    for t,magnitude in points:
        if t-window>900:peaks=0;window=t
        peak=abs(magnitude-1)>.65
        if peak and not previous:
            peaks+=1
            if peaks>=3:events.append(t);peaks=0;window=t
        previous=peak
    return events


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--bench',type=Path,required=True)
    args=parser.parse_args()
    session=json.loads((args.capture/'session.json').read_text(encoding='utf-8'))
    cal=session['metadata']['calibration']
    conditions=json.loads((args.bench/'results.json').read_text(encoding='utf-8'))
    if (args.bench/'repeat.json').exists():
        repeats=json.loads((args.bench/'repeat.json').read_text(encoding='utf-8'))
        for c in repeats:c['label']='repeat_'+c['label']
        conditions+=repeats
    output=[]
    for trial in session['trials']:
        if not trial['accepted']:continue
        with (args.capture/(trial['file_stem']+'_samples.csv')).open(encoding='utf-8') as stream:
            rows=list(csv.DictReader(stream))
        times=[float(r['t_us'])/1000 for r in rows]
        magnitude=[]
        for r in rows:
            raw=[max(-2,min(32767/16384,float(r[k]))) for k in ('x_g','y_g','z_g')]
            g=[(v-cal['bias'][i])/cal['scale'][i] for i,v in enumerate(raw)]
            magnitude.append(math.sqrt(sum(v*v for v in g)))
        for condition in conditions:
            trace=condition['sample_times']
            readings=[t-trace[0] for t in trace]
            assert readings[-1]>=times[-1]+200, 'measurement too short for trial'
            counts=[];delays=[]
            for shift,odr,phase in itertools.product(range(0,200,25),(20,20.35),(0,5,10,15)):
                sampled=[]
                for reading in readings:
                    t=reading-shift
                    if t<0:continue
                    if t>times[-1]:break
                    converted=math.floor((t-phase)/odr)*odr+phase
                    index=bisect.bisect_right(times,converted)-1
                    if index>=0:sampled.append((t,magnitude[index]))
                for offset in (0,225,450,675):
                    events=detect(sampled,offset)
                    counts.append(len(events))
                    if events:delays.append(events[0])
            item=dict(group=trial['action'],round=trial['repetition'],condition=condition['label'],
                      runs=len(counts),hit_runs=sum(c>0 for c in counts),events_min=min(counts),events_max=max(counts),
                      first_event_ms_min=min(delays) if delays else None,first_event_ms_max=max(delays) if delays else None)
            output.append(item)
    (args.bench/'shake_replay.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    for condition in conditions:
        print(condition['label'],[(r['group'],r['round'],f"{r['hit_runs']}/{r['runs']}") for r in output if r['condition']==condition['label']])


if __name__=='__main__':main()
