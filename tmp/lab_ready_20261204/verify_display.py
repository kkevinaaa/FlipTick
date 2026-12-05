import json,time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
out=Path(__file__).parent
rows=[]
def api(path,body=None):
    r=Request('http://localhost:8767'+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urlopen(r,timeout=10) as f:return json.load(f)
def cmd(**body):return api('/api/command',body)
def wait(pred,timeout=35):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        snap=api('/api/state');s=snap['state'];rows.append(s)
        assert snap['connected'] and not snap['stale']
        if pred(s):return snap
        time.sleep(.08)
    raise AssertionError(s)
try:
    cmd(cmd='mode',value='sim')
    wait(lambda s:s['state']=='Clock')
    for value in [60,5]:
        cmd(cmd='rates',oled=5,mirror=5,screen_off_seconds=value)
        wait(lambda s:s.get('screen_off_seconds')==value)
    for value in [4,61,5.5]:
        try:cmd(cmd='rates',oled=5,mirror=5,screen_off_seconds=value)
        except HTTPError as e:assert e.code==400,e.code
        else:raise AssertionError('accepted invalid timeout '+str(value))
    print('timeout bounds 5/60 accepted; 4/61/5.5 rejected',flush=True)
    for name,v in [('landscape',[0,1,0]),('portrait',[-1,0,0])]:
        cmd(cmd='mode',value='sim');wait(lambda s:s['state']=='Clock')
        cmd(cmd='vector',value=v)
        wait(lambda s:s['state']=='Countdown')
        alarm=wait(lambda s:s['state']=='Alarm')['state']
        assert alarm['completion_seconds']==5
        time.sleep(.4)
        frame=api('/api/state')['frame']
        (out/(name+'_finish.json')).write_text(json.dumps(frame),encoding='utf-8')
        i=len(rows)
        clock=wait(lambda s:s['state']=='Clock')['state']
        assert all(s['display_on'] for s in rows[i:])
        assert 4800<=clock['ms']-alarm['ms']<=5200,(alarm,clock)
        off=wait(lambda s:not s['display_on'],8)['state']
        assert 4800<=off['ms']-clock['ms']<=5200,(clock,off)
        print(json.dumps(dict(test=name,finish_ms=clock['ms']-alarm['ms'],clock_lit_ms=off['ms']-clock['ms'],i2c_errors=off['i2c_errors'])),flush=True)
    cmd(cmd='mode',value='sim');cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=5)
    cmd(cmd='clock',epoch=int(time.time()))
finally:
    (out/'display_telemetry.json').write_text(json.dumps(rows),encoding='utf-8')
