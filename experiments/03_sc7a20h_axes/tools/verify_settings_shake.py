"""Verify Settings shake exit, five-second cooldown, and wake isolation on MCU."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import Request,urlopen


def main():
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8771');p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True);states=[];results=[]
    def request(path,body=None):
        data=None if body is None else json.dumps(body).encode()
        with urlopen(Request(args.url+path,data=data,headers={'Content-Type':'application/json'}),timeout=8) as r:return json.load(r)
    def cmd(**body):assert request('/api/command',body).get('ok')
    def state():
        wrapper=request('/api/state?after=999999999');assert wrapper['connected'] and not wrapper['stale']
        s=wrapper['state'];states.append(s);return s
    def wait(predicate,seconds=8):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            s=state()
            if predicate(s):return s
            time.sleep(.04)
        raise AssertionError(s)
    def hold(seconds,predicate):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            assert predicate(state());time.sleep(.05)
    def fresh_clock():
        previous=state()['ms'];cmd(cmd='mode',value='sim');cmd(cmd='vector',value=[0,0,1])
        return wait(lambda s:s['mode']=='sim' and s['ms']>previous and s['state']=='Clock' and s['face']==5 and s['armed'])
    initial=state()
    try:
        fresh_clock()
        # Start motion BEFORE its recognized event, as the physical detector
        # does; a logical shake followed by idle samples would legitimately rearm.
        cmd(cmd='vector',value=[0,0,1.6])
        wait(lambda s:s['g'][2]>1.59 and s['axis']==0 and s['armed'])
        cmd(cmd='action',value='shake');entered=wait(lambda s:s['state']=='Settings')
        cmd(cmd='action',value='shake')
        hold(.3,lambda s:s['state']=='Settings')
        wait(lambda s:s['ms']-entered['ms']>=5200)
        cmd(cmd='action',value='shake');hold(.3,lambda s:s['state']=='Settings')
        # Moving to a side in Settings must not select a timer on exit.
        cmd(cmd='vector',value=[0,1,0]);wait(lambda s:s['state']=='Settings' and s['face']==1 and s['armed'])
        cmd(cmd='action',value='shake');exited=wait(lambda s:s['state']=='Clock' and s['change']=='CloseSettings')
        assert exited['face']==1 and exited['remaining_ms']==0
        hold(.3,lambda s:s['state']=='Clock')
        results.append({'settings_exit_after_cooldown_and_settle':True,'same_continued_motion_does_not_exit':True,'side_does_not_auto_start_on_exit':True})
        # Re-armed shakes inside 5s still cannot reenter; wake before testing
        # so screen-off isolation is not what causes the rejection.
        cmd(cmd='action',value='shake');hold(.25,lambda s:s['state']=='Clock')
        wait(lambda s:s['armed'])
        wait(lambda s:s['ms']-exited['ms']>=3800)
        cmd(cmd='action',value='tap');cmd(cmd='action',value='shake')
        hold(.3,lambda s:s['state']=='Clock')
        wait(lambda s:s['ms']-exited['ms']>=5200 and s['armed'])
        cmd(cmd='action',value='shake');wait(lambda s:s['state']=='Settings')
        results.append({'five_second_cooldown_blocks_reentry_before_5s':True,'new_shake_after_5s_reenters':True})
        fresh_clock();cmd(cmd='action',value='shake');wait(lambda s:s['state']=='Settings')
        wait(lambda s:s['state']=='Settings' and not s['display_on'],7)
        cmd(cmd='action',value='shake');wait(lambda s:s['state']=='Settings' and s['display_on'])
        wait(lambda s:s['armed']);cmd(cmd='action',value='shake')
        wait(lambda s:s['state']=='Clock' and s['change']=='CloseSettings')
        results.append({'screen_off_first_shake_only_wakes':True,'next_settled_shake_exits':True})
        print(json.dumps(results),flush=True)
    finally:
        cmd(cmd='mode',value=initial['mode'])
        if initial['mode']=='sim':cmd(cmd='vector',value=initial['g'])
        cmd(cmd='clock',epoch=int(time.time()))
        (args.out/'states.json').write_text(json.dumps(states,indent=2),encoding='utf-8')
        (args.out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')


if __name__=='__main__':main()
