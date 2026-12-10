"""Recorded-data diagnostic mirror of ShakeDetector; not a hardware acceptance test.

Uses only the standard library. Does not drive or alter a connected device.
"""
import csv
import json
import math
from pathlib import Path

REPO=Path(__file__).resolve().parents[3]
DATA=REPO/'docs/datas/2026-12-10'
OUT=REPO/'tmp/motion_fix_20261210'


def capture(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.reader(f);meta={}
        for row in reader:
            if not row:break
            meta[row[0][2:]]=row[1]
        fields=next(reader);rows=[]
        for values in reader:
            row=dict(zip(fields,values))
            for k,v in row.items():
                if v in ('True','False'):row[k]=v=='True'
                else:
                    try:row[k]=float(v.removeprefix("'"))
                    except ValueError:pass
            rows.append(row)
    return meta,rows


class Shake:
    def __init__(self):
        self.history=[];self.last=None;self.quiet=None;self.latched=False;self.peak=False
    def sample(self,v,g,now):
        if self.last is not None and (now<=self.last or now-self.last>=150):self.__init__()
        self.last=now
        dev=abs(math.sqrt(sum(x*x for x in v))-1);active=dev>.15;peak=dev>.65
        if active:self.quiet=None
        else:
            if self.quiet is None:self.quiet=now
            if now-self.quiet>=200:self.history=[];self.latched=False
        self.history.append(dict(t=now,active=active,peak=peak and not self.peak,
                                 linear=[a-b for a,b in zip(v,g)]))
        self.history=self.history[-64:];self.peak=peak
        recent=[s for s in self.history if now-s['t']<=600]
        peaks=[s['t'] for s in self.history if now-s['t']<=900 and s['peak']]
        fraction=sum(s['active'] for s in recent)/len(recent)
        axis=max(range(3),key=lambda i:sum(s['linear'][i]**2 for s in recent))
        sign=0;edge=0;reversals=0
        for s in recent:
            value=s['linear'][axis];next_sign=1 if value>.18 else -1 if value<-.18 else 0
            if not next_sign:continue
            if not sign:sign=next_sign;edge=s['t']
            elif next_sign!=sign and s['t']-edge>=60:
                reversals+=1;sign=next_sign;edge=s['t']
        accepted=(not self.latched and len(recent)>=25 and now-recent[0]['t']>=550 and
                  fraction>=.55 and len(peaks)>=3 and peaks[-1]-peaks[0]>=250 and reversals>=2)
        if accepted:self.latched=True
        return accepted


def main():
    output=[]
    for path in sorted(DATA.glob('*.csv')):
        meta,rows=capture(path);detector=Shake();events=[]
        for r in rows:
            if detector.sample([r['cal_'+a] for a in 'xyz'],[r['filtered_'+a] for a in 'xyz'],r['sample_ms']):
                events.append(r['elapsed_s'])
        result=dict(id=meta['id'],action=meta['action'],note=meta['note'],new_shakes=events,
                    old_shakes=[r['elapsed_s'] for r in rows if r['shake']])
        print(result['id'],result['note'].strip(),'old',len(result['old_shakes']),'new',events)
        output.append(result)
    negatives=[r for r in output if not r['id'].startswith(('20261210_201541','20261210_201635'))]
    assert all(not r['new_shakes'] for r in negatives), 'impact or placement misclassified'
    for r in output[-2:]:
        episodes=[]
        for t in r['old_shakes']:
            if not episodes or t-episodes[-1][-1]>1:episodes.append([])
            episodes[-1].append(t)
        assert all(any(group[0]-.6<=t<=group[-1]+.6 for t in r['new_shakes']) for group in episodes),r
        r['old_event_clusters']=episodes
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'recorded_replay.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS: no shake on 16 impact/baseline recordings; all 9 old shake-event clusters represented')


if __name__=='__main__':main()
