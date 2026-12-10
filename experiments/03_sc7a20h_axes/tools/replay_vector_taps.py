"""Vector tap prototype/replay. Raw CSVs are read-only; output stays in tmp."""
import json
import math
from pathlib import Path

from verify_motion_replay import capture,DATA,REPO


def norm(v):return math.sqrt(sum(x*x for x in v))
def distance(a,b):return norm([x-y for x,y in zip(a,b)])


class VectorTap:
    def __init__(self):
        self.phase='settle';self.rest=None;self.previous=None;self.last=None
        self.quiet=None;self.anchor=None;self.required=80;self.depart=None
        self.pulse=0;self.returned=None;self.last_tap=None;self.events=[]
    def sample(self,v,t):
        if self.last is not None and (t<=self.last or t-self.last>=150):self.__init__()
        step=distance(v,self.previous) if self.previous is not None else 0
        self.previous=list(v);self.last=t
        length=norm(v)
        if self.phase=='settle':
            if not .65<length<1.35 or step>.07:
                self.quiet=None;return None
            if self.quiet is None or distance(v,self.anchor)>.08:
                self.quiet=t;self.anchor=list(v)
            if t-self.quiet>=self.required:
                self.rest=list(v);self.phase='armed';self.depart=None
            return None
        impact=distance(v,self.rest)
        if self.phase=='armed':
            if impact>.08 and self.depart is None:self.depart=t
            if self.depart is not None and t-self.depart>60:
                self.phase='settle';self.quiet=None;self.required=300;return None
            if impact>.25:
                if self.last_tap is not None and t-self.last_tap<180:
                    self.phase='settle';self.quiet=None;self.required=80;return None
                self.phase='pulse';self.pulse=t;self.returned=None
            elif impact<=.08:
                self.depart=None
                self.rest=[a+.02*(b-a) for a,b in zip(self.rest,v)]
            return None
        if t-self.pulse>200:
            self.phase='settle';self.quiet=None;self.required=300;return None
        if impact<=.12 and step<=.12 and .65<length<1.35:
            if self.returned is None:self.returned=t
            if t-self.returned>=40:
                self.last_tap=self.pulse
                self.phase='armed';self.depart=None
                self.events.append((t,self.pulse));return self.pulse
        else:
            self.returned=None
            if t-self.pulse>160:
                self.phase='settle';self.quiet=None;self.required=300
        return None


def pairs(events):
    first=None;out=[]
    for emitted,onset in events:
        if first is not None and onset-first>600:first=None
        if first is None:first=onset
        elif onset-first>=180:out.append((emitted,first,onset));first=None
    return out


def main():
    output=[]
    for path in sorted(DATA.glob('*.csv')):
        meta,rows=capture(path);d=VectorTap()
        for r in rows:d.sample([r['cal_'+a] for a in 'xyz'],r['sample_ms'])
        origin=rows[0]['sample_ms'];old=[r for r in rows if r['tap']]
        result=dict(id=meta['id'],note=meta['note'],old_taps=len(old),new_taps=len(d.events),
                    taps=[[(e-origin)/1000,(o-origin)/1000] for e,o in d.events],
                    pairs=[[(e-origin)/1000,(a-origin)/1000,(b-origin)/1000] for e,a,b in pairs(d.events)])
        output.append(result)
        print(meta['id'][9:15],meta['note'].strip(),'old',len(old),'new',len(d.events),'pairs',len(result['pairs']),result['taps'])
    out=REPO/'tmp/vector_tap_20261210';out.mkdir(parents=True,exist_ok=True)
    (out/'prototype.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
