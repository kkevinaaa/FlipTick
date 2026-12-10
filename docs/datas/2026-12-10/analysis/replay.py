"""Offline diagnostic translation of TapDetector.h, plus motion features.

This is analysis only: candidates are compared on these same recordings, not
validated as production parameters. File boundaries reset detector state.
"""
import json
import math
from collections import Counter

import numpy as np

from analyze import ROOT, OUT, read_capture


def replay(rows, debounce=180, prequiet=80, threshold=.25, quiet_limit=.08, same=.94, onset_debounce=False, max_pulse=120):
    seen = quiet = pulsing = has_tap = False
    last_sample = quiet_since = pulse_since = last_tap = 0
    rest = np.zeros(3)
    emitted, trace = [], []
    t0 = rows[0]['sample_ms']
    for r in rows:
        now = r['sample_ms']
        v = np.array([r['cal_'+a] for a in 'xyz'])
        length = float(np.linalg.norm(v))
        dev = abs(length-1)
        if seen and now-last_sample >=150:
            quiet = pulsing = has_tap = False
            rest = np.zeros(3)
        seen = True
        last_sample = now
        t = round((now-t0)/1000,3)
        if pulsing:
            if now-pulse_since>max_pulse:
                trace.append(dict(t=t,reason='pulse_timeout'))
                pulsing = quiet = False
                continue
            if dev>quiet_limit:
                continue
            pulsing = False
            quiet = True
            quiet_since = now
            direction_ok = length>.1 and np.dot(v,rest)/length>same
            if direction_ok:
                last_tap = pulse_since if onset_debounce else now
                has_tap = True
                emitted.append(t)
            trace.append(dict(t=t,reason='accepted' if direction_ok else 'direction_reject'))
        elif dev>threshold:
            armed = quiet and now-quiet_since>=prequiet
            allowed = not has_tap or now-last_tap>=debounce
            trace.append(dict(t=t,reason='pulse_start' if armed and allowed else
                'debounce' if armed and not allowed else 'no_prequiet',
                quiet_ms=now-quiet_since if quiet else 0, since_tap=now-last_tap if has_tap else None))
            if armed and allowed:
                pulsing=True
                pulse_since=now
            quiet=False
        elif dev<=quiet_limit:
            dot = float(np.dot(v,rest))
            if not quiet or dot/length<.98:
                quiet=True
                quiet_since=now
            rest=v/length
        else:
            quiet=False
    return dict(times=emitted, reasons=dict(Counter(e['reason'] for e in trace)), trace=trace)


def features(rows):
    t = np.array([r['elapsed_s'] for r in rows])
    v = np.array([[r['cal_'+a] for a in 'xyz'] for r in rows])
    mag=np.linalg.norm(v,axis=1)
    idx=np.flatnonzero(abs(mag-1)>.25)
    groups=[]
    for i in idx:
        if not groups or t[i]-t[groups[-1][-1]]>.6:
            groups.append([])
        groups[-1].append(int(i))
    result=[]
    for indices in groups:
        # Above-threshold runs, with gaps explicit rather than filled.
        runs=[]
        for i in indices:
            if not runs or i-runs[-1][-1]>1:
                runs.append([])
            runs[-1].append(i)
        peaks=[max(run,key=lambda i:abs(mag[i]-1)) for run in runs]
        result.append(dict(start=float(t[indices[0]]),end=float(t[indices[-1]]),
            peaks=[dict(t=float(t[i]),dev=float(abs(mag[i]-1))) for i in peaks],
            above_samples=len(indices)))
    return result


def main():
    out=[]
    for path in sorted(ROOT.glob('*.csv')):
        meta,rows=read_capture(path)
        baseline=replay(rows)
        observed=[r['elapsed_s'] for r in rows if r['tap']]
        mismatch=[t for t in baseline['times'] if not any(abs(t-a)<.003 for a in observed)]
        missing=[t for t in observed if not any(abs(t-a)<.003 for a in baseline['times'])]
        variants={}
        for name,params in [('debounce100',dict(debounce=100)),
            ('debounce80',dict(debounce=80)),('quiet40',dict(prequiet=40)),
            ('quiet40_db100',dict(prequiet=40,debounce=100)),
            ('onset_db180',dict(onset_debounce=True)),
            ('pulse160',dict(max_pulse=160)),
            ('onset180_pulse160',dict(onset_debounce=True,max_pulse=160)),
            ('threshold150',dict(threshold=.15))]:
            variants[name]=replay(rows,**params)['times']
        r=dict(id=meta['id'],action=meta['action'],note=meta['note'],
            observed=observed,baseline=baseline,extra=mismatch,missing=missing,
            variants=variants,bursts=features(rows))
        out.append(r)
        print(meta['id'],meta['action'],meta['note'].strip(), 'observed',len(observed),
            'mismatch',mismatch,missing,'variants',{k:len(v) for k,v in variants.items()},
            'reason',baseline['reasons'])
        if meta['action']=='双轻拍':
            for burst in r['bursts']:
                print('  burst',round(burst['start'],3),round(burst['end'],3),
                    [(p['t'],round(p['dev'],2)) for p in burst['peaks']])
            print('  trace',[(e['t'],e['reason'],e.get('since_tap')) for e in baseline['trace'] if e['reason']!='no_prequiet'])
    (OUT/'tap_replay.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
