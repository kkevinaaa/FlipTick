"""MCU logical-input checks for Clock-side double-tap quick selection."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import Request,urlopen


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--url',required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True);records=[];results=[]
    def request(path,body=None):
        data=None if body is None else json.dumps(body).encode()
        with urlopen(Request(args.url+path,data=data,headers={'Content-Type':'application/json'}),timeout=8) as r:
            return json.load(r)
    def command(**body):
        result=request('/api/command',body);assert result.get('ok'),result
    def state():
        value=request('/api/state?after=999999999');assert value['connected'] and not value['stale']
        s=value['state'];records.append(s);return s
    def wait(predicate,timeout=8):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            s=state()
            if predicate(s):return s
            time.sleep(.05)
        raise AssertionError(s)
    def double():
        command(cmd='action',value='tap');time.sleep(.25);command(cmd='action',value='tap')
    def cancel_ready():
        wait(lambda s:s['state']=='Ready' and s['armed'] and s['display_on'])
        command(cmd='action',value='shake')
        return wait(lambda s:s['state']=='Clock' and s['change']=='Cancel')
    initial=state()
    try:
        command(cmd='mode',value='sim');command(cmd='vector',value=[0,1,0])
        wait(lambda s:s['mode']=='sim' and s['state']=='Ready' and s['face']==1)
        s=cancel_ready();assert s['repeat_available'] and s['repeat_duration_ms']==10000
        command(cmd='action',value='tap');time.sleep(.85)
        assert state()['state']=='Clock'
        double();s=wait(lambda s:s['state']=='Ready')
        assert s['duration_ms']==10000
        results.append({'clock_side_without_completed_history':True,'single_tap_does_not_start':True})
        wait(lambda s:s['state']=='Countdown' and s['remaining_ms']<9000 and s['armed'],8)
        command(cmd='action',value='shake');s=wait(lambda s:s['state']=='Cancelled')
        assert s['remaining_ms']==0 and not s['repeat_available']
        double();time.sleep(.4);assert state()['state']=='Cancelled'
        s=wait(lambda s:s['state']=='Clock' and s['change']=='CancelFinished',7)
        assert s['repeat_available'] and s['repeat_duration_ms']==10000
        double();s=wait(lambda s:s['state']=='Ready');assert s['duration_ms']==10000
        results.append({'cancel_display_not_skipped':True,'clock_after_cancel_quick_start':True,'full_preset_not_remainder':True})
        command(cmd='vector',value=[-1,0,0])
        wait(lambda s:s['state']=='Ready' and s['face']==2)
        s=cancel_ready();assert s['repeat_face']==2 and s['repeat_duration_ms']==15000
        double();s=wait(lambda s:s['state']=='Ready');assert s['duration_ms']==15000
        results.append({'different_side_uses_current_side_preset':True})
        command(cmd='vector',value=[0,0,1]);s=wait(lambda s:s['state']=='Clock' and s['face']==5)
        assert not s['repeat_available']
        command(cmd='vector',value=[0,0,-1]);wait(lambda s:s['state']=='Clock' and s['face']==6)
        double();time.sleep(.4);assert state()['state']=='Clock'
        results.append({'screen_up_down_do_not_side_start':True})
        print(json.dumps(results),flush=True)
    finally:
        command(cmd='mode',value=initial['mode'])
        if initial['mode']=='sim':command(cmd='vector',value=initial['g'])
        command(cmd='clock',epoch=int(time.time()))
        (args.out/'states.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
        (args.out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')


if __name__=='__main__':main()
