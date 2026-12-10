"""MCU vector-input integration: a horizontal pulse invisible to |g|-1.

Uses the actual detector and business loop, not action=tap injection. The
setup cancellation uses action=shake. No sound parameters are changed.
"""
import argparse
import json
from pathlib import Path
import time
from urllib.request import Request,urlopen


def main():
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    def request(path,body=None):
        data=None if body is None else json.dumps(body).encode()
        with urlopen(Request(args.url+path,data=data,headers={'Content-Type':'application/json'}),timeout=8) as r:return json.load(r)
    def cmd(**body):assert request('/api/command',body).get('ok')
    def state():return request('/api/state?after=999999999')['state']
    def wait(predicate,seconds=5):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            s=state()
            if predicate(s):return s
            time.sleep(.04)
        raise AssertionError(s)
    initial=state();identity=None
    try:
        cmd(cmd='mode',value='sim');cmd(cmd='vector',value=[0,1,0])
        wait(lambda s:s['mode']=='sim' and s['state']=='Ready' and s['face']==1 and s['armed'])
        cmd(cmd='action',value='shake');wait(lambda s:s['state']=='Clock' and s['repeat_available'])
        identity=request('/api/recordings/start',{'action':'MCU horizontal vector-tap integration'})['id']
        # Sustained displacement is motion, not a short tap.
        cmd(cmd='vector',value=[.6,1,0]);time.sleep(.32)
        cmd(cmd='vector',value=[0,1,0]);time.sleep(.6)
        assert state()['state']=='Clock'
        # Two short horizontal pulses: vector displacement=.6g, |g|-1=.166g.
        cmd(cmd='vector',value=[.6,1,0]);time.sleep(.06)
        cmd(cmd='vector',value=[0,1,0]);time.sleep(.16)
        cmd(cmd='vector',value=[.6,1,0]);time.sleep(.06)
        cmd(cmd='vector',value=[0,1,0])
        s=wait(lambda s:s['state']=='Ready');assert s['duration_ms']==10000
        request('/api/recordings/stop',{})
        data=request('/api/recordings/export',{'id':identity,'format':'json','note':'Synthetic MCU vector inputs: sustained movement rejected, then two horizontal 0.6g pulses enter Ready. Not real sensor gesture data.'})
        samples=[r['packet'] for r in data['records'] if r['packet'].get('type')=='sample']
        gestures=[r['packet'] for r in data['records'] if r['packet'].get('type') in ('gesture','transition') and r['packet'].get('tap')]
        assert len(gestures)==2,gestures
        assert all('tap_vector_g' in r and 'tap_detector_phase' in r for r in samples)
        (args.out/'capture.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
        print('PASS: sustained movement ignored; two horizontal pulses recognized by MCU and enter Ready',flush=True)
    finally:
        if request('/api/recordings').get('active'):request('/api/recordings/stop',{})
        cmd(cmd='mode',value=initial['mode'])
        if initial['mode']=='sim':cmd(cmd='vector',value=initial['g'])
        cmd(cmd='clock',epoch=int(time.time()))


if __name__=='__main__':main()
