"""Read-only follow-up: four captures made after the motion fixes."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from analyze import ROOT,read_capture
from replay import replay


def pairs(rows):
    first=None;result=[]
    for r in rows:
        if not r['tap']:continue
        t=r['tap_started_ms']
        if first is not None and t-first>600:first=None
        if first is None:first=t
        elif t-first>=180:
            result.append(dict(first_ms=first,second_ms=t,interval_ms=t-first,
                               output_elapsed_s=r['elapsed_s']))
            first=None
    return result


def main():
    output=[]
    for path in sorted(ROOT.glob('*_21*.csv')):
        meta,rows=read_capture(path)
        current=replay(rows,onset_debounce=True,max_pulse=160)
        observed=[r['elapsed_s'] for r in rows if r['tap']]
        assert len(observed)==len(current['times']) and all(abs(a-b)<.003 for a,b in zip(observed,current['times']))
        v=np.array([[r['cal_'+a] for a in 'xyz'] for r in rows])
        filtered=np.array([[r['filtered_'+a] for a in 'xyz'] for r in rows])
        t=np.array([r['elapsed_s'] for r in rows]);dt=np.diff([r['sample_ms'] for r in rows])
        dev=abs(np.linalg.norm(v,axis=1)-1);dynamic=np.linalg.norm(v-filtered,axis=1)
        active=np.flatnonzero(dev>.10)
        groups=[]
        for i in active:
            if not groups or t[i]-t[groups[-1][-1]]>.6:groups.append([])
            groups[-1].append(int(i))
        bursts=[]
        for indices in groups:
            lo=max(0,t[indices[0]]-.08);hi=t[indices[-1]]+.16
            trace=[x for x in current['trace'] if lo<=x['t']<=hi]
            bursts.append(dict(start_s=float(t[indices[0]]),end_s=float(t[indices[-1]]),
                accepted_times=[x['t'] for x in trace if x['reason']=='accepted'],
                reasons=dict(Counter(x['reason'] for x in trace))))
        variants={}
        for name,args in [('quiet40',dict(prequiet=40)),('quiet20',dict(prequiet=20)),
                          ('threshold150',dict(threshold=.15)),('quiet40_threshold150',dict(prequiet=40,threshold=.15))]:
            variants[name]=replay(rows,onset_debounce=True,max_pulse=160,**args)['times']
        sound=[r['elapsed_s'] for i,r in enumerate(rows) if i and r['alarm_enabled']!=rows[i-1]['alarm_enabled']]
        context=meta['context']
        result=dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),note=meta['note'],
            samples=len(rows),duration_s=float(t[-1]-t[0]),hz=float((len(rows)-1)*1000/(rows[-1]['sample_ms']-rows[0]['sample_ms'])),
            sequence_gaps=int(meta['sequence_gaps']),queue_drops=int(meta['capture_dropped']),
            max_gap_ms=float(dt.max()),missing=sum(x=='' for r in rows for x in r.values()),
            errors={k:max(r[k] for r in rows) for k in ('sensor_errors','oled_errors')},
            initial={k:context.get(k) for k in ('state','change','face','tap_threshold_mg','activity_sensitivity')},
            tap_times=observed,valid_pairs=pairs(rows),sound_changes=sound,
            shake_times=[r['elapsed_s'] for r in rows if r['shake']],
            current=current,variants=variants,bursts=bursts,
            magnitude_deviation_quantiles=np.quantile(dev,[.5,.95,.99,1]).tolist(),
            vector_residual_quantiles=np.quantile(dynamic,[.5,.95,.99,1]).tolist())
        output.append(result)
        print(path.name,meta['note'].strip(),len(rows),'tap',len(observed),'pairs',len(result['valid_pairs']),
              'sound',len(sound),'variants',{k:len(v) for k,v in variants.items()},'reasons',current['reasons'])
        print(' blocked',[(x['t'],x['reason'],x.get('quiet_ms'),x.get('since_tap')) for x in current['trace'] if x['reason'] not in ('pulse_start','accepted')])
        print(' bursts',[(b['start_s'],b['end_s'],b['accepted_times']) for b in bursts])
    (HERE/'summary.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
